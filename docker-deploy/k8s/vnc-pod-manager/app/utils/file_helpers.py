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
        ".pdf": "word",  # PDF 文件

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
        import re
        files = []
        lines = ls_output.strip().split('\n')

        # 跳过 "total" 行
        for line in lines[1:] if len(lines) > 1 else lines:
            if not line.strip():
                continue

            # ls -la --time-style=iso 格式：
            # permissions links owner group size date filename
            # 例如: drwxr-xr-x 2 root root 4096 1970-01-01 filename with  spaces
            # 使用正则表达式精确匹配前面的字段，保留文件名中的所有空格

            # 正则模式：权限 链接数 所有者 组 大小 日期/时间 文件名
            # ISO格式：drwxr-xr-x 2 root root 4096 1970-01-01 filename
            # 非ISO格式：drwxr-xr-x 2 root root 4096 11-22 10:01 filename
            pattern = r'^(\S+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\S+(?:\s+\S+)?)\s+(.+)$'
            match = re.match(pattern, line)

            if not match:
                continue

            permissions = match.group(1)
            # links = match.group(2)
            # owner = match.group(3)
            # group = match.group(4)
            size_str = match.group(5)
            date_time = match.group(6)
            name = match.group(7)  # 保留文件名中的所有空格

            # 跳过 . 和 ..
            if name in ['.', '..']:
                continue

            # 解析大小
            size = int(size_str) if size_str.isdigit() else 0

            is_dir = permissions.startswith('d')

            files.append({
                "name": name,
                "size": size,
                "isDir": is_dir,
                "modified": date_time,
                "permissions": permissions
            })

        return files
