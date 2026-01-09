"""Pod 文件操作 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Query, Form, Body
from fastapi.responses import Response, StreamingResponse
from typing import Optional
from urllib.parse import quote
from pydantic import BaseModel
import logging
import os

from app.dependencies import get_current_user, get_pod_file_manager, get_current_user_with_query_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pods", tags=["files"])


class WriteFileRequest(BaseModel):
    """写入文件请求体"""
    file_path: str
    content: str


@router.get("/{pod_name}/files")
async def list_files(
    pod_name: str,
    path: str = Query("/root/workspace", description="目录路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    列出 Pod 内指定目录的文件

    - **pod_name**: Pod 名称
    - **path**: 目录路径（默认: /root/workspace）
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    try:
        files = pod_file_manager.list_directory(pod_name, path)
        return {
            "path": path,
            "files": files,
            "count": len(files)
        }
    except HTTPException:
        # 重新抛出 HTTPException（如 404）
        raise
    except Exception as e:
        logger.error(f"Failed to list files: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{pod_name}/files/info")
async def get_file_info(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    获取文件详细信息

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        file_info = pod_file_manager.get_file_info(pod_name, file_path)
        return file_info
    except Exception as e:
        logger.error(f"Failed to get file info: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{pod_name}/files/download")
async def download_file(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    user_info: dict = Depends(get_current_user_with_query_token),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    下载文件（支持大文件）

    支持两种认证方式：
    1. URL查询参数: ?token=xxx
    2. Authorization header: Bearer xxx

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        filename = os.path.basename(file_path)

        from app.utils.file_helpers import FileHelper
        mime_type = FileHelper.get_mime_type(filename)

        # 使用 RFC 5987 规范编码文件名，支持中文等非 ASCII 字符
        encoded_filename = quote(filename, safe='')

        # 检查文件大小
        file_info = pod_file_manager.get_file_info(pod_name, file_path)
        file_size = file_info.get("size", 0)

        # 大文件（>50MB）使用base64流式传输
        if file_size > 50 * 1024 * 1024:
            logger.info(f"Using base64 streaming for large file ({file_size / (1024*1024):.2f} MB): {file_path}")
            return StreamingResponse(
                pod_file_manager.read_file_stream(pod_name, file_path),
                media_type=mime_type,
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
                }
            )
        else:
            # 小文件直接读取
            logger.info(f"Direct read for small file ({file_size / (1024*1024):.2f} MB): {file_path}")
            content = pod_file_manager.read_file(pod_name, file_path)
            return Response(
                content=content,
                media_type=mime_type,
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
                }
            )
    except Exception as e:
        logger.error(f"Failed to download file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{pod_name}/files/download-archive")
async def download_directory_archive(
    pod_name: str,
    dir_path: str = Query(..., description="目录路径"),
    user_info: dict = Depends(get_current_user_with_query_token),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    打包下载目录为 ZIP 格式

    支持两种认证方式：
    1. URL查询参数: ?token=xxx
    2. Authorization header: Bearer xxx

    - **pod_name**: Pod 名称
    - **dir_path**: 目录路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 创建目录压缩包
        archive_data = pod_file_manager.create_directory_archive(pod_name, dir_path)

        # 使用目录名作为压缩包名称
        dir_name = os.path.basename(dir_path.rstrip('/'))
        filename = f"{dir_name}.zip"

        # 使用 RFC 5987 规范编码文件名，支持中文等非 ASCII 字符
        encoded_filename = quote(filename, safe='')

        return Response(
            content=archive_data,
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"
            }
        )
    except Exception as e:
        logger.error(f"Failed to download directory archive: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{pod_name}/files/upload")
async def upload_file(
    pod_name: str,
    file: UploadFile = File(...),
    dest_path: str = Form(..., description="目标路径（目录或完整文件路径）"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    上传文件到 Pod

    - **pod_name**: Pod 名称
    - **dest_path**: 目标路径
    - **file**: 文件
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 确定最终文件路径
        if dest_path.endswith('/'):
            # 目录路径，使用原始文件名
            final_path = os.path.join(dest_path, file.filename)
        else:
            # 完整路径
            final_path = dest_path

        # 分块读取文件内容（避免大文件一次性加载到内存导致超时）
        content_chunks = []
        total_size = 0
        chunk_size = 2 * 1024 * 1024  # 2MB chunks
        
        logger.info(f"Starting file upload: {file.filename} to {final_path}")
        
        # 分块读取文件
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            content_chunks.append(chunk)
            total_size += len(chunk)
            
            # 每读取 10MB 记录一次进度
            if total_size % (10 * 1024 * 1024) < chunk_size:
                logger.debug(f"Upload progress: {total_size / (1024 * 1024):.2f} MB")
        
        # 合并所有块
        content = b''.join(content_chunks)
        
        logger.info(f"File read complete: {total_size / (1024 * 1024):.2f} MB")

        # 验证文件大小（在写入前检查，避免无效操作）
        from app.utils.file_security import FileSecurityValidator
        FileSecurityValidator.check_file_size(total_size)

        # 写入文件
        logger.info(f"Writing file to pod {pod_name}: {final_path}")
        pod_file_manager.write_file(pod_name, final_path, content)
        logger.info(f"File upload successful: {final_path}")

        return {
            "status": "success",
            "message": "File uploaded successfully",
            "path": final_path,
            "size": total_size
        }
    except HTTPException:
        # 重新抛出 HTTPException（如文件大小限制）
        raise
    except Exception as e:
        logger.error(f"Failed to upload file {file.filename if file else 'unknown'}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to upload file: {str(e)}")


@router.post("/{pod_name}/files/mkdir")
async def create_directory(
    pod_name: str,
    dir_path: str = Query(..., description="目录路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    创建目录

    - **pod_name**: Pod 名称
    - **dir_path**: 目录路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.create_directory(pod_name, dir_path)
        return {
            "status": "success",
            "message": "Directory created successfully",
            "path": dir_path
        }
    except Exception as e:
        logger.error(f"Failed to create directory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{pod_name}/files")
async def delete_file(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    recursive: bool = Query(False, description="递归删除（用于目录）"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    删除文件或目录

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    - **recursive**: 是否递归删除
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.delete_file(pod_name, file_path, recursive)
        return {
            "status": "success",
            "message": "File deleted successfully",
            "path": file_path
        }
    except Exception as e:
        logger.error(f"Failed to delete file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{pod_name}/files/move")
async def move_file(
    pod_name: str,
    source: str = Query(..., description="源路径"),
    destination: str = Query(..., description="目标路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    移动或重命名文件

    - **pod_name**: Pod 名称
    - **source**: 源路径
    - **destination**: 目标路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.move_file(pod_name, source, destination)
        return {
            "status": "success",
            "message": "File moved successfully",
            "source": source,
            "destination": destination
        }
    except Exception as e:
        logger.error(f"Failed to move file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{pod_name}/files/copy")
async def copy_file(
    pod_name: str,
    source: str = Query(..., description="源路径"),
    destination: str = Query(..., description="目标路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    复制文件

    - **pod_name**: Pod 名称
    - **source**: 源路径
    - **destination**: 目标路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.copy_file(pod_name, source, destination)
        return {
            "status": "success",
            "message": "File copied successfully",
            "source": source,
            "destination": destination
        }
    except Exception as e:
        logger.error(f"Failed to copy file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{pod_name}/files/write")
async def write_file(
    pod_name: str,
    request: WriteFileRequest,
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    写入文件内容（直接覆盖或创建新文件）

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径（在 request body 中）
    - **content**: 文件内容（字符串，在 request body 中）
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 将字符串内容转换为 bytes
        content_bytes = request.content.encode('utf-8')

        # 写入文件
        pod_file_manager.write_file(pod_name, request.file_path, content_bytes)

        return {
            "status": "success",
            "message": "File written successfully",
            "path": request.file_path,
            "size": len(content_bytes)
        }
    except HTTPException:
        # 重新抛出 HTTPException
        raise
    except Exception as e:
        logger.error(f"Failed to write file {request.file_path}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to write file: {str(e)}")


@router.post("/{pod_name}/files/im-upload-image")
async def im_upload_image(
    pod_name: str,
    file_path: str = Query(..., description="Pod内文件路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    从Pod读取图片文件并上传到IM系统

    Args:
        pod_name: Pod名称(如 vnc-166)
        file_path: Pod内文件路径(如 /root/workspace/image.jpg)

    Returns:
        {
            "code": 200,
            "message": "",
            "data": {
                "originUrl": "https://...",
                "thumbUrl": "https://..."
            }
        }
    """
    from app.utils.file_helpers import FileHelper
    from app.utils.file_security import FileSecurityValidator
    from app.core.database import get_db_manager
    from app.config import get_settings
    import httpx

    settings = get_settings()

    # 1. 验证Pod归属
    user_id = user_info["user_id"]
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="无权访问此Pod")

    # 2. 验证文件路径安全性
    FileSecurityValidator.validate_path(file_path)

    # 3. 从Pod读取文件内容
    try:
        file_content = pod_file_manager.read_file(pod_name, file_path)
    except Exception as e:
        logger.error(f"Failed to read file from pod: {e}")
        raise HTTPException(status_code=404, detail=f"文件不存在: {str(e)}")

    # 4. 获取文件名和MIME类型
    filename = os.path.basename(file_path)
    mime_type = FileHelper.get_mime_type(filename)

    # 5. 获取用户的IM API Token
    db_user_id = user_info.get("user_id")  # user_id 就是数据库中的 id
    if not db_user_id:
        raise HTTPException(status_code=401, detail="无法获取用户Token")

    db_manager = get_db_manager()
    api_token = db_manager.get_user_token_by_id(db_user_id)
    if not api_token:
        raise HTTPException(status_code=401, detail="用户Token无效")

    # 6. 转发到IM系统
    im_url = f"{settings.im_api_url}/image/upload"
    headers = {"Token-Key": api_token}
    files = {"file": (filename, file_content, mime_type)}

    try:
        # 使用更长的超时时间以支持大文件上传 (300秒 = 5分钟)
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(im_url, headers=headers, files=files)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        logger.error(f"IM upload failed: {e.response.status_code} - {e.response.text}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"IM上传失败: {e.response.text}"
        )
    except httpx.TimeoutException as e:
        logger.error(f"IM upload timeout: {e}")
        raise HTTPException(status_code=504, detail=f"上传超时: 文件过大或网络较慢")
    except Exception as e:
        logger.error(f"Upload to IM failed: {e}")
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")


