"""
聊天归档符号链接管理 API
用于实时同步用户的私聊和群聊符号链接
"""

import logging
from typing import List, Dict, Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from kubernetes.stream import stream

from app.core.k8s_client import K8sManager
from app.dependencies import get_k8s_client
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


def exec_pod_command(k8s: K8sManager, pod_name: str, command: List[str]) -> str:
    """
    在 Pod 中执行命令

    Args:
        k8s: K8s 客户端
        pod_name: Pod 名称
        command: 要执行的命令

    Returns:
        命令输出
    """
    try:
        resp = stream(
            k8s.v1.connect_get_namespaced_pod_exec,
            pod_name,
            settings.k8s_namespace_pods,
            command=command,
            stderr=True,
            stdin=False,
            stdout=True,
            tty=False,
            _preload_content=True
        )
        return resp
    except Exception as e:
        raise Exception(f"执行命令失败: {str(e)}")


class SyncChatsRequest(BaseModel):
    """同步聊天链接请求"""
    user_id: int = Field(..., description="用户ID", gt=0)
    private_chat_ids: List[str] = Field(default_factory=list, description="私聊会话ID列表（格式：{minUid}-{maxUid}）")
    group_ids: List[int] = Field(default_factory=list, description="群聊ID列表")


class SyncChatsResponse(BaseModel):
    """同步聊天链接响应"""
    success: bool = Field(..., description="是否成功")
    message: str = Field(..., description="响应消息")
    private_chats_synced: int = Field(..., description="成功同步的私聊数量")
    groups_synced: int = Field(..., description="成功同步的群聊数量")
    errors: List[str] = Field(default_factory=list, description="错误信息列表")


