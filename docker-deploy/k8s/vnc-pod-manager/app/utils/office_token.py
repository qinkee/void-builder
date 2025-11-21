"""OnlyOffice 临时访问 Token 管理"""

import jwt
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict
from fastapi import HTTPException


class OfficeTokenManager:
    """OnlyOffice 文件访问临时 Token 管理器"""

    def __init__(self, secret_key: str):
        """
        初始化

        Args:
            secret_key: JWT 签名密钥
        """
        self.secret_key = secret_key
        self.algorithm = "HS256"

    def generate_file_token(
        self,
        pod_name: str,
        file_path: str,
        user_id: str,
        expires_hours: int = 1
    ) -> str:
        """
        生成文件访问临时 token

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            user_id: 用户 ID
            expires_hours: 过期时间（小时）

        Returns:
            JWT token
        """
        payload = {
            "pod_name": pod_name,
            "file_path": file_path,
            "user_id": user_id,
            "iat": datetime.utcnow(),
            "exp": datetime.utcnow() + timedelta(hours=expires_hours)
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

    def verify_file_token(self, token: str) -> Dict[str, str]:
        """
        验证文件访问 token

        Args:
            token: JWT token

        Returns:
            解码后的 payload

        Raises:
            HTTPException: token 无效或过期
        """
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=401, detail="Token expired")
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=401, detail="Invalid token")

    @staticmethod
    def generate_document_key(pod_name: str, file_path: str, version: Optional[str] = None) -> str:
        """
        生成 OnlyOffice 文档唯一 key

        OnlyOffice 使用 key 来识别文档和缓存编辑状态
        相同的 key 表示同一个文档，key 变化表示文档有更新

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            version: 文件版本（可选，用于强制刷新）

        Returns:
            文档唯一标识
        """
        # 使用 pod_name + file_path + version 生成唯一 key
        content = f"{pod_name}:{file_path}"
        if version:
            content += f":{version}"

        # 生成 SHA256 哈希
        return hashlib.sha256(content.encode()).hexdigest()
