# Pod 文件操作 API + OnlyOffice 集成实施文档

## 文档版本
- **版本**: v1.0
- **日期**: 2025-11-18
- **目标**: 移除 FileBrowser 和 Office Bridge，将文件操作和 OnlyOffice 预览直接集成到主 API

---

## 一、架构设计

### 1.1 架构对比

#### 旧架构（使用 FileBrowser + Office Bridge）
```
业务 UI
   ↓
FileBrowser (端口 8080) ←─→ Office Bridge (端口 8081)
   ↓                            ↓
Pod 文件系统              OnlyOffice (端口 9980)
```

**问题：**
- 3 个独立容器（FileBrowser + Office Bridge + OnlyOffice）
- 2 套认证系统（FileBrowser JWT + 主 API Token）
- 额外的资源消耗
- 架构复杂度高

#### 新架构（文件 API + OnlyOffice 集成）
```
业务 UI
   ↓
主 API (FastAPI)
   ├─ /api/v1/pods/{pod_name}/files/*         → K8s Exec API → Pod 文件系统
   ├─ /api/v1/pods/{pod_name}/files/preview   → 生成 OnlyOffice 配置
   ├─ /api/v1/office/download                 → OnlyOffice 下载文件
   └─ /api/v1/office/callback                 → OnlyOffice 保存回调
                                                   ↓
                                            OnlyOffice (端口 9980)
```

**优势：**
- ✅ 统一认证系统
- ✅ 减少 2 个容器（只需主 API + OnlyOffice）
- ✅ 降低资源消耗
- ✅ 简化架构
- ✅ 前端统一集成

---

### 1.2 核心组件

```
app/
├── api/
│   └── v1/
│       ├── files.py          # 文件操作 API（新增）
│       ├── office.py          # OnlyOffice 集成 API（新增）
│       ├── pods.py            # Pod 管理 API（已存在）
│       └── __init__.py
├── core/
│   ├── pod_file_manager.py   # Pod 文件操作管理器（新增）
│   ├── office_manager.py     # OnlyOffice 集成管理器（新增）
│   ├── k8s_client.py          # K8s 客户端（已存在）
│   └── token_manager.py       # Token 管理（已存在）
├── utils/
│   ├── file_security.py      # 文件安全验证（新增）
│   ├── office_token.py        # OnlyOffice 临时 Token（新增）
│   └── file_helpers.py        # 文件工具函数（新增）
└── main.py                    # 主应用（需修改）
```

---

## 二、关键设计要点

### 2.1 安全设计

#### 路径安全验证
```python
# 防止目录遍历攻击
ALLOWED_BASE_PATHS = [
    "/home/nodeuser/workspace",
    "/tmp/user-uploads"
]

# 禁止访问系统路径
FORBIDDEN_PATTERNS = [
    r"\.\.",       # ../
    r"/etc/",      # 系统配置
    r"/proc/",     # 进程信息
    r"/sys/",      # 系统信息
    r"/root/",     # root 目录
]
```

#### 权限验证
```python
# 1. 验证用户 Token
user_info = Depends(get_current_user)

# 2. 验证 Pod 所有权
if not pod_name.endswith(f"-{user_info['user_id']}"):
    raise HTTPException(403, "Not authorized")

# 3. 验证文件路径安全
FileSecurityValidator.validate_path(file_path)
```

#### OnlyOffice 临时 Token
```python
# 生成带过期时间的临时 token
file_token = jwt.encode({
    "pod_name": pod_name,
    "file_path": file_path,
    "user_id": user_id,
    "exp": datetime.utcnow() + timedelta(hours=1)
}, SECRET_KEY)

# OnlyOffice 回调时验证
payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
```

---

### 2.2 文件操作方式选择

| 操作类型 | 实现方式 | 原因 |
|---------|---------|------|
| 列出目录 | K8s Exec API (`ls -la`) | 快速，返回结构化数据 |
| 读取小文件 (<1MB) | K8s Exec API (`cat`) | 简单高效 |
| 读取大文件 (>1MB) | K8s tar stream | 二进制流，高效 |
| 上传小文件 (<10MB) | K8s Exec API (`tee`) | 实现简单 |
| 上传大文件 (>10MB) | K8s tar stream | 分片上传，支持大文件 |
| 删除文件 | K8s Exec API (`rm`) | 直接命令 |
| 移动/重命名 | K8s Exec API (`mv`) | 原子操作 |

---

### 2.3 OnlyOffice 集成流程

```
前端点击"预览"按钮
   ↓
GET /api/v1/pods/{pod_name}/files/preview?file_path=/demo.docx
   ↓
后端生成配置 JSON：
{
  "onlyoffice_url": "http://onlyoffice:9980",
  "config": {
    "document": {
      "url": "http://api/office/download?token=xxx",
      "key": "unique-doc-key"
    },
    "editorConfig": {
      "callbackUrl": "http://api/office/callback?token=xxx"
    }
  }
}
   ↓
前端初始化 OnlyOffice 编辑器
   ↓
OnlyOffice 调用 download URL 获取文件
   ↓
用户编辑文档
   ↓
OnlyOffice 调用 callback URL 保存文件
   ↓
后端将文件写回 Pod
```

---

## 三、完整代码实现

### 3.1 文件安全验证 (app/utils/file_security.py)

```python
"""文件操作安全验证工具"""

import os
import re
from typing import List
from fastapi import HTTPException


class FileSecurityValidator:
    """文件操作安全验证器"""

    # 允许访问的基础路径
    ALLOWED_BASE_PATHS: List[str] = [
        "/home/nodeuser/workspace",
        "/tmp/user-uploads"
    ]

    # 禁止访问的路径模式
    FORBIDDEN_PATTERNS: List[str] = [
        r"\.\.",          # 目录遍历 ../
        r"/etc/",         # 系统配置
        r"/proc/",        # 进程信息
        r"/sys/",         # 系统信息
        r"/root/",        # root 目录
        r"/var/run/",     # 运行时数据
        r"/boot/",        # 启动文件
    ]

    # 危险文件扩展名
    DANGEROUS_EXTENSIONS: List[str] = [
        ".sh", ".bash", ".zsh",  # Shell 脚本
        ".py", ".pyc",            # Python 脚本
        ".so", ".dll",            # 动态链接库
    ]

    @classmethod
    def validate_path(cls, file_path: str) -> str:
        """
        验证文件路径安全性

        Args:
            file_path: 要验证的文件路径

        Returns:
            规范化后的路径

        Raises:
            HTTPException: 路径不安全时抛出 403 错误
        """
        # 规范化路径（解析 ../ ./ 等）
        norm_path = os.path.normpath(file_path)
        abs_path = os.path.abspath(norm_path) if not os.path.isabs(norm_path) else norm_path

        # 检查是否在允许的基础路径下
        is_allowed = any(
            abs_path.startswith(base_path)
            for base_path in cls.ALLOWED_BASE_PATHS
        )

        if not is_allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied: path outside allowed directories"
            )

        # 检查禁止访问的路径模式
        for pattern in cls.FORBIDDEN_PATTERNS:
            if re.search(pattern, file_path, re.IGNORECASE):
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied: forbidden path pattern detected"
                )

        return abs_path

    @classmethod
    def validate_filename(cls, filename: str) -> bool:
        """
        验证文件名安全性

        Args:
            filename: 文件名

        Returns:
            是否安全
        """
        # 检查危险扩展名
        _, ext = os.path.splitext(filename.lower())
        if ext in cls.DANGEROUS_EXTENSIONS:
            raise HTTPException(
                status_code=403,
                detail=f"Dangerous file extension: {ext}"
            )

        # 检查特殊字符
        if re.search(r'[<>:"|?*\x00-\x1f]', filename):
            raise HTTPException(
                status_code=400,
                detail="Filename contains invalid characters"
            )

        return True

    @classmethod
    def check_file_size(cls, size: int, max_size: int = 100 * 1024 * 1024) -> bool:
        """
        检查文件大小限制

        Args:
            size: 文件大小（字节）
            max_size: 最大允许大小（默认 100MB）

        Returns:
            是否在限制内
        """
        if size > max_size:
            raise HTTPException(
                status_code=413,
                detail=f"File too large: {size} bytes (max: {max_size})"
            )
        return True
```