@router.post("/sync", response_model=SyncChatsResponse, summary="同步用户聊天符号链接")
async def sync_user_chats(
    request: SyncChatsRequest,
    k8s: K8sManager = Depends(get_k8s_client)
) -> SyncChatsResponse:
    """
    实时同步用户的私聊和群聊符号链接到 Pod

    该接口用于：
    - 用户新加入私聊或群聊时，实时创建对应的符号链接
    - 前端从 IM API 获取用户的聊天列表后，调用此接口同步到 VNC Pod

    Args:
        request: 包含用户ID、私聊ID列表和群聊ID列表
        k8s: K8s 客户端（自动注入）

    Returns:
        同步结果，包括成功数量和错误信息

    Raises:
        HTTPException: 当同步过程出现错误时
    """
    logger.info(f"开始同步用户聊天链接: user_id={request.user_id}, "
                f"private_chats={len(request.private_chat_ids)}, "
                f"groups={len(request.group_ids)}")

    errors = []
    private_chats_synced = 0
    groups_synced = 0

    try:
        # 1. 查找用户对应的 Pod
        pod_name = f"vnc-{request.user_id}"

        # 检查 Pod 是否存在且运行中
        try:
            pod = k8s.get_pod(pod_name)
            if not pod:
                raise HTTPException(
                    status_code=404,
                    detail=f"Pod不存在: {pod_name}。请确保用户的VNC Pod已启动。"
                )

            pod_status = pod.status.phase
            if pod_status != "Running":
                raise HTTPException(
                    status_code=400,
                    detail=f"Pod状态异常: {pod_status}。只能同步运行中的Pod。"
                )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"检查Pod状态失败: {e}")
            raise HTTPException(status_code=500, detail=f"检查Pod状态失败: {str(e)}")

        # 2. Pod 内的目录配置
        archive_dir = "/root/.archive"
        im_dir = "/root/im"

        # 3. 🔥 性能优化：批量处理所有符号链接（一次 API 调用）
        # 构建批量处理脚本
        script_lines = [
            f"mkdir -p {im_dir}",
            "# 统计成功数量",
            "private_count=0",
            "group_count=0"
        ]

        # 添加私聊处理逻辑
        for chat_id in request.private_chat_ids:
            script_lines.extend([
                f"# 处理私聊: {chat_id}",
                f"if [ -d '{archive_dir}/private-{chat_id}' ]; then",
                f"  rm -f '{im_dir}/private-{chat_id}'",
                f"  ln -sf '{archive_dir}/private-{chat_id}' '{im_dir}/private-{chat_id}' && private_count=$((private_count + 1))",
                "fi"
            ])

        # 添加群聊处理逻辑
        for group_id in request.group_ids:
            script_lines.extend([
                f"# 处理群聊: {group_id}",
                f"if [ -d '{archive_dir}/group-{group_id}' ]; then",
                f"  rm -f '{im_dir}/group-{group_id}'",
                f"  ln -sf '{archive_dir}/group-{group_id}' '{im_dir}/group-{group_id}' && group_count=$((group_count + 1))",
                "fi"
            ])

        # 输出统计信息
        script_lines.append("echo \"$private_count $group_count\"")

        batch_script = "\n".join(script_lines)

        try:
            # 🚀 一次性执行所有命令（替代 60+ 次 API 调用）
            output = exec_pod_command(k8s, pod_name, ["sh", "-c", batch_script])

            # 解析输出获取成功数量
            if output and output.strip():
                try:
                    counts = output.strip().split()
                    if len(counts) >= 2:
                        private_chats_synced = int(counts[0])
                        groups_synced = int(counts[1])
                except (ValueError, IndexError) as e:
                    logger.warning(f"解析同步结果失败: {e}, output: {output}")
                    # 降级方案：假设全部成功
                    private_chats_synced = len(request.private_chat_ids)
                    groups_synced = len(request.group_ids)
            else:
                # 如果没有输出，假设全部成功
                private_chats_synced = len(request.private_chat_ids)
                groups_synced = len(request.group_ids)

            logger.info(f"批量同步完成: 私聊 {private_chats_synced}/{len(request.private_chat_ids)}, "
                       f"群聊 {groups_synced}/{len(request.group_ids)}")

        except Exception as e:
            error_msg = f"批量创建符号链接失败: {str(e)}"
            logger.error(error_msg)
            errors.append(error_msg)
            # 失败时设置为 0
            private_chats_synced = 0
            groups_synced = 0

        # 6. 返回结果
        success = (private_chats_synced > 0 or groups_synced > 0) and len(errors) == 0
        message = f"同步完成: 私聊 {private_chats_synced}/{len(request.private_chat_ids)}, " \
                  f"群聊 {groups_synced}/{len(request.group_ids)}"

        if errors:
            message += f" (有 {len(errors)} 个错误)"

        logger.info(f"用户聊天链接同步完成: user_id={request.user_id}, "
                   f"private_chats_synced={private_chats_synced}, "
                   f"groups_synced={groups_synced}, "
                   f"errors={len(errors)}")

        return SyncChatsResponse(
            success=success,
            message=message,
            private_chats_synced=private_chats_synced,
            groups_synced=groups_synced,
            errors=errors
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"同步用户聊天链接失败: user_id={request.user_id}, error={e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"同步失败: {str(e)}")


@router.get("/{user_id}/status", summary="获取用户聊天符号链接状态")
async def get_user_chats_status(
    user_id: int,
    k8s: K8sManager = Depends(get_k8s_client)
) -> Dict:
    """
    获取用户当前的聊天符号链接状态

    Args:
        user_id: 用户ID
        k8s: K8s 客户端（自动注入）

    Returns:
        符号链接状态信息
    """
    try:
        pod_name = f"vnc-{user_id}"

        # 检查 Pod 是否存在
        pod = k8s.get_pod(pod_name)
        if not pod:
            raise HTTPException(status_code=404, detail=f"Pod不存在: {pod_name}")

        im_dir = "/root/im"

        # 列出所有符号链接
        ls_cmd = ["find", im_dir, "-maxdepth", "1", "-type", "l"]
        try:
            output = exec_pod_command(k8s, pod_name, ls_cmd)
            links = [line.strip() for line in output.split('\n') if line.strip()]
        except Exception as e:
            logger.warning(f"列出符号链接失败: {e}")
            links = []

        # 统计私聊和群聊链接数量
        private_chats = [link for link in links if "/private-" in link]
        groups = [link for link in links if "/group-" in link]

        return {
            "user_id": user_id,
            "pod_name": pod_name,
            "pod_status": pod.status.phase,
            "im_directory": im_dir,
            "total_links": len(links),
            "private_chats": len(private_chats),
            "groups": len(groups),
            "links": [link.split('/')[-1] for link in links]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取聊天链接状态失败: user_id={user_id}, error={e}")
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")
