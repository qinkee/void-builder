"""技能管理 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, HttpUrl
from typing import Optional
import logging
import asyncio
from datetime import datetime

from app.dependencies import get_current_user, get_skill_parser

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/skills", tags=["skills"])


# ===== 请求/响应模型 =====

class SkillParseRequest(BaseModel):
    """技能解析请求"""
    file_url: HttpUrl  # 技能包文件URL
    timeout: Optional[int] = 300  # 超时时间（秒），默认5分钟

    class Config:
        json_schema_extra = {
            "example": {
                "file_url": "https://example.com/files/skill-package.zip",
                "timeout": 300
            }
        }


class SkillInfo(BaseModel):
    """技能信息"""
    skill_id: str  # 技能ID
    name: str  # 技能名称
    description: str  # 技能描述（中文）
    status: str  # 状态: PARSING, COMPLETED, FAILED
    error_message: Optional[str] = None  # 错误信息（如果失败）
    created_at: str  # 创建时间


# ===== 内存存储（用于存储技能解析状态） =====
# 生产环境应该使用数据库或 Redis
skill_storage = {}


# ===== API 端点 =====

@router.post("/parse", response_model=SkillInfo)
async def parse_skill(
    request: SkillParseRequest,
    background_tasks: BackgroundTasks,
    user_info: dict = Depends(get_current_user),
    skill_parser = Depends(get_skill_parser)
):
    """
    解析技能包（异步）

    - **file_url**: 技能包文件URL（zip, rar, tar.gz等格式）
    - **timeout**: 超时时间（秒），默认300秒

    返回技能ID，可以通过 GET /skills/{skill_id} 查询解析状态
    """
    user_id = user_info["user_id"]
    pod_name = f"vnc-{user_id}"

    # 生成技能ID
    skill_id = f"skill_{user_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}"

    # 初始化技能状态
    skill_info = {
        "skill_id": skill_id,
        "name": "技能解析中...",
        "description": str(request.file_url),
        "status": "PARSING",
        "error_message": None,
        "created_at": datetime.now().isoformat()
    }
    skill_storage[skill_id] = skill_info

    # 后台任务：解析技能包
    async def parse_skill_task():
        try:
            logger.info(f"Starting skill parse task for {skill_id}")

            # 调用技能解析器
            result = await skill_parser.parse_skill_package(
                pod_name=pod_name,
                file_url=str(request.file_url),
                timeout=request.timeout
            )

            # 更新技能信息
            skill_storage[skill_id]["name"] = result["name"]
            skill_storage[skill_id]["description"] = result["description"]
            skill_storage[skill_id]["status"] = "COMPLETED"

            logger.info(f"Skill parse completed: {skill_id}")

        except Exception as e:
            logger.error(f"Skill parse failed for {skill_id}: {e}")
            skill_storage[skill_id]["status"] = "FAILED"
            skill_storage[skill_id]["error_message"] = str(e)

    # 添加后台任务
    background_tasks.add_task(parse_skill_task)

    return SkillInfo(**skill_info)


@router.get("/{skill_id}", response_model=SkillInfo)
async def get_skill_info(
    skill_id: str,
    user_info: dict = Depends(get_current_user)
):
    """
    获取技能信息

    - **skill_id**: 技能ID
    """
    # 检查技能是否存在
    if skill_id not in skill_storage:
        raise HTTPException(status_code=404, detail="技能不存在")

    # 验证所有权（技能ID中包含用户ID）
    user_id = user_info["user_id"]
    if not skill_id.startswith(f"skill_{user_id}_"):
        raise HTTPException(status_code=403, detail="无权访问此技能")

    return SkillInfo(**skill_storage[skill_id])


@router.delete("/{skill_id}")
async def delete_skill(
    skill_id: str,
    user_info: dict = Depends(get_current_user)
):
    """
    删除技能

    - **skill_id**: 技能ID
    """
    # 检查技能是否存在
    if skill_id not in skill_storage:
        raise HTTPException(status_code=404, detail="技能不存在")

    # 验证所有权
    user_id = user_info["user_id"]
    if not skill_id.startswith(f"skill_{user_id}_"):
        raise HTTPException(status_code=403, detail="无权访问此技能")

    # 删除技能
    del skill_storage[skill_id]

    return {"message": "技能已删除", "skill_id": skill_id}


@router.get("/")
async def list_skills(user_info: dict = Depends(get_current_user)):
    """
    列出当前用户的所有技能
    """
    user_id = user_info["user_id"]

    # 过滤出当前用户的技能
    user_skills = [
        SkillInfo(**skill)
        for skill_id, skill in skill_storage.items()
        if skill_id.startswith(f"skill_{user_id}_")
    ]

    return {
        "skills": user_skills,
        "count": len(user_skills)
    }
