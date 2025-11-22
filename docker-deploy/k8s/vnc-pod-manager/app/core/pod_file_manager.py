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
        path: str = "/root/workspace"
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
            try:
                output = self._exec_command(pod_name, command)
            except Exception as e:
                error_msg = str(e)
                # 检查是否是 "No such file or directory" 错误
                if "No such file or directory" in error_msg or "cannot access" in error_msg:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Directory not found: {path}"
                    )
                # 其他错误继续抛出
                raise

            # 解析输出
            files = FileHelper.parse_ls_output(output)

            return files

        except HTTPException:
            # 重新抛出 HTTPException（如 404）
            raise
        except Exception as e:
            error_msg = str(e)
            # 检查是否是 "No such file or directory" 错误
            if "No such file or directory" in error_msg or "cannot access" in error_msg:
                raise HTTPException(
                    status_code=404,
                    detail=f"Directory not found: {path}"
                )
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
            output_data = []
            error_data = []

            while resp.is_open():
                resp.update(timeout=1)
                if resp.peek_stdout():
                    chunk = resp.read_stdout()
                    if binary:
                        output_data.append(chunk if isinstance(chunk, bytes) else chunk.encode('utf-8'))
                    else:
                        output_data.append(chunk if isinstance(chunk, str) else chunk.decode('utf-8'))
                if resp.peek_stderr():
                    chunk = resp.read_stderr()
                    error_data.append(chunk if isinstance(chunk, str) else chunk.decode('utf-8'))

            resp.close()

            # 组合输出
            stdout = b''.join(output_data) if binary else ''.join(output_data)
            stderr = ''.join(error_data)

            if stderr:
                logger.warning(f"Command stderr: {stderr}")
                # 某些命令即使成功也会有 stderr 输出，只在没有 stdout 时才认为失败
                if not stdout:
                    raise Exception(stderr)

            return stdout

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