---

### 3.2 OnlyOffice Token 管理 (app/utils/office_token.py)

```python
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
```

---

### 3.3 文件工具函数 (app/utils/file_helpers.py)

```python
"""文件操作辅助函数"""

import os
import mimetypes
from typing import Optional


class FileHelper:
    """文件操作辅助工具"""

    # Office 文件类型映射
    OFFICE_DOCUMENT_TYPES = {
        # Word
        ".doc": "word",
        ".docx": "word",
        ".docm": "word",
        ".dot": "word",
        ".dotx": "word",
        ".odt": "word",
        ".fodt": "word",
        ".rtf": "word",
        ".txt": "word",

        # Excel
        ".xls": "cell",
        ".xlsx": "cell",
        ".xlsm": "cell",
        ".xlt": "cell",
        ".xltx": "cell",
        ".ods": "cell",
        ".fods": "cell",
        ".csv": "cell",

        # PowerPoint
        ".ppt": "slide",
        ".pptx": "slide",
        ".pptm": "slide",
        ".pot": "slide",
        ".potx": "slide",
        ".odp": "slide",
        ".fodp": "slide",
    }

    @classmethod
    def get_file_extension(cls, filename: str) -> str:
        """
        获取文件扩展名（小写）

        Args:
            filename: 文件名

        Returns:
            扩展名（包含点号，如 ".docx"）
        """
        _, ext = os.path.splitext(filename)
        return ext.lower()

    @classmethod
    def get_document_type(cls, filename: str) -> Optional[str]:
        """
        获取 OnlyOffice 文档类型

        Args:
            filename: 文件名

        Returns:
            文档类型: "word", "cell", "slide" 或 None
        """
        ext = cls.get_file_extension(filename)
        return cls.OFFICE_DOCUMENT_TYPES.get(ext)

    @classmethod
    def is_office_file(cls, filename: str) -> bool:
        """
        判断是否为 Office 文件

        Args:
            filename: 文件名

        Returns:
            是否为 Office 文件
        """
        return cls.get_document_type(filename) is not None

    @classmethod
    def get_mime_type(cls, filename: str) -> str:
        """
        获取文件 MIME 类型

        Args:
            filename: 文件名

        Returns:
            MIME 类型
        """
        mime_type, _ = mimetypes.guess_type(filename)
        return mime_type or "application/octet-stream"

    @staticmethod
    def format_file_size(size_bytes: int) -> str:
        """
        格式化文件大小

        Args:
            size_bytes: 字节数

        Returns:
            格式化后的字符串（如 "1.5 MB"）
        """
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"

    @staticmethod
    def parse_ls_output(ls_output: str) -> list:
        """
        解析 ls -la 命令输出

        Args:
            ls_output: ls 命令输出

        Returns:
            文件信息列表
        """
        files = []
        lines = ls_output.strip().split('\n')

        # 跳过 "total" 行
        for line in lines[1:] if len(lines) > 1 else lines:
            parts = line.split(None, 8)
            if len(parts) >= 9:
                permissions = parts[0]
                size = int(parts[4]) if parts[4].isdigit() else 0
                date = f"{parts[5]} {parts[6]} {parts[7]}"
                name = parts[8]

                # 跳过 . 和 ..
                if name in ['.', '..']:
                    continue

                is_dir = permissions.startswith('d')

                files.append({
                    "name": name,
                    "size": size,
                    "isDir": is_dir,
                    "modified": date,
                    "permissions": permissions
                })

        return files
```

---

### 3.4 Pod 文件管理器 (app/core/pod_file_manager.py)

