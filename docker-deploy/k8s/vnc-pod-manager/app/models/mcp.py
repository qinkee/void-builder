"""MCP 测试相关数据模型"""

from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from enum import Enum


class MCPServerStatus(str, Enum):
    """MCP 服务器状态"""
    LOADING = "loading"     # 测试进行中
    SUCCESS = "success"     # 服务器正常工作
    ERROR = "error"         # 服务器测试失败


class MCPTool(BaseModel):
    """MCP 工具定义"""
    name: str                                      # 工具名称
    description: Optional[str] = None              # 工具描述
    inputSchema: Optional[Dict[str, Any]] = None   # 输入参数 schema


class MCPServerTestResult(BaseModel):
    """单个 MCP 服务器的测试结果"""
    name: str                                      # 服务器名称
    status: MCPServerStatus                        # 测试状态
    tools: List[MCPTool] = []                      # 可用工具列表
    error_message: Optional[str] = None            # 错误信息（如果失败）
    latency_ms: Optional[int] = None               # 测试耗时（毫秒）


class MCPTestRequest(BaseModel):
    """MCP 测试请求"""
    servers: List[Dict[str, Any]]                  # MCP 服务器配置列表
    timeout: int = 60                              # 每个服务器的超时时间（秒）


class MCPTestResponse(BaseModel):
    """MCP 测试响应"""
    results: List[MCPServerTestResult]             # 测试结果列表
    total_servers: int                             # 总服务器数
    successful: int                                # 成功数
    failed: int                                    # 失败数
