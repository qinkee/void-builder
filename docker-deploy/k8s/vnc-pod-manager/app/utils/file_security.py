"""文件操作安全验证工具"""

import os
import re
from typing import List
from fastapi import HTTPException


class FileSecurityValidator:
    """文件操作安全验证器"""

    # 允许访问的基础路径
    ALLOWED_BASE_PATHS: List[str] = [
        "/root",              # root 目录（PVC挂载点）
        "/home/void",         # Void用户目录（兼容旧配置）
        "/home/nodeuser",     # 兼容nodeuser（兼容旧配置）
        "/tmp"                # 临时目录
    ]

    # 禁止访问的路径模式
    FORBIDDEN_PATTERNS: List[str] = [
        r"\.\.",          # 目录遍历 ../
        r"/etc/",         # 系统配置
        r"/proc/",        # 进程信息
        r"/sys/",         # 系统信息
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