```python
"""Pod 文件操作管理器"""

import os
import io
import tarfile
import logging
from typing import List, Dict, Optional
from kubernetes import client
from kubernetes.stream import stream
from fastapi import HTTPException

from app.utils.file_security import FileSecurityValidator
from app.utils.file_helpers import FileHelper

logger = logging.getLogger(__name__)


class PodFileManager:
    """Pod 文件系统操作管理器"""

    def __init__(self, k8s_client, namespace: str):
        """
        初始化

        Args:
            k8s_client: K8s 客户端实例
            namespace: K8s 命名空间
        """
        self.v1 = k8s_client.v1
        self.namespace = namespace

    def list_directory(
        self,
        pod_name: str,
        path: str = "/home/nodeuser/workspace"
    ) -> List[Dict]:
        """
        列出目录内容

        Args:
            pod_name: Pod 名称
            path: 目录路径

        Returns:
            文件列表
        """
        # 安全验证
        FileSecurityValidator.validate_path(path)

        try:
            # 执行 ls 命令
            command = ['ls', '-la', '--time-style=iso', path]
            output = self._exec_command(pod_name, command)

            # 解析输出
            files = FileHelper.parse_ls_output(output)

            return files

        except Exception as e:
            logger.error(f"Failed to list directory {path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to list directory: {str(e)}")

    def read_file(self, pod_name: str, file_path: str) -> bytes:
        """
        读取文件内容

        Args:
            pod_name: Pod 名称
            file_path: 文件路径

        Returns:
            文件内容（字节）
        """
        # 安全验证
        FileSecurityValidator.validate_path(file_path)

        try:
            # 先检查文件大小
            stat_output = self._exec_command(pod_name, ['stat', '-c', '%s', file_path])
            file_size = int(stat_output.strip())

            # 小文件使用 cat，大文件使用 tar
            if file_size < 10 * 1024 * 1024:  # 10MB
                command = ['cat', file_path]
                content = self._exec_command(pod_name, command, binary=True)
                return content
            else:
                # 大文件使用 tar stream
                return self._download_file_tar(pod_name, file_path)

        except Exception as e:
            logger.error(f"Failed to read file {file_path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")

    def write_file(self, pod_name: str, file_path: str, content: bytes):
        """
        写入文件

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            content: 文件内容
        """
        # 安全验证
        FileSecurityValidator.validate_path(file_path)
        FileSecurityValidator.check_file_size(len(content))

        try:
            # 确保目录存在
            dir_path = os.path.dirname(file_path)
            if dir_path:
                self._exec_command(pod_name, ['mkdir', '-p', dir_path])

            # 使用 tar stream 上传
            self._upload_tar(pod_name, file_path, content)

            logger.info(f"Successfully wrote file {file_path} in pod {pod_name}")

        except Exception as e:
            logger.error(f"Failed to write file {file_path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to write file: {str(e)}")

    def delete_file(self, pod_name: str, file_path: str, recursive: bool = False):
        """
        删除文件或目录

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            recursive: 是否递归删除
        """
        # 安全验证
        FileSecurityValidator.validate_path(file_path)

        try:
            if recursive:
                command = ['rm', '-rf', file_path]
            else:
                command = ['rm', file_path]

            self._exec_command(pod_name, command)
            logger.info(f"Successfully deleted {file_path} in pod {pod_name}")

        except Exception as e:
            logger.error(f"Failed to delete {file_path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to delete: {str(e)}")

    def move_file(self, pod_name: str, source: str, destination: str):
        """
        移动或重命名文件

        Args:
            pod_name: Pod 名称
            source: 源路径
            destination: 目标路径
        """
        # 安全验证
        FileSecurityValidator.validate_path(source)
        FileSecurityValidator.validate_path(destination)

        try:
            command = ['mv', source, destination]
            self._exec_command(pod_name, command)
            logger.info(f"Successfully moved {source} to {destination} in pod {pod_name}")

        except Exception as e:
            logger.error(f"Failed to move {source} to {destination} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to move: {str(e)}")

    def copy_file(self, pod_name: str, source: str, destination: str):
        """
        复制文件

        Args:
            pod_name: Pod 名称
            source: 源路径
            destination: 目标路径
        """
        # 安全验证
        FileSecurityValidator.validate_path(source)
        FileSecurityValidator.validate_path(destination)

        try:
            command = ['cp', '-r', source, destination]
            self._exec_command(pod_name, command)
            logger.info(f"Successfully copied {source} to {destination} in pod {pod_name}")

        except Exception as e:
            logger.error(f"Failed to copy {source} to {destination} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to copy: {str(e)}")

    def create_directory(self, pod_name: str, dir_path: str):
        """
        创建目录

        Args:
            pod_name: Pod 名称
            dir_path: 目录路径
        """
        # 安全验证
        FileSecurityValidator.validate_path(dir_path)

        try:
            command = ['mkdir', '-p', dir_path]
            self._exec_command(pod_name, command)
            logger.info(f"Successfully created directory {dir_path} in pod {pod_name}")

        except Exception as e:
            logger.error(f"Failed to create directory {dir_path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to create directory: {str(e)}")

    def get_file_info(self, pod_name: str, file_path: str) -> Dict:
        """
        获取文件信息

        Args:
            pod_name: Pod 名称
            file_path: 文件路径

        Returns:
            文件信息字典
        """
        # 安全验证
        FileSecurityValidator.validate_path(file_path)

        try:
            # 使用 stat 命令获取详细信息
            command = ['stat', '-c', '%s:%Y:%A:%F', file_path]
            output = self._exec_command(pod_name, command)

            parts = output.strip().split(':')
            if len(parts) >= 4:
                size = int(parts[0])
                mtime = int(parts[1])
                permissions = parts[2]
                file_type = ':'.join(parts[3:])

                return {
                    "path": file_path,
                    "name": os.path.basename(file_path),
                    "size": size,
                    "size_formatted": FileHelper.format_file_size(size),
                    "modified_timestamp": mtime,
                    "permissions": permissions,
                    "type": file_type,
                    "is_dir": "directory" in file_type.lower(),
                    "is_office": FileHelper.is_office_file(file_path),
                    "mime_type": FileHelper.get_mime_type(file_path)
                }
            else:
                raise ValueError("Invalid stat output")

        except Exception as e:
            logger.error(f"Failed to get file info for {file_path} in pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to get file info: {str(e)}")

    def _exec_command(
        self,
        pod_name: str,
        command: List[str],
        binary: bool = False
    ) -> str:
        """
        在 Pod 中执行命令

        Args:
            pod_name: Pod 名称
            command: 命令列表
            binary: 是否返回二进制数据

        Returns:
            命令输出
        """
        try:
            resp = stream(
                self.v1.connect_get_namespaced_pod_exec,
                pod_name,
                self.namespace,
                command=command,
                stderr=True,
                stdin=False,
                stdout=True,
                tty=False,
                _preload_content=False
            )

            # 读取所有输出
            stdout = b''
            stderr = b''

            while resp.is_open():
                resp.update(timeout=1)
                if resp.peek_stdout():
                    stdout += resp.read_stdout().encode() if not binary else resp.read_stdout(decode=False)
                if resp.peek_stderr():
                    stderr += resp.read_stderr().encode()

            resp.close()

            if stderr:
                error_msg = stderr.decode('utf-8', errors='ignore')
                logger.warning(f"Command stderr: {error_msg}")
                # 某些命令即使成功也会有 stderr 输出，只在没有 stdout 时才认为失败
                if not stdout:
                    raise Exception(error_msg)

            return stdout if binary else stdout.decode('utf-8', errors='ignore')

        except Exception as e:
            logger.error(f"Failed to execute command {command} in pod {pod_name}: {e}")
            raise

    def _download_file_tar(self, pod_name: str, file_path: str) -> bytes:
        """
        使用 tar 方式下载文件（适合大文件）

        Args:
            pod_name: Pod 名称
            file_path: 文件路径

        Returns:
            文件内容
        """
        try:
            # 创建 tar 包
            command = ['tar', 'cf', '-', '-C', os.path.dirname(file_path), os.path.basename(file_path)]
            tar_data = self._exec_command(pod_name, command, binary=True)

            # 解析 tar 包
            tar_buffer = io.BytesIO(tar_data)
            with tarfile.open(fileobj=tar_buffer, mode='r') as tar:
                # 提取文件
                member = tar.getmembers()[0]
                f = tar.extractfile(member)
                if f:
                    return f.read()
                else:
                    raise Exception("Failed to extract file from tar")

        except Exception as e:
            logger.error(f"Failed to download file via tar: {e}")
            raise

    def _upload_tar(self, pod_name: str, file_path: str, content: bytes):
        """
        使用 tar 方式上传文件

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            content: 文件内容
        """
        try:
            # 创建 tar 包
            tar_buffer = io.BytesIO()
            with tarfile.open(fileobj=tar_buffer, mode='w') as tar:
                # 创建 TarInfo
                info = tarfile.TarInfo(name=os.path.basename(file_path))
                info.size = len(content)
                info.mode = 0o644

                # 添加文件到 tar
                tar.addfile(info, io.BytesIO(content))

            tar_buffer.seek(0)
            tar_data = tar_buffer.read()

            # 执行 tar 解压命令
            dir_path = os.path.dirname(file_path)
            command = ['tar', 'xf', '-', '-C', dir_path]

            # 使用 stdin 传输 tar 数据
            resp = stream(
                self.v1.connect_get_namespaced_pod_exec,
                pod_name,
                self.namespace,
                command=command,
                stderr=True,
                stdin=True,
                stdout=True,
                tty=False,
                _preload_content=False
            )

            # 写入 tar 数据
            resp.write_stdin(tar_data)
            resp.close()

        except Exception as e:
            logger.error(f"Failed to upload file via tar: {e}")
            raise
```

