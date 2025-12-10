"""技能管理 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, HttpUrl
from typing import Optional
import logging
import asyncio
import json
from datetime import datetime

from app.dependencies import get_current_user, get_skill_parser

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pods", tags=["skills"])

# Redis key 过期时间：3天（秒）
SKILL_REDIS_TTL = 259200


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


# ===== Redis 辅助函数 =====

def get_redis_client():
    """获取Redis客户端"""
    from app.main import redis_client
    if redis_client is None:
        raise HTTPException(status_code=500, detail="Redis not available")
    return redis_client


def save_skill_to_redis(skill_id: str, skill_info: dict):
    """保存技能信息到Redis"""
    redis = get_redis_client()
    key = f"skill:{skill_id}"
    redis.setex(key, SKILL_REDIS_TTL, json.dumps(skill_info))
    logger.debug(f"Saved skill to Redis: {skill_id}")


def get_skill_from_redis(skill_id: str) -> Optional[dict]:
    """从Redis获取技能信息"""
    redis = get_redis_client()
    key = f"skill:{skill_id}"
    data = redis.get(key)
    if data:
        logger.debug(f"Retrieved skill from Redis: {skill_id}")
        return json.loads(data)
    return None


def delete_skill_from_redis(skill_id: str):
    """从Redis删除技能信息"""
    redis = get_redis_client()
    key = f"skill:{skill_id}"
    redis.delete(key)
    logger.debug(f"Deleted skill from Redis: {skill_id}")


def list_user_skills_from_redis(user_id: str) -> list:
    """列出用户的所有技能"""
    redis = get_redis_client()
    pattern = f"skill:skill_{user_id}_*"
    skills = []

    for key in redis.scan_iter(match=pattern):
        data = redis.get(key)
        if data:
            skills.append(json.loads(data))

    logger.debug(f"Listed {len(skills)} skills for user {user_id}")
    return skills


# ===== API 端点 =====

@router.post("/{pod_name}/skills/parse", response_model=SkillInfo)
async def parse_skill(
    pod_name: str,
    request: SkillParseRequest,
    background_tasks: BackgroundTasks,
    user_info: dict = Depends(get_current_user),
    skill_parser = Depends(get_skill_parser)
):
    """
    解析技能包（异步）

    - **pod_name**: Pod 名称
    - **file_url**: 技能包文件URL（zip, rar, tar.gz等格式）
    - **timeout**: 超时时间（秒），默认300秒

    返回技能ID，可以通过 GET /pods/{pod_name}/skills/{skill_id} 查询解析状态
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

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

    # 保存到Redis
    save_skill_to_redis(skill_id, skill_info)

    # 后台任务：解析技能包
    async def parse_skill_task():
        try:
            logger.info(f"[SkillParse] Starting task for {skill_id}, pod: {pod_name}, file_url: {request.file_url}")

            # 调用技能解析器
            result = await skill_parser.parse_skill_package(
                pod_name=pod_name,
                file_url=str(request.file_url),
                timeout=request.timeout
            )

            # 从Redis获取当前状态并更新
            current_info = get_skill_from_redis(skill_id)
            if current_info:
                current_info["name"] = result["name"]
                current_info["description"] = result["description"]
                current_info["status"] = "COMPLETED"
                save_skill_to_redis(skill_id, current_info)

            logger.info(f"[SkillParse] Completed: {skill_id}, name: {result['name']}")

        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            logger.error(f"[SkillParse] Failed for {skill_id}: {error_msg}", exc_info=True)

            # 更新为失败状态
            current_info = get_skill_from_redis(skill_id)
            if current_info:
                current_info["status"] = "FAILED"
                current_info["error_message"] = error_msg
                save_skill_to_redis(skill_id, current_info)

    # 添加后台任务
    background_tasks.add_task(parse_skill_task)

    return SkillInfo(**skill_info)


@router.get("/{pod_name}/skills/{skill_id}", response_model=SkillInfo)
async def get_skill_info(
    pod_name: str,
    skill_id: str,
    user_info: dict = Depends(get_current_user)
):
    """
    获取技能信息

    - **pod_name**: Pod 名称
    - **skill_id**: 技能ID
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    # 从Redis获取技能信息
    skill_info = get_skill_from_redis(skill_id)
    if not skill_info:
        raise HTTPException(status_code=404, detail="技能不存在")

    # 验证所有权（技能ID中包含用户ID）
    if not skill_id.startswith(f"skill_{user_id}_"):
        raise HTTPException(status_code=403, detail="无权访问此技能")

    return SkillInfo(**skill_info)


@router.delete("/{pod_name}/skills/{skill_id}")
async def delete_skill(
    pod_name: str,
    skill_id: str,
    user_info: dict = Depends(get_current_user)
):
    """
    删除技能

    - **pod_name**: Pod 名称
    - **skill_id**: 技能ID
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    # 从Redis获取技能信息
    skill_info = get_skill_from_redis(skill_id)
    if not skill_info:
        raise HTTPException(status_code=404, detail="技能不存在")

    # 验证所有权
    if not skill_id.startswith(f"skill_{user_id}_"):
        raise HTTPException(status_code=403, detail="无权访问此技能")

    # 从Redis删除技能
    delete_skill_from_redis(skill_id)

    return {"message": "技能已删除", "skill_id": skill_id}


@router.get("/{pod_name}/skills")
async def list_skills(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    列出当前 Pod 的所有技能

    - **pod_name**: Pod 名称
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    # 从Redis获取用户的所有技能
    user_skills = list_user_skills_from_redis(str(user_id))

    # 转换为SkillInfo对象列表
    skills = [SkillInfo(**skill) for skill in user_skills]

    return {
        "skills": skills,
        "count": len(skills)
    }