@router.post("/{pod_name}/files/im-upload-file")
async def im_upload_file(
    pod_name: str,
    file_path: str = Query(..., description="Pod内文件路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    从Pod读取普通文件并上传到IM系统

    Args:
        pod_name: Pod名称(如 vnc-166)
        file_path: Pod内文件路径(如 /root/workspace/document.pdf)

    Returns:
        {
            "code": 200,
            "message": "",
            "data": "https://file.s3.service.thinkgs.cn/box-im/file/..."
        }
    """
    from app.utils.file_helpers import FileHelper
    from app.utils.file_security import FileSecurityValidator
    from app.core.database import get_db_manager
    from app.config import get_settings
    import httpx

    settings = get_settings()

    # 1. 验证Pod归属
    user_id = user_info["user_id"]
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="无权访问此Pod")

    # 2. 验证文件路径安全性
    FileSecurityValidator.validate_path(file_path)

    # 3. 从Pod读取文件内容
    try:
        file_content = pod_file_manager.read_file(pod_name, file_path)
    except Exception as e:
        logger.error(f"Failed to read file from pod: {e}")
        raise HTTPException(status_code=404, detail=f"文件不存在: {str(e)}")

    # 4. 获取文件名和MIME类型
    filename = os.path.basename(file_path)
    mime_type = FileHelper.get_mime_type(filename)

    # 5. 获取用户的IM API Token
    db_user_id = user_info.get("user_id")  # user_id 就是数据库中的 id
    if not db_user_id:
        raise HTTPException(status_code=401, detail="无法获取用户Token")

    db_manager = get_db_manager()
    api_token = db_manager.get_user_token_by_id(db_user_id)
    if not api_token:
        raise HTTPException(status_code=401, detail="用户Token无效")

    # 6. 转发到IM系统
    im_url = f"{settings.im_api_url}/file/upload"
    headers = {"Token-Key": api_token}
    files = {"file": (filename, file_content, mime_type)}

    try:
        # 使用更长的超时时间以支持大文件上传 (300秒 = 5分钟)
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(im_url, headers=headers, files=files)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        logger.error(f"IM upload failed: {e.response.status_code} - {e.response.text}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"IM上传失败: {e.response.text}"
        )
    except httpx.TimeoutException as e:
        logger.error(f"IM upload timeout: {e}")
        raise HTTPException(status_code=504, detail=f"上传超时: 文件过大或网络较慢")
    except Exception as e:
        logger.error(f"Upload to IM failed: {e}")
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")


# Dependency injection functions
def get_current_user():
    """获取当前用户（从 main.py 导入）"""
    from app.main import get_current_user as _get_current_user
    return _get_current_user


def get_pod_file_manager():
    """获取 Pod 文件管理器实例"""
    from app.main import pod_file_manager
    return pod_file_manager