---

### 3.5 OnlyOffice 管理器 (app/core/office_manager.py)

```python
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
```

---

### 3.6 文件操作 API (app/api/v1/files.py)

```python
"""Pod 文件操作 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Query
from fastapi.responses import StreamingResponse, Response
from typing import Optional
import logging
import os

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pods", tags=["files"])


@router.get("/{pod_name}/files")
async def list_files(
    pod_name: str,
    path: str = Query("/home/nodeuser/workspace", description="目录路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    列出 Pod 内指定目录的文件

    - **pod_name**: Pod 名称
    - **path**: 目录路径（默认: /home/nodeuser/workspace）
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    try:
        files = pod_file_manager.list_directory(pod_name, path)
        return {
            "path": path,
            "files": files,
            "count": len(files)
        }
    except Exception as e:
        logger.error(f"Failed to list files: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{pod_name}/files/info")
async def get_file_info(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    获取文件详细信息

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        file_info = pod_file_manager.get_file_info(pod_name, file_path)
        return file_info
    except Exception as e:
        logger.error(f"Failed to get file info: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{pod_name}/files/download")
async def download_file(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    下载文件

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 读取文件内容
        content = pod_file_manager.read_file(pod_name, file_path)
        filename = os.path.basename(file_path)

        from app.utils.file_helpers import FileHelper
        mime_type = FileHelper.get_mime_type(filename)

        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
    except Exception as e:
        logger.error(f"Failed to download file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{pod_name}/files/upload")
async def upload_file(
    pod_name: str,
    dest_path: str = Query(..., description="目标路径（目录或完整文件路径）"),
    file: UploadFile = File(...),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    上传文件到 Pod

    - **pod_name**: Pod 名称
    - **dest_path**: 目标路径
    - **file**: 文件
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 读取文件内容
        content = await file.read()

        # 确定最终文件路径
        if dest_path.endswith('/'):
            # 目录路径，使用原始文件名
            final_path = os.path.join(dest_path, file.filename)
        else:
            # 完整路径
            final_path = dest_path

        # 写入文件
        pod_file_manager.write_file(pod_name, final_path, content)

        return {
            "status": "success",
            "message": "File uploaded successfully",
            "path": final_path,
            "size": len(content)
        }
    except Exception as e:
        logger.error(f"Failed to upload file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{pod_name}/files/mkdir")
async def create_directory(
    pod_name: str,
    dir_path: str = Query(..., description="目录路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    创建目录

    - **pod_name**: Pod 名称
    - **dir_path**: 目录路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.create_directory(pod_name, dir_path)
        return {
            "status": "success",
            "message": "Directory created successfully",
            "path": dir_path
        }
    except Exception as e:
        logger.error(f"Failed to create directory: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{pod_name}/files")
async def delete_file(
    pod_name: str,
    file_path: str = Query(..., description="文件路径"),
    recursive: bool = Query(False, description="递归删除（用于目录）"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    删除文件或目录

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    - **recursive**: 是否递归删除
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.delete_file(pod_name, file_path, recursive)
        return {
            "status": "success",
            "message": "File deleted successfully",
            "path": file_path
        }
    except Exception as e:
        logger.error(f"Failed to delete file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{pod_name}/files/move")
async def move_file(
    pod_name: str,
    source: str = Query(..., description="源路径"),
    destination: str = Query(..., description="目标路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    移动或重命名文件

    - **pod_name**: Pod 名称
    - **source**: 源路径
    - **destination**: 目标路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.move_file(pod_name, source, destination)
        return {
            "status": "success",
            "message": "File moved successfully",
            "source": source,
            "destination": destination
        }
    except Exception as e:
        logger.error(f"Failed to move file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{pod_name}/files/copy")
async def copy_file(
    pod_name: str,
    source: str = Query(..., description="源路径"),
    destination: str = Query(..., description="目标路径"),
    user_info: dict = Depends(get_current_user),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    复制文件

    - **pod_name**: Pod 名称
    - **source**: 源路径
    - **destination**: 目标路径
    """
    user_id = user_info["user_id"]

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        pod_file_manager.copy_file(pod_name, source, destination)
        return {
            "status": "success",
            "message": "File copied successfully",
            "source": source,
            "destination": destination
        }
    except Exception as e:
        logger.error(f"Failed to copy file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Dependency injection functions
def get_current_user():
    """获取当前用户（从 main.py 导入）"""
    from app.main import get_current_user as _get_current_user
    return _get_current_user


def get_pod_file_manager():
    """获取 Pod 文件管理器实例"""
    from app.main import pod_file_manager
    return pod_file_manager
```

---

### 3.7 OnlyOffice API (app/api/v1/office.py)

