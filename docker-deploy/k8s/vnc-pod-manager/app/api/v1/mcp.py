"""MCP 测试 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, Header
import logging

from app.dependencies import get_current_user
from app.models.mcp import MCPTestRequest, MCPTestResponse, MCPServerStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["MCP 测试"])


@router.post("/pods/{pod_name}/mcp/test", response_model=MCPTestResponse)
async def test_mcp_servers(
    pod_name: str,
    request: MCPTestRequest,
    authorization: str = Header(None),
    user_info: dict = Depends(get_current_user)
):
    """
    测试 MCP 服务器配置

    在用户的 VNC Pod 中测试 MCP 服务器配置，验证连接并获取可用工具列表。

    Args:
        pod_name: Pod 名称（格式：vnc-{user_id}）
        request: 包含 MCP 服务器配置列表的请求体
        authorization: Authorization header
        user_info: 当前用户信息（从 Token 中提取）

    Returns:
        MCPTestResponse: 包含每个服务器的测试结果
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to access this pod"
        )

    # 验证请求
    if not request.servers:
        return MCPTestResponse(
            results=[],
            total_servers=0,
            successful=0,
            failed=0
        )

    # 获取全局管理器实例
    from app.main import k8s_manager
    from app.config import settings
    from app.core.mcp_tester import MCPTester

    # 检查 Pod 是否存在且运行中
    try:
        pod = k8s_manager.v1.read_namespaced_pod(
            name=pod_name,
            namespace=settings.k8s_namespace_pods
        )
        if pod.status.phase != "Running":
            raise HTTPException(
                status_code=400,
                detail=f"Pod {pod_name} 不在运行状态: {pod.status.phase}"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to check pod status: {e}")
        raise HTTPException(
            status_code=404,
            detail=f"Pod {pod_name} 不存在或无法访问"
        )

    # 创建测试器实例
    tester = MCPTester(
        k8s_client=k8s_manager,
        namespace=settings.k8s_namespace_pods
    )

    try:
        # 执行测试
        results = await tester.test_mcp_servers(
            pod_name=pod_name,
            servers=request.servers,
            timeout=request.timeout
        )

        # 统计结果
        successful = sum(1 for r in results if r.status == MCPServerStatus.SUCCESS)
        failed = len(results) - successful

        logger.info(
            f"MCP test completed for pod {pod_name}: "
            f"{successful}/{len(results)} successful"
        )

        return MCPTestResponse(
            results=results,
            total_servers=len(results),
            successful=successful,
            failed=failed
        )

    except Exception as e:
        logger.error(f"MCP test failed for pod {pod_name}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"MCP 测试失败: {str(e)}"
        )
