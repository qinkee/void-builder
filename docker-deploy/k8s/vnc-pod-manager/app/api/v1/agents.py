"""智能体初始化 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Header
import logging

from app.dependencies import get_current_user
from app.models.agent import AgentInitRequest, AgentInitResponse, TaskStatusResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["智能体初始化"])


@router.post("/pods/{pod_name}/agents/init", response_model=AgentInitResponse)
async def initialize_agent(
    pod_name: str,
    request: AgentInitRequest,
    background_tasks: BackgroundTasks,
    authorization: str = Header(None),
    user_info: dict = Depends(get_current_user)
):
    """
    初始化智能体（异步）

    该接口会：
    1. 从 http://localhost:8888/agent/{agent_id} 获取智能体信息
    2. 下载并解压技能包到 /root/.claude/skills/{skill_name}/ 目录
    3. 根据 systemPrompt 创建 /root/workspace/CLAUDE.md 文件
    4. 安装和配置 MCP 服务器

    立即返回任务 ID，通过任务查询接口获取进度和结果

    Args:
        pod_name: Pod 名称
        request: 包含 agent_id 的请求体
        background_tasks: FastAPI 后台任务
        authorization: Authorization header（用于 IM API 认证）
        user_info: 当前用户信息（从 Token 中提取）

    Returns:
        AgentInitResponse: 包含任务 ID 的响应
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    # 提取 token（去掉 Bearer 前缀）
    user_token = authorization
    if authorization and authorization.startswith("Bearer "):
        user_token = authorization[7:]

    # 获取全局管理器实例
    from app.main import k8s_manager, task_manager, pod_file_manager, skill_parser, redis_client

    try:
        # 创建任务（初始状态）
        task_id = task_manager.create_task(
            pod_name=pod_name,
            agent_id=request.agent_id,
            total_skills=0,  # 初始不知道总数，获取智能体信息后更新
            total_mcp_servers=0
        )

        logger.info(f"Created task {task_id} for pod {pod_name}, agent {request.agent_id}, version {request.version}")

        # 创建初始化器实例
        from app.core.agent_initializer import AgentInitializer
        from app.config import settings

        initializer = AgentInitializer(
            k8s_client=k8s_manager,
            namespace=settings.k8s_namespace_pods,
            pod_file_manager=pod_file_manager,
            skill_parser=skill_parser,
            task_manager=task_manager,
            redis_client=redis_client
        )

        # 将初始化任务添加到后台任务
        background_tasks.add_task(
            initializer.initialize_agent,
            pod_name=pod_name,
            agent_id=request.agent_id,
            task_id=task_id,
            user_token=user_token,  # 传递用户 token 用于 IM API 认证
            timeout=600,  # 10分钟超时
            version=request.version  # 传递版本号
        )

        logger.info(f"Started background task for agent initialization: task_id={task_id}")

        return AgentInitResponse(
            status="accepted",
            task_id=task_id,
            message="Agent initialization started. Use task_id to query progress."
        )

    except Exception as e:
        logger.error(f"Failed to initialize agent for pod {pod_name}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to start agent initialization: {str(e)}"
        )


@router.get("/pods/{pod_name}/agents/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(
    pod_name: str,
    task_id: str,
    user_info: dict = Depends(get_current_user)
):
    """
    查询智能体初始化任务状态

    Args:
        pod_name: Pod 名称
        task_id: 任务 ID
        user_info: 当前用户信息

    Returns:
        TaskStatusResponse: 任务状态详情
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    # 获取全局任务管理器
    from app.main import task_manager

    try:
        # 查询任务状态
        task_status = task_manager.get_task_status(task_id)

        if not task_status:
            raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")

        # 验证任务归属
        if task_status.pod_name != pod_name:
            raise HTTPException(
                status_code=403,
                detail="Task does not belong to this pod"
            )

        return task_status

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get task status for {task_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve task status: {str(e)}"
        )