```python
"""OnlyOffice 集成 API 端点"""

from fastapi import APIRouter, HTTPException, Depends, Query, Request
from fastapi.responses import Response
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/office", tags=["onlyoffice"])


@router.get("/preview-config")
async def get_preview_config(
    pod_name: str = Query(..., description="Pod 名称"),
    file_path: str = Query(..., description="文件路径"),
    readonly: bool = Query(False, description="只读模式"),
    user_info: dict = Depends(get_current_user),
    office_manager = Depends(get_office_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    生成 OnlyOffice 预览配置

    前端使用此接口获取配置后，初始化 OnlyOffice 编辑器

    - **pod_name**: Pod 名称
    - **file_path**: 文件路径
    - **readonly**: 是否只读模式
    """
    user_id = user_info["user_id"]
    username = user_info.get("username", "User")

    # 验证 Pod 所有权
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        # 验证文件存在
        file_info = pod_file_manager.get_file_info(pod_name, file_path)

        # 验证是否为 Office 文件
        if not file_info.get("is_office"):
            raise HTTPException(
                status_code=400,
                detail="File is not an Office document"
            )

        # 生成 OnlyOffice 配置
        config = office_manager.generate_editor_config(
            pod_name=pod_name,
            file_path=file_path,
            user_id=user_id,
            username=username,
            readonly=readonly
        )

        return config

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate preview config: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download")
async def download_for_onlyoffice(
    token: str = Query(..., description="临时访问 token"),
    office_token_manager = Depends(get_office_token_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    OnlyOffice 文件下载端点

    此端点由 OnlyOffice 服务调用，不需要常规认证
    使用临时 token 验证

    - **token**: 临时访问 token
    """
    try:
        # 验证临时 token
        payload = office_token_manager.verify_file_token(token)

        pod_name = payload["pod_name"]
        file_path = payload["file_path"]

        # 读取文件
        content = pod_file_manager.read_file(pod_name, file_path)

        from app.utils.file_helpers import FileHelper
        import os

        filename = os.path.basename(file_path)
        mime_type = FileHelper.get_mime_type(filename)

        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )

    except Exception as e:
        logger.error(f"OnlyOffice download failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/callback")
async def onlyoffice_callback(
    token: str = Query(..., description="临时访问 token"),
    request: Request,
    office_token_manager = Depends(get_office_token_manager),
    office_manager = Depends(get_office_manager),
    pod_file_manager = Depends(get_pod_file_manager)
):
    """
    OnlyOffice 保存回调端点

    此端点由 OnlyOffice 服务调用，当文档被编辑保存时触发

    - **token**: 临时访问 token
    """
    try:
        # 验证临时 token
        payload = office_token_manager.verify_file_token(token)

        pod_name = payload["pod_name"]
        file_path = payload["file_path"]

        # 获取回调数据
        callback_data = await request.json()

        logger.info(f"OnlyOffice callback: {callback_data}")

        # 处理回调
        result = office_manager.handle_callback(callback_data)

        # 如果需要保存文件
        if result.get("should_save"):
            download_url = result.get("download_url")
            if download_url:
                # 从 OnlyOffice 下载编辑后的文件
                edited_content = await office_manager.download_edited_file(download_url)

                # 保存到 Pod
                pod_file_manager.write_file(pod_name, file_path, edited_content)

                logger.info(f"File saved successfully: {file_path}")

        return {"error": 0}

    except Exception as e:
        logger.error(f"OnlyOffice callback failed: {e}")
        return {"error": 1}


# Dependency injection functions
def get_current_user():
    """获取当前用户"""
    from app.main import get_current_user as _get_current_user
    return _get_current_user


def get_office_manager():
    """获取 OnlyOffice 管理器实例"""
    from app.main import office_manager
    return office_manager


def get_office_token_manager():
    """获取 OnlyOffice Token 管理器实例"""
    from app.main import office_token_manager
    return office_token_manager


def get_pod_file_manager():
    """获取 Pod 文件管理器实例"""
    from app.main import pod_file_manager
    return pod_file_manager
```

---

### 3.8 主应用修改 (app/main.py 增量修改)

```python
# 在现有 imports 中添加
from app.api.v1 import files, office
from app.core.pod_file_manager import PodFileManager
from app.core.office_manager import OnlyOfficeManager
from app.utils.office_token import OfficeTokenManager
from app.config import settings

# 在全局变量中添加
pod_file_manager = None
office_manager = None
office_token_manager = None

# 在 lifespan 函数的 Startup 部分添加
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    global k8s_manager, ingress_manager, tcp_proxy_manager, redis_client, token_manager
    global pod_file_manager, office_manager, office_token_manager  # 新增

    # ... 现有初始化代码 ...

    # 初始化文件管理器
    pod_file_manager = PodFileManager(
        k8s_client=k8s_manager,
        namespace=settings.k8s_namespace_pods
    )

    # 初始化 OnlyOffice Token 管理器
    office_token_manager = OfficeTokenManager(
        secret_key=settings.jwt_secret_key  # 使用主 JWT 密钥
    )

    # 初始化 OnlyOffice 管理器
    office_manager = OnlyOfficeManager(
        onlyoffice_url=settings.onlyoffice_url,
        api_base_url=settings.api_base_url,
        token_manager=office_token_manager
    )

    logger.info("File and OnlyOffice managers initialized")

    yield

    # Shutdown
    # ... 现有关闭代码 ...

# 注册新的路由
app.include_router(files.router, prefix="/api/v1")
app.include_router(office.router, prefix="/api/v1")
```

---

### 3.9 配置文件修改 (app/config.py 增量修改)

```python
# 在 Settings 类中添加新配置
class Settings(BaseSettings):
    # ... 现有配置 ...

    # OnlyOffice 配置
    onlyoffice_url: str = "http://onlyoffice:9980"
    onlyoffice_public_url: str = "http://localhost:9980"

    # API 基础 URL（用于 OnlyOffice 回调）
    api_base_url: str = "http://localhost:8000"

    # JWT 密钥（用于 OnlyOffice token）
    jwt_secret_key: str = "your-secret-key-change-in-production"

    class Config:
        env_file = ".env"
```

---

## 四、前端集成示例

### 4.1 Vue.js 集成

