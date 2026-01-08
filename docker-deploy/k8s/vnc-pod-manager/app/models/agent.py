"""智能体相关数据模型"""

from pydantic import BaseModel, HttpUrl, field_validator, model_validator
from typing import List, Optional, Dict, Any
from datetime import datetime


class MCPServer(BaseModel):
    """MCP 服务器配置

    支持两种传输类型：
    1. stdio: 本地进程（使用 command + args + env）
    2. http: 远程服务（使用 url + headers）
    """
    name: str  # 服务器名称
    transport: str  # 传输类型：'stdio' 或 'http'
    description: Optional[str] = None  # 服务器描述

    # Stdio 传输专用字段
    command: Optional[str] = None  # 命令，如 "npx"、"python"、"node"
    args: Optional[List[str]] = None  # 参数列表，如 ["-y", "@package/name"]
    env: Optional[Dict[str, str]] = None  # 环境变量字典

    # HTTP 传输专用字段
    url: Optional[str] = None  # HTTP 端点，如 "https://api.example.com/mcp/"
    headers: Optional[Dict[str, str]] = None  # HTTP 请求头

    @model_validator(mode='before')
    @classmethod
    def migrate_legacy_format(cls, data: Any) -> Any:
        """自动迁移旧格式 MCP 配置

        旧格式只有 url 字段，没有 transport 字段
        根据 url 的值自动判断 transport 类型
        """
        if isinstance(data, dict):
            # 如果已经有 transport 字段，直接返回
            if 'transport' in data:
                return data

            # 旧格式自动迁移
            if 'url' in data:
                url_value = data.get('url', '')

                # 判断是否为 HTTP URL
                if url_value.startswith('http://') or url_value.startswith('https://'):
                    # HTTP 传输
                    data['transport'] = 'http'
                    # url 字段保持不变
                    # headers 字段可能已经存在
                else:
                    # Stdio 传输（旧格式中 url 实际上是 command）
                    data['transport'] = 'stdio'
                    data['command'] = url_value
                    # args 和 env 字段可能已经存在
                    # 删除 url 字段（因为它实际上是 command）
                    if 'url' in data:
                        del data['url']

        return data


class MCPConfig(BaseModel):
    """MCP 配置"""
    enabled: bool
    servers: List[MCPServer] = []


class Skill(BaseModel):
    """技能配置"""
    name: str
    fileUrl: HttpUrl
    skillId: str
    description: str
    status: Optional[str] = None


class Workflow(BaseModel):
    """工作流配置"""
    id: str
    name: str
    description: str


class WorkflowConfig(BaseModel):
    """工作流配置"""
    enabled: bool
    workflows: List[Workflow] = []


class AgentData(BaseModel):
    """智能体数据（API 返回的 data 字段）"""
    id: int
    agentId: str
    agentName: str
    avatarUrl: str
    description: str
    systemPrompt: str  # 系统提示内容（直接写入 CLAUDE.md）
    model: Optional[str] = None
    skills: Optional[List[Skill]] = []
    workflow: Optional[WorkflowConfig] = None
    mcp: Optional[MCPConfig] = None
    userId: int
    createdTime: int
    updatedTime: int
    version: Optional[int] = 1  # 配置版本号（用于去重）


class AgentAPIResponse(BaseModel):
    """智能体 API 响应"""
    code: int
    message: str
    data: AgentData


class AgentInitRequest(BaseModel):
    """智能体初始化请求"""
    agent_id: str
    version: Optional[int] = None  # 可选的版本号，用于Redis缓存去重


class TaskProgress(BaseModel):
    """任务进度"""
    current_step: str  # 当前步骤：fetching_agent|installing_skills|creating_claude_md|configuring_mcp
    total_steps: int = 4  # 总步骤数
    skills_installed: int = 0  # 已安装技能数
    total_skills: int = 0  # 总技能数
    mcp_servers_configured: int = 0  # 已配置 MCP 服务器数
    total_mcp_servers: int = 0  # 总 MCP 服务器数


class TaskDetails(BaseModel):
    """任务详情"""
    skills_installed: List[str] = []  # 已安装的技能名称列表
    systemPrompt_created: bool = False  # CLAUDE.md 是否创建成功
    mcp_servers_initialized: List[str] = []  # 已初始化的 MCP 服务器名称列表


class AgentInitResponse(BaseModel):
    """智能体初始化响应（异步）"""
    status: str  # accepted
    task_id: str  # 任务 ID
    message: str


class TaskStatusResponse(BaseModel):
    """任务状态查询响应"""
    task_id: str
    pod_name: str
    agent_id: str
    status: str  # pending|processing|success|partial_success|failed
    progress: Optional[TaskProgress] = None
    result: Optional[TaskDetails] = None
    errors: List[str] = []
    created_at: str
    updated_at: str
    recommendations: Optional[List[str]] = None  # 推荐问题列表（智能体初始化完成后生成）
