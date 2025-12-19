"""OnlyOffice 集成 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse
import logging

from app.dependencies import get_current_user, get_office_manager, get_pod_file_manager, get_office_token_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/office", tags=["onlyoffice"])


@router.get("/preview-config")
async def get_preview_config(
    pod_name: str = Query(..., description="Pod 名称"),
    file_path: str = Query(..., description="文件路径"),
    readonly: bool = Query(False, description="只读模式"),
    user_info: dict = Depends(get_current_user),
    office_manager = Depends(get_office_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    生成 OnlyOffice 预览配置

    前端使用此接口获取配置后，初始化 OnlyOffice 编辑器

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    - **readonly**: 是否只读模式
    """
    user_id = user_info["user_id"]
    username = user_info.get("username", "User")

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 验证文件存在
        file_info = pod_file_manager.get_file_info(pod_name, file_path)

        # 验证是否为 Office 文件
        if not file_info.get("is_office"):
            raise HTTPException(
                status_code=400,
                detail="File is not an Office document"
            )

        # 生成 OnlyOffice 配置
        config = office_manager.generate_editor_config(
            pod_name=pod_name,
            file_path=file_path,
            user_id=user_id,
            username=username,
            readonly=readonly
        )

        # 返回配置和 OnlyOffice 服务 URL
        from app.config import settings
        return {
            "onlyoffice_url": settings.onlyoffice_public_url,
            "config": config
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate preview config: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download")
async def download_for_onlyoffice(
    token: str = Query(..., description="临时访问 token"),
    office_token_manager = Depends(get_office_token_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    OnlyOffice 文件下载端点（支持大文件流式传输）

    此端点由 OnlyOffice 服务调用，不需要常规认证
    使用临时 token 验证

    对于大文件（>50MB）使用流式传输，小文件直接返回

    - **token**: 临时访问 token
    """
    try:
        # 验证临时 token
        payload = office_token_manager.verify_file_token(token)

        pod_name = payload["pod_name"]
        file_path = payload["file_path"]

        from app.utils.file_helpers import FileHelper
        import os
        from urllib.parse import quote

        filename = os.path.basename(file_path)
        mime_type = FileHelper.get_mime_type(filename)

        # RFC 5987 编码，支持中文文件名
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
        logger.error(f"OnlyOffice download failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/callback")
async def onlyoffice_callback(
    request: Request,
    token: str = Query(..., description="临时访问 token"),
    office_token_manager = Depends(get_office_token_manager),
    office_manager = Depends(get_office_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    OnlyOffice 保存回调端点

    此端点由 OnlyOffice 服务调用，当文档被编辑保存时触发

    - **token**: 临时访问 token
    """
    try:
        # 验证临时 token
        payload = office_token_manager.verify_file_token(token)

        pod_name = payload["pod_name"]
        file_path = payload["file_path"]

        # 获取回调数据
        callback_data = await request.json()

        logger.info(f"OnlyOffice callback: {callback_data}")

        # 处理回调
        result = office_manager.handle_callback(callback_data)

        # 如果需要保存文件
        if result.get("should_save"):
            download_url = result.get("download_url")
            if download_url:
                # 从 OnlyOffice 下载编辑后的文件
                edited_content = await office_manager.download_edited_file(download_url)

                # 保存到 Pod
                pod_file_manager.write_file(pod_name, file_path, edited_content)

                logger.info(f"File saved successfully: {file_path}")

        return {"error": 0}

    except Exception as e:
        logger.error(f"OnlyOffice callback failed: {e}")
        return {"error": 1}


# Dependency injection functions
def get_current_user():
    """获取当前用户"""
    from app.main import get_current_user as _get_current_user
    return _get_current_user


def get_office_manager():
    """获取 OnlyOffice 管理器实例"""
    from app.main import office_manager
    return office_manager


def get_office_token_manager():
    """获取 OnlyOffice Token 管理器实例"""
    from app.main import office_token_manager
    return office_token_manager


def get_pod_file_manager():
    """获取 Pod 文件管理器实例"""
    from app.main import pod_file_manager
    return pod_file_manager