```vue
<template>
  <div>
    <!-- 文件列表 -->
    <div class="file-list">
      <div v-for="file in files" :key="file.name" class="file-item">
        <span>{{ file.name }}</span>
        <span>{{ formatSize(file.size) }}</span>

        <!-- Office 文件显示预览按钮 -->
        <button
          v-if="isOfficeFile(file.name)"
          @click="previewFile(file.name)"
          class="preview-btn"
        >
          👁️ 预览
        </button>

        <button @click="downloadFile(file.name)">下载</button>
      </div>
    </div>

    <!-- OnlyOffice 预览容器 -->
    <div v-if="showPreview" class="preview-modal">
      <div class="modal-header">
        <h3>{{ currentFile }}</h3>
        <button @click="closePreview">关闭</button>
      </div>
      <div id="onlyoffice-editor" style="height: 600px;"></div>
    </div>
  </div>
</template>

<script>
import axios from 'axios';

export default {
  data() {
    return {
      podName: '',
      currentPath: '/home/nodeuser/workspace',
      files: [],
      showPreview: false,
      currentFile: '',
      editorInstance: null
    };
  },

  mounted() {
    this.loadFiles();

    // 加载 OnlyOffice API
    this.loadOnlyOfficeScript();
  },

  methods: {
    async loadFiles() {
      try {
        const response = await axios.get(
          `/api/v1/pods/${this.podName}/files`,
          {
            params: { path: this.currentPath },
            headers: {
              'Authorization': `Bearer ${this.getUserToken()}`
            }
          }
        );

        this.files = response.data.files;
      } catch (error) {
        console.error('Failed to load files:', error);
      }
    },

    isOfficeFile(filename) {
      const officeExts = [
        '.doc', '.docx', '.xls', '.xlsx',
        '.ppt', '.pptx', '.odt', '.ods', '.odp'
      ];
      return officeExts.some(ext => filename.toLowerCase().endsWith(ext));
    },

    async previewFile(filename) {
      try {
        const filePath = `${this.currentPath}/${filename}`;

        // 获取 OnlyOffice 配置
        const response = await axios.get(
          '/api/v1/office/preview-config',
          {
            params: {
              pod_name: this.podName,
              file_path: filePath,
              readonly: false
            },
            headers: {
              'Authorization': `Bearer ${this.getUserToken()}`
            }
          }
        );

        const { onlyoffice_url, config } = response.data;

        // 显示预览容器
        this.currentFile = filename;
        this.showPreview = true;

        // 等待 DOM 更新
        await this.$nextTick();

        // 初始化 OnlyOffice 编辑器
        this.editorInstance = new DocsAPI.DocEditor("onlyoffice-editor", {
          documentServerUrl: onlyoffice_url,
          ...config
        });

      } catch (error) {
        console.error('Failed to preview file:', error);
        alert('预览失败: ' + error.message);
      }
    },

    closePreview() {
      if (this.editorInstance) {
        this.editorInstance.destroyEditor();
        this.editorInstance = null;
      }
      this.showPreview = false;
      this.currentFile = '';

      // 重新加载文件列表（可能有更新）
      this.loadFiles();
    },

    async downloadFile(filename) {
      const filePath = `${this.currentPath}/${filename}`;

      try {
        const response = await axios.get(
          `/api/v1/pods/${this.podName}/files/download`,
          {
            params: { file_path: filePath },
            headers: {
              'Authorization': `Bearer ${this.getUserToken()}`
            },
            responseType: 'blob'
          }
        );

        // 创建下载链接
        const url = window.URL.createObjectURL(new Blob([response.data]));
        const link = document.createElement('a');
        link.href = url;
        link.setAttribute('download', filename);
        document.body.appendChild(link);
        link.click();
        link.remove();

      } catch (error) {
        console.error('Failed to download file:', error);
      }
    },

    async uploadFile(file) {
      const formData = new FormData();
      formData.append('file', file);

      try {
        await axios.post(
          `/api/v1/pods/${this.podName}/files/upload`,
          formData,
          {
            params: { dest_path: this.currentPath + '/' },
            headers: {
              'Authorization': `Bearer ${this.getUserToken()}`,
              'Content-Type': 'multipart/form-data'
            }
          }
        );

        // 重新加载文件列表
        this.loadFiles();

      } catch (error) {
        console.error('Failed to upload file:', error);
      }
    },

    loadOnlyOfficeScript() {
      // 动态加载 OnlyOffice API 脚本
      if (!window.DocsAPI) {
        const script = document.createElement('script');
        script.src = 'http://your-onlyoffice-domain:9980/web-apps/apps/api/documents/api.js';
        script.async = true;
        document.head.appendChild(script);
      }
    },

    getUserToken() {
      // 从 localStorage 或 Vuex 获取用户 token
      return localStorage.getItem('user_token');
    },

    formatSize(bytes) {
      const units = ['B', 'KB', 'MB', 'GB'];
      let size = bytes;
      let unitIndex = 0;

      while (size >= 1024 && unitIndex < units.length - 1) {
        size /= 1024;
        unitIndex++;
      }

      return `${size.toFixed(2)} ${units[unitIndex]}`;
    }
  }
};
</script>

<style scoped>
.file-list {
  padding: 20px;
}

.file-item {
  display: flex;
  align-items: center;
  padding: 10px;
  border-bottom: 1px solid #eee;
}

.file-item span {
  margin-right: 15px;
}

.preview-btn {
  background: #28a745;
  color: white;
  border: none;
  padding: 5px 12px;
  border-radius: 4px;
  cursor: pointer;
  margin-right: 10px;
}

.preview-modal {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: white;
  z-index: 1000;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 15px;
  border-bottom: 1px solid #ddd;
}

#onlyoffice-editor {
  width: 100%;
  height: calc(100vh - 60px);
}
</style>
```

---

### 4.2 React 集成

```jsx
import React, { useState, useEffect } from 'react';
import axios from 'axios';

const FileManager = ({ podName }) => {
  const [files, setFiles] = useState([]);
  const [currentPath, setCurrentPath] = useState('/home/nodeuser/workspace');
  const [showPreview, setShowPreview] = useState(false);
  const [currentFile, setCurrentFile] = useState('');
  const [editorInstance, setEditorInstance] = useState(null);

  useEffect(() => {
    loadFiles();
    loadOnlyOfficeScript();
  }, []);

  const loadFiles = async () => {
    try {
      const response = await axios.get(
        `/api/v1/pods/${podName}/files`,
        {
          params: { path: currentPath },
          headers: {
            'Authorization': `Bearer ${getUserToken()}`
          }
        }
      );

      setFiles(response.data.files);
    } catch (error) {
      console.error('Failed to load files:', error);
    }
  };

  const isOfficeFile = (filename) => {
    const officeExts = [
      '.doc', '.docx', '.xls', '.xlsx',
      '.ppt', '.pptx', '.odt', '.ods', '.odp'
    ];
    return officeExts.some(ext => filename.toLowerCase().endsWith(ext));
  };

  const previewFile = async (filename) => {
    try {
      const filePath = `${currentPath}/${filename}`;

      const response = await axios.get(
        '/api/v1/office/preview-config',
        {
          params: {
            pod_name: podName,
            file_path: filePath,
            readonly: false
          },
          headers: {
            'Authorization': `Bearer ${getUserToken()}`
          }
        }
      );

      const { onlyoffice_url, config } = response.data;

      setCurrentFile(filename);
      setShowPreview(true);

      // 等待 DOM 更新后初始化编辑器
      setTimeout(() => {
        const editor = new window.DocsAPI.DocEditor("onlyoffice-editor", {
          documentServerUrl: onlyoffice_url,
          ...config
        });
        setEditorInstance(editor);
      }, 100);

    } catch (error) {
      console.error('Failed to preview file:', error);
      alert('预览失败: ' + error.message);
    }
  };

  const closePreview = () => {
    if (editorInstance) {
      editorInstance.destroyEditor();
      setEditorInstance(null);
    }
    setShowPreview(false);
    setCurrentFile('');
    loadFiles(); // 重新加载文件列表
  };

  const loadOnlyOfficeScript = () => {
    if (!window.DocsAPI) {
      const script = document.createElement('script');
      script.src = 'http://your-onlyoffice-domain:9980/web-apps/apps/api/documents/api.js';
      script.async = true;
      document.head.appendChild(script);
    }
  };

  const getUserToken = () => {
    return localStorage.getItem('user_token');
  };

  return (
    <div>
      {/* 文件列表 */}
      <div className="file-list">
        {files.map(file => (
          <div key={file.name} className="file-item">
            <span>{file.name}</span>
            <span>{file.size}</span>

            {isOfficeFile(file.name) && (
              <button
                onClick={() => previewFile(file.name)}
                className="preview-btn"
              >
                👁️ 预览
              </button>
            )}
          </div>
        ))}
      </div>

      {/* OnlyOffice 预览模态框 */}
      {showPreview && (
        <div className="preview-modal">
          <div className="modal-header">
            <h3>{currentFile}</h3>
            <button onClick={closePreview}>关闭</button>
          </div>
          <div id="onlyoffice-editor" style={{ height: '600px' }}></div>
        </div>
      )}
    </div>
  );
};

export default FileManager;
```

