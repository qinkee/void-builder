"""任务管理器 - 管理异步任务的创建、状态更新和查询"""

import json
import uuid
import logging
from typing import Dict, Optional, Any
from datetime import datetime
from redis import Redis

from app.models.agent import TaskProgress, TaskDetails, TaskStatusResponse

logger = logging.getLogger(__name__)


class TaskManager:
    """异步任务管理器

    使用 Redis 存储任务状态，支持任务的创建、更新和查询
    """

    def __init__(self, redis_client: Redis, task_ttl: int = 86400):
        """
        初始化任务管理器

        Args:
            redis_client: Redis 客户端实例
            task_ttl: 任务数据在 Redis 中的 TTL（秒），默认 24 小时
        """
        self.redis = redis_client
        self.task_ttl = task_ttl

    def create_task(
        self,
        pod_name: str,
        agent_id: str,
        total_skills: int = 0,
        total_mcp_servers: int = 0
    ) -> str:
        """
        创建新任务

        Args:
            pod_name: Pod 名称
            agent_id: 智能体 ID
            total_skills: 总技能数
            total_mcp_servers: 总 MCP 服务器数

        Returns:
            任务 ID（UUID）
        """
        task_id = str(uuid.uuid4())

        task_data = {
            "task_id": task_id,
            "pod_name": pod_name,
            "agent_id": agent_id,
            "status": "pending",
            "progress": {
                "current_step": "pending",
                "total_steps": 4,
                "skills_installed": 0,
                "total_skills": total_skills,
                "mcp_servers_configured": 0,
                "total_mcp_servers": total_mcp_servers
            },
            "result": {
                "skills_installed": [],
                "systemPrompt_created": False,
                "mcp_servers_initialized": []
            },
            "errors": [],
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }

        # 存储到 Redis
        key = self._get_task_key(task_id)
        self.redis.setex(
            key,
            self.task_ttl,
            json.dumps(task_data, ensure_ascii=False)
        )

        logger.info(f"Created task: {task_id} for pod: {pod_name}, agent: {agent_id}")
        return task_id

    def get_task_status(self, task_id: str) -> Optional[TaskStatusResponse]:
        """
        获取任务状态

        Args:
            task_id: 任务 ID

        Returns:
            任务状态对象，如果任务不存在返回 None
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            logger.warning(f"Task not found: {task_id}")
            return None

        try:
            task_data = json.loads(task_data_str)

            # 构建响应对象
            return TaskStatusResponse(
                task_id=task_data["task_id"],
                pod_name=task_data["pod_name"],
                agent_id=task_data["agent_id"],
                status=task_data["status"],
                progress=TaskProgress(**task_data["progress"]) if task_data.get("progress") else None,
                result=TaskDetails(**task_data["result"]) if task_data.get("result") else None,
                errors=task_data.get("errors", []),
                created_at=task_data["created_at"],
                updated_at=task_data["updated_at"],
                recommendations=task_data.get("recommendations")
            )
        except Exception as e:
            logger.error(f"Failed to parse task data for {task_id}: {e}")
            return None

    def update_task_status(
        self,
        task_id: str,
        status: Optional[str] = None,
        current_step: Optional[str] = None,
        **kwargs
    ):
        """
        更新任务状态

        Args:
            task_id: 任务 ID
            status: 任务状态（pending|processing|success|partial_success|failed）
            current_step: 当前步骤
            **kwargs: 其他需要更新的字段
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            logger.error(f"Cannot update non-existent task: {task_id}")
            return

        try:
            task_data = json.loads(task_data_str)

            # 更新字段
            if status:
                task_data["status"] = status

            if current_step:
                task_data["progress"]["current_step"] = current_step

            # 更新其他字段
            for key_name, value in kwargs.items():
                if "." in key_name:
                    # 支持嵌套字段更新，如 "progress.skills_installed"
                    parts = key_name.split(".")
                    target = task_data
                    for part in parts[:-1]:
                        target = target.setdefault(part, {})
                    target[parts[-1]] = value
                else:
                    task_data[key_name] = value

            # 更新时间戳
            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存回 Redis
            self.redis.setex(
                self._get_task_key(task_id),
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.info(f"Updated task {task_id}: status={status}, step={current_step}")

        except Exception as e:
            logger.error(f"Failed to update task {task_id}: {e}")

    def add_skill_installed(self, task_id: str, skill_name: str):
        """
        添加已安装的技能

        Args:
            task_id: 任务 ID
            skill_name: 技能名称
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            return

        try:
            task_data = json.loads(task_data_str)

            # 添加到已安装技能列表
            if skill_name not in task_data["result"]["skills_installed"]:
                task_data["result"]["skills_installed"].append(skill_name)

            # 更新进度
            task_data["progress"]["skills_installed"] = len(task_data["result"]["skills_installed"])
            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存
            self.redis.setex(
                key,
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.info(f"Task {task_id}: Added skill {skill_name}")

        except Exception as e:
            logger.error(f"Failed to add skill for task {task_id}: {e}")

    def add_mcp_server_initialized(self, task_id: str, server_name: str):
        """
        添加已初始化的 MCP 服务器

        Args:
            task_id: 任务 ID
            server_name: 服务器名称
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            return

        try:
            task_data = json.loads(task_data_str)

            # 添加到已初始化 MCP 服务器列表
            if server_name not in task_data["result"]["mcp_servers_initialized"]:
                task_data["result"]["mcp_servers_initialized"].append(server_name)

            # 更新进度
            task_data["progress"]["mcp_servers_configured"] = len(task_data["result"]["mcp_servers_initialized"])
            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存
            self.redis.setex(
                key,
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.info(f"Task {task_id}: Added MCP server {server_name}")

        except Exception as e:
            logger.error(f"Failed to add MCP server for task {task_id}: {e}")

    def set_claude_md_created(self, task_id: str, created: bool = True):
        """
        设置 CLAUDE.md 创建状态

        Args:
            task_id: 任务 ID
            created: 是否创建成功
        """
        self.update_task_status(
            task_id,
            **{"result.systemPrompt_created": created}
        )

    def set_recommendations(self, task_id: str, recommendations: list):
        """
        设置推荐问题列表

        Args:
            task_id: 任务 ID
            recommendations: 推荐问题列表
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            logger.error(f"Cannot set recommendations for non-existent task: {task_id}")
            return

        try:
            task_data = json.loads(task_data_str)
            task_data["recommendations"] = recommendations
            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存回 Redis
            self.redis.setex(
                key,
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.info(f"Task {task_id}: Set {len(recommendations)} recommendations")

        except Exception as e:
            logger.error(f"Failed to set recommendations for task {task_id}: {e}")

    def add_error(self, task_id: str, error_message: str):
        """
        添加错误信息

        Args:
            task_id: 任务 ID
            error_message: 错误信息
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            return

        try:
            task_data = json.loads(task_data_str)

            # 添加错误信息
            if error_message not in task_data["errors"]:
                task_data["errors"].append(error_message)

            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存
            self.redis.setex(
                key,
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.warning(f"Task {task_id}: Added error: {error_message}")

        except Exception as e:
            logger.error(f"Failed to add error for task {task_id}: {e}")

    def complete_task(self, task_id: str):
        """
        标记任务完成

        根据错误列表自动判断是完全成功还是部分成功

        Args:
            task_id: 任务 ID
        """
        key = self._get_task_key(task_id)
        task_data_str = self.redis.get(key)

        if not task_data_str:
            return

        try:
            task_data = json.loads(task_data_str)

            # 根据错误列表判断状态
            if task_data["errors"]:
                task_data["status"] = "partial_success"
            else:
                task_data["status"] = "success"

            task_data["progress"]["current_step"] = "completed"
            task_data["updated_at"] = datetime.utcnow().isoformat()

            # 保存
            self.redis.setex(
                key,
                self.task_ttl,
                json.dumps(task_data, ensure_ascii=False)
            )

            logger.info(f"Task {task_id} completed with status: {task_data['status']}")

        except Exception as e:
            logger.error(f"Failed to complete task {task_id}: {e}")

    def fail_task(self, task_id: str, error_message: str):
        """
        标记任务失败

        Args:
            task_id: 任务 ID
            error_message: 失败原因
        """
        self.add_error(task_id, error_message)
        self.update_task_status(
            task_id,
            status="failed",
            current_step="failed"
        )

        logger.error(f"Task {task_id} failed: {error_message}")

    def _get_task_key(self, task_id: str) -> str:
        """
        获取任务在 Redis 中的 key

        Args:
            task_id: 任务 ID

        Returns:
            Redis key
        """
        return f"agent_task:{task_id}"
