"""FastAPI 依赖注入函数"""

from fastapi import Header, HTTPException
from typing import Optional

# 延迟导入避免循环依赖
def get_k8s_client():
    """Get the global K8sManager instance"""
    from app.main import k8s_manager
    if k8s_manager is None:
        raise HTTPException(status_code=500, detail="K8sManager not initialized")
    return k8s_manager


def get_pod_file_manager():
    """Get the global PodFileManager instance"""
    from app.main import pod_file_manager
    if pod_file_manager is None:
        raise HTTPException(status_code=500, detail="PodFileManager not initialized")
    return pod_file_manager


def get_office_manager():
    """Get the global OnlyOfficeManager instance"""
    from app.main import office_manager
    if office_manager is None:
        raise HTTPException(status_code=500, detail="OnlyOfficeManager not initialized")
    return office_manager


def get_office_token_manager():
    """Get the global OfficeTokenManager instance"""
    from app.main import office_token_manager
    if office_token_manager is None:
        raise HTTPException(status_code=500, detail="OfficeTokenManager not initialized")
    return office_token_manager


def get_skill_parser():
    """Get the global SkillParser instance"""
    from app.main import skill_parser
    if skill_parser is None:
        raise HTTPException(status_code=500, detail="SkillParser not initialized")
    return skill_parser


def get_task_manager():
    """Get the global TaskManager instance"""
    from app.main import task_manager
    if task_manager is None:
        raise HTTPException(status_code=500, detail="TaskManager not initialized")
    return task_manager


async def get_current_user(authorization: str = Header(None)):
    """Extract and validate user from Authorization header"""
    from app.main import token_manager

    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header missing")

    # Support both "Bearer token" and direct token
    token = authorization
    if authorization.startswith("Bearer "):
        token = authorization[7:]

    # Check if token is blacklisted
    if token_manager.is_blacklisted(token):
        raise HTTPException(status_code=401, detail="Token has been revoked")

    # Validate token
    user_info = token_manager.validate_token(token)
    if not user_info:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return user_info


async def get_current_user_with_query_token(
    token: Optional[str] = None,
    authorization: str = Header(None)
):
    """
    Extract and validate user from URL query parameter or Authorization header
    Priority: URL query parameter > Authorization header
    """
    from app.main import token_manager

    # 优先使用URL参数中的token
    auth_token = token

    # 如果URL参数中没有token，则尝试从header中获取
    if not auth_token and authorization:
        auth_token = authorization
        if authorization.startswith("Bearer "):
            auth_token = authorization[7:]

    # 如果两者都没有，返回401错误
    if not auth_token:
        raise HTTPException(status_code=401, detail="Token missing (provide via 'token' query parameter or Authorization header)")

    # Check if token is blacklisted
    if token_manager.is_blacklisted(auth_token):
        raise HTTPException(status_code=401, detail="Token has been revoked")

    # Validate token
    user_info = token_manager.validate_token(auth_token)
    if not user_info:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return user_info