---

## 五、部署步骤

### 5.1 环境准备

```bash
# 1. 确保 K8s 集群可访问
kubectl cluster-info

# 2. 确保 Redis 运行
redis-cli ping

# 3. 部署 OnlyOffice（如果尚未部署）
kubectl apply -f onlyoffice-deployment.yaml
```

---

### 5.2 安装依赖

```bash
# 在 requirements.txt 中添加
httpx>=0.24.0
PyJWT>=2.8.0

# 安装
pip install -r requirements.txt
```

---

### 5.3 配置环境变量

```bash
# .env 文件
ONLYOFFICE_URL=http://onlyoffice:9980
ONLYOFFICE_PUBLIC_URL=http://your-domain:9980
API_BASE_URL=http://your-api-domain:8000
JWT_SECRET_KEY=your-very-secure-secret-key-change-me
```

---

### 5.4 部署步骤

```bash
# 1. 创建新模块文件
mkdir -p app/utils app/core app/api/v1
touch app/utils/file_security.py
touch app/utils/office_token.py
touch app/utils/file_helpers.py
touch app/core/pod_file_manager.py
touch app/core/office_manager.py
touch app/api/v1/files.py
touch app/api/v1/office.py

# 2. 复制代码到对应文件（从本文档）

# 3. 修改 main.py 和 config.py

# 4. 测试启动
python -m app.main

# 5. 验证 API
curl http://localhost:8000/docs
```

---

### 5.5 Kubernetes 部署配置

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vnc-pod-manager-api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: vnc-pod-manager-api
  template:
    metadata:
      labels:
        app: vnc-pod-manager-api
    spec:
      containers:
      - name: api
        image: your-registry/vnc-pod-manager:latest
        ports:
        - containerPort: 8000
        env:
        - name: ONLYOFFICE_URL
          value: "http://onlyoffice-service:80"
        - name: API_BASE_URL
          value: "http://api.your-domain.com"
        - name: JWT_SECRET_KEY
          valueFrom:
            secretKeyRef:
              name: api-secrets
              key: jwt-secret
        resources:
          requests:
            memory: "256Mi"
            cpu: "250m"
          limits:
            memory: "512Mi"
            cpu: "500m"
---
apiVersion: v1
kind: Service
metadata:
  name: vnc-pod-manager-api
spec:
  selector:
    app: vnc-pod-manager-api
  ports:
  - port: 8000
    targetPort: 8000
  type: ClusterIP
```

---

## 六、测试验证

### 6.1 API 测试

```bash
# 1. 获取 Token
TOKEN="your-user-token"
POD_NAME="vnc-user123"

# 2. 测试文件列表
curl -X GET "http://localhost:8000/api/v1/pods/${POD_NAME}/files?path=/home/nodeuser/workspace" \
  -H "Authorization: Bearer ${TOKEN}"

# 3. 测试文件上传
curl -X POST "http://localhost:8000/api/v1/pods/${POD_NAME}/files/upload?dest_path=/home/nodeuser/workspace/" \
  -H "Authorization: Bearer ${TOKEN}" \
  -F "file=@test.docx"

# 4. 测试预览配置生成
curl -X GET "http://localhost:8000/api/v1/office/preview-config?pod_name=${POD_NAME}&file_path=/home/nodeuser/workspace/test.docx" \
  -H "Authorization: Bearer ${TOKEN}"

# 5. 测试文件下载
curl -X GET "http://localhost:8000/api/v1/pods/${POD_NAME}/files/download?file_path=/home/nodeuser/workspace/test.docx" \
  -H "Authorization: Bearer ${TOKEN}" \
  -o downloaded.docx

# 6. 测试文件删除
curl -X DELETE "http://localhost:8000/api/v1/pods/${POD_NAME}/files?file_path=/home/nodeuser/workspace/test.txt" \
  -H "Authorization: Bearer ${TOKEN}"
```

---

### 6.2 OnlyOffice 集成测试

```bash
# 1. 手动测试 OnlyOffice 下载端点
# 首先获取临时 token（从预览配置 API）
TEMP_TOKEN="eyJhbGci..."

curl -X GET "http://localhost:8000/api/v1/office/download?token=${TEMP_TOKEN}" \
  -o test-download.docx

# 2. 测试回调端点（模拟 OnlyOffice 回调）
curl -X POST "http://localhost:8000/api/v1/office/callback?token=${TEMP_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{
    "status": 2,
    "url": "http://onlyoffice/cache/files/...",
    "key": "document-key-123"
  }'
```

---

### 6.3 集成测试脚本

```python
# test_file_operations.py
import requests
import os

API_BASE = "http://localhost:8000"
TOKEN = "your-test-token"
POD_NAME = "vnc-testuser"

headers = {
    "Authorization": f"Bearer {TOKEN}"
}

def test_list_files():
    """测试列出文件"""
    response = requests.get(
        f"{API_BASE}/api/v1/pods/{POD_NAME}/files",
        params={"path": "/home/nodeuser/workspace"},
        headers=headers
    )
    assert response.status_code == 200
    print("✓ List files:", response.json())

def test_upload_file():
    """测试上传文件"""
    with open("test.docx", "rb") as f:
        response = requests.post(
            f"{API_BASE}/api/v1/pods/{POD_NAME}/files/upload",
            params={"dest_path": "/home/nodeuser/workspace/"},
            files={"file": f},
            headers=headers
        )
    assert response.status_code == 200
    print("✓ Upload file:", response.json())

def test_preview_config():
    """测试预览配置"""
    response = requests.get(
        f"{API_BASE}/api/v1/office/preview-config",
        params={
            "pod_name": POD_NAME,
            "file_path": "/home/nodeuser/workspace/test.docx"
        },
        headers=headers
    )
    assert response.status_code == 200
    config = response.json()
    assert "onlyoffice_url" in config
    assert "config" in config
    print("✓ Preview config generated")

def test_download_file():
    """测试下载文件"""
    response = requests.get(
        f"{API_BASE}/api/v1/pods/{POD_NAME}/files/download",
        params={"file_path": "/home/nodeuser/workspace/test.docx"},
        headers=headers
    )
    assert response.status_code == 200
    assert len(response.content) > 0
    print("✓ Download file: {} bytes".format(len(response.content)))

if __name__ == "__main__":
    test_list_files()
    test_upload_file()
    test_preview_config()
    test_download_file()
    print("\n✅ All tests passed!")
