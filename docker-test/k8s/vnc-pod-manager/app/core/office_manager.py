"""OnlyOffice 集成管理器"""

import logging
import httpx
from typing import Dict, Optional
from datetime import datetime

from app.utils.office_token import OfficeTokenManager
from app.utils.file_helpers import FileHelper

logger = logging.getLogger(__name__)


class OnlyOfficeManager:
    """OnlyOffice 文档预览和编辑管理器"""

    def __init__(
        self,
        onlyoffice_url: str,
        api_base_url: str,
        token_manager: OfficeTokenManager
    ):
        """
        初始化

        Args:
            onlyoffice_url: OnlyOffice 服务地址
            api_base_url: API 基础地址（用于回调）
            token_manager: Token 管理器
        """
        self.onlyoffice_url = onlyoffice_url
        self.api_base_url = api_base_url
        self.token_manager = token_manager

    def generate_editor_config(
        self,
        pod_name: str,
        file_path: str,
        user_id: str,
        username: str,
        readonly: bool = False
    ) -> Dict:
        """
        生成 OnlyOffice 编辑器配置

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            user_id: 用户 ID
            username: 用户名
            readonly: 是否只读模式

        Returns:
            OnlyOffice 配置 JSON
        """
        # 生成临时访问 token
        file_token = self.token_manager.generate_file_token(
            pod_name=pod_name,
            file_path=file_path,
            user_id=user_id,
            expires_hours=2  # 2小时有效期
        )

        # 生成文档唯一 key
        doc_key = self.token_manager.generate_document_key(
            pod_name=pod_name,
            file_path=file_path,
            version=str(int(datetime.utcnow().timestamp()))  # 使用时间戳作为版本
        )

        # 获取文件类型
        filename = file_path.split('/')[-1]
        doc_type = FileHelper.get_document_type(filename)
        file_ext = FileHelper.get_file_extension(filename).lstrip('.')

        if not doc_type:
            raise ValueError(f"Unsupported file type: {filename}")

        # 构造配置
        config = {
            "documentType": doc_type,
            "document": {
                "title": filename,
                "url": f"{self.api_base_url}/api/v1/office/download?token={file_token}",
                "fileType": file_ext,
                "key": doc_key,
                "permissions": {
                    "edit": not readonly,
                    "download": True,
                    "print": True,
                    "review": not readonly
                }
            },
            "editorConfig": {
                "mode": "view" if readonly else "edit",
                "lang": "zh-CN",
                "callbackUrl": f"{self.api_base_url}/api/v1/office/callback?token={file_token}",
                "user": {
                    "id": user_id,
                    "name": username
                },
                "customization": {
                    "autosave": True,
                    "forcesave": True,
                    "comments": True,
                    "zoom": 100
                }
            }
        }

        return {
            "onlyoffice_url": self.onlyoffice_url,
            "config": config
        }

    async def download_edited_file(self, download_url: str) -> bytes:
        """
        从 OnlyOffice 下载编辑后的文件

        Args:
            download_url: OnlyOffice 提供的下载 URL

        Returns:
            文件内容
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(download_url)
                response.raise_for_status()
                return response.content

        except Exception as e:
            logger.error(f"Failed to download edited file from OnlyOffice: {e}")
            raise

    def handle_callback(self, callback_data: Dict) -> Dict:
        """
        处理 OnlyOffice 回调

        OnlyOffice 回调状态码:
        - 0: 未知错误
        - 1: 文档正在编辑
        - 2: 文档准备保存
        - 3: 文档保存错误
        - 4: 文档关闭无修改
        - 6: 文档正在编辑，正在强制保存
        - 7: 文档保存错误，正在强制保存

        Args:
            callback_data: OnlyOffice 回调数据

        Returns:
            响应数据
        """
        status = callback_data.get('status')

        logger.info(f"OnlyOffice callback received: status={status}, key={callback_data.get('key')}")

        # 需要保存文件的状态
        if status in [2, 6]:
            download_url = callback_data.get('url')
            if download_url:
                return {
                    "error": 0,
                    "download_url": download_url,
                    "should_save": True
                }
            else:
                logger.error("Callback status is 2/6 but no download URL provided")
                return {"error": 1, "should_save": False}

        # 其他状态直接返回成功
        return {"error": 0, "should_save": False}