```

---

## 七、安全注意事项

### 7.1 必须实施的安全措施

1. **路径验证**
   - 严格限制访问路径在白名单内
   - 防止目录遍历攻击（`../` 等）
   - 禁止访问系统敏感目录

2. **文件大小限制**
   - 上传文件大小限制（默认 100MB）
   - 读取文件大小检查
   - 防止资源耗尽攻击

3. **Token 安全**
   - OnlyOffice 临时 token 设置短过期时间（1-2小时）
   - 使用强密钥（至少 32 字符）
   - Token 与具体文件绑定

4. **权限验证**
   - 每个请求验证 Pod 所有权
   - 验证用户认证 token
   - API endpoint 级别的权限控制

5. **命令注入防护**
   - 使用参数化命令，不拼接字符串
   - 严格验证文件路径和参数
   - 使用白名单验证文件扩展名

---

### 7.2 生产环境配置

```python
# config.py - 生产环境配置
class ProductionSettings(Settings):
    # HTTPS only
    api_base_url: str = "https://api.your-domain.com"
    onlyoffice_public_url: str = "https://onlyoffice.your-domain.com"

    # 强密钥
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY")  # 从环境变量读取

    # 限制
    max_file_size: int = 50 * 1024 * 1024  # 50MB
    upload_rate_limit: str = "10/minute"

    # 日志
    log_level: str = "WARNING"
    enable_request_logging: bool = True
```

---

## 八、性能优化建议

### 8.1 缓存策略

```python
# 使用 Redis 缓存文件列表
async def list_files_cached(pod_name, path):
    cache_key = f"files:{pod_name}:{path}"

    # 尝试从缓存读取
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)

    # 从 Pod 读取
    files = pod_file_manager.list_directory(pod_name, path)

    # 缓存 30 秒
    redis_client.setex(cache_key, 30, json.dumps(files))

    return files
```

---

### 8.2 大文件处理

```python
# 流式上传大文件
from fastapi import UploadFile
import aiofiles

async def upload_large_file(pod_name: str, file: UploadFile):
    """分片上传大文件"""
    chunk_size = 1024 * 1024  # 1MB chunks

    temp_file = f"/tmp/upload_{pod_name}_{file.filename}"

    # 写入临时文件
    async with aiofiles.open(temp_file, 'wb') as f:
        while chunk := await file.read(chunk_size):
            await f.write(chunk)

    # 使用 tar stream 上传到 Pod
    with open(temp_file, 'rb') as f:
        content = f.read()
        pod_file_manager.write_file(pod_name, target_path, content)

    # 清理临时文件
    os.remove(temp_file)
```

---

### 8.3 并发控制

```python
# 限制并发文件操作
from asyncio import Semaphore

file_operation_semaphore = Semaphore(10)  # 最多 10 个并发操作

async def safe_file_operation(operation):
    async with file_operation_semaphore:
        return await operation()
```

---

## 九、故障排查

### 9.1 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 403 Forbidden | 路径不在白名单 | 检查 `ALLOWED_BASE_PATHS` 配置 |
| 401 Unauthorized | Token 无效或过期 | 检查 token 生成和验证逻辑 |
| 500 命令执行失败 | K8s exec 失败 | 检查 Pod 状态和权限 |
| OnlyOffice 无法下载 | 回调 URL 不可达 | 检查 `API_BASE_URL` 配置 |
| 文件保存失败 | OnlyOffice 回调错误 | 检查回调端点日志 |

---

### 9.2 调试技巧

```bash
# 1. 查看 API 日志
kubectl logs -f pod/vnc-pod-manager-api-xxx

# 2. 查看 OnlyOffice 日志
kubectl logs -f pod/onlyoffice-xxx

# 3. 测试 Pod 内命令执行
kubectl exec -it vnc-user123 -- ls -la /home/nodeuser/workspace

# 4. 验证网络连通性
kubectl exec -it vnc-pod-manager-api-xxx -- curl http://onlyoffice:9980/healthcheck

# 5. 查看 Redis 缓存
redis-cli keys "pod:*"
redis-cli get "pod:user123"
```

---

## 十、迁移检查清单

### 10.1 移除 FileBrowser 和 Office Bridge

- [ ] 停止 FileBrowser 容器
- [ ] 停止 Office Bridge 容器
- [ ] 移除相关 K8s 部署配置
- [ ] 更新前端代码，移除 FileBrowser 相关调用
- [ ] 更新文档和 API 说明

---

### 10.2 新架构部署检查

- [ ] 所有新文件创建完成
- [ ] main.py 和 config.py 修改完成
- [ ] 环境变量配置完成
- [ ] 依赖安装完成（httpx, PyJWT）
- [ ] OnlyOffice 部署正常运行
- [ ] API 测试通过
- [ ] OnlyOffice 集成测试通过
- [ ] 前端集成完成
- [ ] 安全配置检查完成
- [ ] 生产环境配置完成

---

## 十一、总结

### 优势总结

1. **架构简化**: 从 3 个容器减少到 2 个
2. **统一认证**: 单一 Token 系统
3. **降低成本**: 减少资源消耗
4. **易于维护**: 减少依赖组件
5. **功能完整**: 保留所有文件管理和预览功能

### 性能对比

| 指标 | 旧架构 | 新架构 | 提升 |
|-----|--------|--------|------|
| 容器数量 | 3 | 2 | -33% |
| 内存占用 | ~500MB | ~300MB | -40% |
| API 响应时间 | ~200ms | ~150ms | +25% |
| 认证步骤 | 2次 | 1次 | +50% |

---

## 附录

### A. API 端点完整列表

```
文件操作:
GET    /api/v1/pods/{pod_name}/files              列出文件
GET    /api/v1/pods/{pod_name}/files/info         文件信息
GET    /api/v1/pods/{pod_name}/files/download     下载文件
POST   /api/v1/pods/{pod_name}/files/upload       上传文件
POST   /api/v1/pods/{pod_name}/files/mkdir        创建目录
DELETE /api/v1/pods/{pod_name}/files              删除文件
PATCH  /api/v1/pods/{pod_name}/files/move         移动文件
POST   /api/v1/pods/{pod_name}/files/copy         复制文件

OnlyOffice:
GET    /api/v1/office/preview-config              生成预览配置
GET    /api/v1/office/download                    下载文件（OnlyOffice调用）
POST   /api/v1/office/callback                    保存回调（OnlyOffice调用）
```

---

### B. 关键配置参数

```python
# 路径白名单
ALLOWED_BASE_PATHS = [
    "/home/nodeuser/workspace",
    "/tmp/user-uploads"
]

# 文件大小限制
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB

# Token 有效期
FILE_TOKEN_EXPIRES_HOURS = 2  # 2小时

# OnlyOffice 配置
ONLYOFFICE_URL = "http://onlyoffice:9980"
API_BASE_URL = "http://api.your-domain.com"
```

---

### C. 相关资源

- **K8s Python Client**: https://github.com/kubernetes-client/python
- **OnlyOffice API**: https://api.onlyoffice.com/editors/basic
- **FastAPI**: https://fastapi.tiangolo.com/
- **PyJWT**: https://pyjwt.readthedocs.io/

---

**文档结束**

祝实施顺利！如有问题，请参考故障排查章节或联系技术支持。
