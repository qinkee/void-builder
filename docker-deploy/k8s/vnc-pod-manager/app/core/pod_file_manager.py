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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'ls -la --time-style=iso "$(echo {encoded_path} | base64 -d)"']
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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(file_path.encode('utf-8')).decode('ascii')
            stat_output = self._exec_command(pod_name, ['sh', '-c', f'stat -c "%s" "$(echo {encoded_path} | base64 -d)"'])
            file_size = int(stat_output.strip())
            file_size_mb = file_size / (1024 * 1024)

            # 对于大文件（>10MB），使用tar方式下载，速度更快且不易超时
            if file_size > 10 * 1024 * 1024:
                logger.info(f"Using tar method to download large file: {file_size_mb:.2f} MB from {file_path}")
                return self._download_tar(pod_name, file_path)

            # 小文件使用 base64 编码方式读取
            logger.info(f"Using base64 method to download small file: {file_size_mb:.2f} MB from {file_path}")
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(file_path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'base64 < "$(echo {encoded_path} | base64 -d)"']
            base64_output = self._exec_command(pod_name, command, binary=False)

            # 解码 base64
            import base64
            return base64.b64decode(base64_output)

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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            dir_path = os.path.dirname(file_path)
            if dir_path:
                import base64
                encoded_path = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
                self._exec_command(pod_name, ['sh', '-c', f'mkdir -p "$(echo {encoded_path} | base64 -d)"'])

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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(file_path.encode('utf-8')).decode('ascii')
            if recursive:
                command = ['sh', '-c', f'rm -rf "$(echo {encoded_path} | base64 -d)"']
            else:
                command = ['sh', '-c', f'rm "$(echo {encoded_path} | base64 -d)"']

            try:
                self._exec_command(pod_name, command)
                logger.info(f"Successfully deleted {file_path} in pod {pod_name}")
            except Exception as e:
                error_msg = str(e)
                # 如果文件不存在，视为删除成功（幂等性）
                if "No such file or directory" in error_msg or "cannot remove" in error_msg:
                    logger.info(f"File {file_path} does not exist, considering deletion successful (idempotent)")
                    return
                # 其他错误继续抛出
                raise

        except HTTPException:
            # 重新抛出 HTTPException
            raise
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
            # 如果是移动操作（不是重命名），确保目标目录存在
            source_dir = os.path.dirname(source)
            dest_dir = os.path.dirname(destination)
            
            # 如果目标目录与源目录不同，且目标目录不存在，则创建它
            if source_dir != dest_dir:
                # 检查目标目录是否存在，如果不存在则创建
                check_cmd = ['sh', '-c', f'test -d "{dest_dir}" || mkdir -p "{dest_dir}"']
                try:
                    self._exec_command(pod_name, check_cmd)
                    logger.info(f"Ensured destination directory {dest_dir} exists in pod {pod_name}")
                except Exception as e:
                    logger.warning(f"Failed to check/create destination directory {dest_dir}: {e}")
                    # 继续尝试移动，如果失败会抛出异常
            
            # 执行移动操作，使用 -f 强制覆盖（如果目标文件存在）
            # 使用 sh -c 来确保路径中的特殊字符被正确处理
            command = ['sh', '-c', f'mv -f "{source}" "{destination}"']
            logger.info(f"Executing move command: mv -f {source} {destination} in pod {pod_name}")
            
            try:
                output = self._exec_command(pod_name, command)
                # mv 命令成功时通常没有输出，但如果有输出也记录
                if output:
                    logger.info(f"Move command output: {output}")
            except Exception as e:
                error_msg = str(e)
                # 检查是否是文件不存在错误
                if "No such file or directory" in error_msg or "cannot stat" in error_msg:
                    raise HTTPException(status_code=404, detail=f"Source file not found: {source}")
                # 重新抛出异常，让外层处理
                raise
            
            logger.info(f"Successfully moved {source} to {destination} in pod {pod_name}")

        except HTTPException:
            # 重新抛出 HTTPException
            raise
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to move {source} to {destination} in pod {pod_name}: {error_msg}")
            
            # 检查是否是文件不存在错误
            if "No such file or directory" in error_msg or "cannot stat" in error_msg:
                raise HTTPException(status_code=404, detail=f"Source file not found: {source}")
            
            # 检查是否是权限错误
            if "Permission denied" in error_msg:
                raise HTTPException(status_code=403, detail=f"Permission denied: {error_msg}")
            
            # 其他错误返回 500
            raise HTTPException(status_code=500, detail=f"Failed to move: {error_msg}")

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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_source = base64.b64encode(source.encode('utf-8')).decode('ascii')
            encoded_dest = base64.b64encode(destination.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'cp -r "$(echo {encoded_source} | base64 -d)" "$(echo {encoded_dest} | base64 -d)"']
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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'mkdir -p "$(echo {encoded_path} | base64 -d)"']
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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(file_path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'stat -c "%s:%Y:%A:%F" "$(echo {encoded_path} | base64 -d)"']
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
                resp.update(timeout=0.05)  # 性能优化：使用50ms轮询间隔
                if resp.peek_stdout():
                    chunk = resp.read_stdout()
                    if binary:
                        # 🔧 修复：K8s stream 返回的是字符串，但实际是二进制数据
                        # 使用 ISO-8859-1 (latin-1) 的字节值，或者用 raw bytes
                        if isinstance(chunk, bytes):
                            output_data.append(chunk)
                        else:
                            # 方案1：尝试 latin-1（0-255 字节范围）
                            # 方案2：如果失败，尝试把字符串当作 raw bytes
                            try:
                                output_data.append(chunk.encode('latin-1'))
                            except (UnicodeEncodeError, UnicodeDecodeError):
                                # Fallback: 使用字节值直接提取
                                # 这种情况通常是K8s返回了带BOM或特殊编码的数据
                                byte_data = bytes(ord(c) if ord(c) < 256 else 0 for c in chunk)
                                output_data.append(byte_data)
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
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            dir_path = os.path.dirname(file_path)
            file_name = os.path.basename(file_path)
            encoded_dir = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
            encoded_file = base64.b64encode(file_name.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'tar cf - -C "$(echo {encoded_dir} | base64 -d)" "$(echo {encoded_file} | base64 -d)"']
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

    def create_directory_archive(self, pod_name: str, dir_path: str) -> bytes:
        """
        打包目录为 tar.gz 格式

        Args:
            pod_name: Pod 名称
            dir_path: 目录路径

        Returns:
            tar.gz 压缩包的二进制数据
        """
        # 安全验证
        FileSecurityValidator.validate_path(dir_path)

        try:
            # 首先检查目录是否存在
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
            check_command = ['sh', '-c', f'test -d "$(echo {encoded_path} | base64 -d)"']
            try:
                self._exec_command(pod_name, check_command)
            except Exception as e:
                logger.error(f"Directory not found: {dir_path} in pod {pod_name}")
                raise HTTPException(status_code=404, detail=f"Directory not found: {dir_path}")

            # 使用 tar 命令打包目录
            # -c: 创建归档
            # -z: 使用 gzip 压缩
            # -f -: 输出到标准输出
            parent_dir = os.path.dirname(dir_path)
            dir_name = os.path.basename(dir_path)

            # 如果是根目录或根目录的子目录，需要特殊处理
            if not parent_dir or parent_dir == '/':
                parent_dir = '/'

            # 使用 -C 参数切换到父目录，这样压缩包内不会包含完整路径
            # 使用 base64 编码避免二进制数据在 WebSocket 中损坏
            command = ['sh', '-c', f'tar -czf - -C "{parent_dir}" "{dir_name}" | base64']

            logger.info(f"Creating tar.gz archive for directory {dir_path} in pod {pod_name}")

            # 使用流式方式读取 base64 编码的 tar.gz 数据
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

            # 流式读取 base64 编码的数据并解码
            import base64
            tar_chunks = []
            error_chunks = []
            total_read = 0
            base64_buffer = ""  # 缓冲 base64 文本
            DECODE_CHUNK_SIZE = 1024 * 1024  # 每1MB的base64文本解码一次

            while resp.is_open():
                resp.update(timeout=0.05)
                if resp.peek_stdout():
                    chunk = resp.read_stdout()
                    # 确保是字符串
                    if isinstance(chunk, bytes):
                        chunk = chunk.decode('utf-8')

                    # 添加到缓冲区
                    base64_buffer += chunk

                    # 当累积足够的数据时解码
                    if len(base64_buffer) >= DECODE_CHUNK_SIZE:
                        # 移除所有空白字符（换行、空格等）
                        clean_base64 = ''.join(base64_buffer.split())

                        # 计算可以解码的长度（必须是4的倍数）
                        decodable_len = (len(clean_base64) // 4) * 4

                        if decodable_len > 0:
                            # 取出可解码的部分
                            to_decode = clean_base64[:decodable_len]
                            remaining = clean_base64[decodable_len:]

                            # 解码
                            try:
                                decoded = base64.b64decode(to_decode)
                                tar_chunks.append(decoded)
                                total_read += len(decoded)

                                # 重置buffer，只保留剩余的字符
                                base64_buffer = remaining

                                # 每读取 10MB 记录一次进度
                                if total_read % (10 * 1024 * 1024) < 1024 * 1024:
                                    logger.debug(f"Archive creation progress: {total_read / (1024 * 1024):.2f} MB")
                            except Exception as e:
                                logger.error(f"Base64 decode error: {e}")
                                # 清空buffer继续
                                base64_buffer = ""

                if resp.peek_stderr():
                    error_chunk = resp.read_stderr()
                    error_chunks.append(error_chunk if isinstance(error_chunk, str) else error_chunk.decode('utf-8'))

            # 关闭连接
            resp.close()

            # 处理剩余的 base64 数据
            if base64_buffer:
                clean_base64 = ''.join(base64_buffer.split())
                if clean_base64:
                    try:
                        # 可能需要 padding
                        padding = (4 - len(clean_base64) % 4) % 4
                        clean_base64 += '=' * padding
                        decoded = base64.b64decode(clean_base64)
                        tar_chunks.append(decoded)
                        total_read += len(decoded)
                    except Exception as e:
                        logger.warning(f"Failed to decode remaining base64 data: {e}")

            # 检查错误输出
            stderr_output = ''.join(error_chunks)
            if stderr_output:
                logger.warning(f"Archive creation stderr: {stderr_output}")
                if not tar_chunks:
                    raise Exception(f"Tar command failed: {stderr_output}")

            # 合并所有块
            tar_data = b''.join(tar_chunks)

            if not tar_data:
                raise Exception("No data returned from tar command")

            size_mb = len(tar_data) / (1024 * 1024)
            logger.info(f"tar.gz archive created successfully: {size_mb:.2f} MB")

            return tar_data

        except HTTPException:
            # 重新抛出 HTTPException
            raise
        except Exception as e:
            logger.error(f"Failed to create directory archive for {dir_path} in pod {pod_name}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Failed to create archive: {str(e)}")

    def _upload_tar(self, pod_name: str, file_path: str, content: bytes):
        """
        使用 tar 方式上传文件

        Args:
            pod_name: Pod 名称
            file_path: 文件路径
            content: 文件内容
        """
        try:
            file_size_mb = len(content) / (1024 * 1024)
            logger.info(f"Creating tar archive for {file_size_mb:.2f} MB file: {file_path}")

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
            tar_size_mb = len(tar_data) / (1024 * 1024)
            logger.info(f"Tar archive created: {tar_size_mb:.2f} MB")

            # 执行 tar 解压命令
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            dir_path = os.path.dirname(file_path)
            encoded_dir = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'tar xf - -C "$(echo {encoded_dir} | base64 -d)"']

            logger.info(f"Starting tar upload to pod {pod_name}, directory: {dir_path}")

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

            # 分块写入 tar 数据（避免一次性写入大文件导致超时）
            chunk_size = 1024 * 1024  # 1MB chunks
            total_written = 0
            tar_data_io = io.BytesIO(tar_data)

            while True:
                chunk = tar_data_io.read(chunk_size)
                if not chunk:
                    break
                resp.write_stdin(chunk)
                total_written += len(chunk)

                # 每写入 10MB 记录一次进度
                if total_written % (10 * 1024 * 1024) < chunk_size:
                    logger.debug(f"Tar upload progress: {total_written / (1024 * 1024):.2f} MB")

            logger.info(f"Tar data written: {total_written / (1024 * 1024):.2f} MB")

            # 等待命令完成
            resp.close()

            logger.info(f"Tar upload completed successfully: {file_path}")

        except Exception as e:
            logger.error(f"Failed to upload file via tar: {e}", exc_info=True)
            raise

    def read_file_stream(self, pod_name: str, file_path: str):
        """
        流式读取文件（生成器，使用base64编码避免二进制数据损坏）

        Args:
            pod_name: Pod 名称
            file_path: 文件路径

        Yields:
            文件内容块（字节）
        """
        # 安全验证
        FileSecurityValidator.validate_path(file_path)

        try:
            # 使用 base64 命令流式读取文件，避免二进制数据在WebSocket中损坏
            # base64输出是纯ASCII文本，可以安全地通过WebSocket传输
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_path = base64.b64encode(file_path.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'base64 < "$(echo {encoded_path} | base64 -d)"']

            logger.info(f"Starting base64 streaming download from pod {pod_name}: {file_path}")

            # 执行命令并流式读取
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

            # 流式读取base64编码的数据并解码
            # 策略：累积一定量的base64文本（去除换行），然后解码并yield
            import base64
            error_chunks = []
            total_bytes = 0
            base64_buffer = ""  # 缓冲base64文本
            DECODE_CHUNK_SIZE = 1024 * 1024  # 每1MB的base64文本解码一次（约750KB原始数据）

            while resp.is_open():
                resp.update(timeout=0.05)  # 性能优化：从1秒减少到50ms

                # 读取stdout（base64文本）
                if resp.peek_stdout():
                    chunk = resp.read_stdout()
                    # 确保是字符串
                    if isinstance(chunk, bytes):
                        chunk = chunk.decode('utf-8')

                    # 添加到缓冲区
                    base64_buffer += chunk

                    # 当累积足够的数据时解码
                    if len(base64_buffer) >= DECODE_CHUNK_SIZE:
                        # 移除所有空白字符（换行、空格等）
                        clean_base64 = ''.join(base64_buffer.split())

                        # 计算可以解码的长度（必须是4的倍数）
                        decodable_len = (len(clean_base64) // 4) * 4

                        if decodable_len > 0:
                            # 取出可解码的部分
                            to_decode = clean_base64[:decodable_len]
                            remaining = clean_base64[decodable_len:]

                            # 解码并yield
                            try:
                                decoded = base64.b64decode(to_decode)
                                total_bytes += len(decoded)
                                yield decoded

                                # 重置buffer，只保留剩余的字符
                                base64_buffer = remaining
                            except Exception as e:
                                logger.error(f"Base64 decode error: {e}")
                                # 清空buffer继续
                                base64_buffer = ""

                # 收集错误信息
                if resp.peek_stderr():
                    error_chunk = resp.read_stderr()
                    error_chunks.append(error_chunk if isinstance(error_chunk, str) else error_chunk.decode('utf-8'))

            resp.close()

            # 处理剩余的base64数据
            if base64_buffer:
                clean_base64 = ''.join(base64_buffer.split())
                if clean_base64:
                    try:
                        # 可能需要padding
                        padding = (4 - len(clean_base64) % 4) % 4
                        clean_base64 += '=' * padding
                        decoded = base64.b64decode(clean_base64)
                        total_bytes += len(decoded)
                        yield decoded
                    except Exception as e:
                        logger.warning(f"Failed to decode remaining base64 data: {e}")

            # 记录传输完成
            logger.info(f"Base64 streaming download completed: {total_bytes / (1024*1024):.2f} MB from {file_path}")

            # 检查错误
            if error_chunks:
                error_msg = ''.join(error_chunks)
                if error_msg.strip():
                    logger.error(f"Stderr from base64 command: {error_msg}")
                    raise Exception(f"Base64 command failed: {error_msg}")

        except Exception as e:
            logger.error(f"Failed to stream file {file_path} from pod {pod_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to stream file: {str(e)}")

    def _download_tar(self, pod_name: str, file_path: str) -> bytes:
        """
        使用 tar 方式下载文件（适合大文件，避免超时）

        Args:
            pod_name: Pod 名称
            file_path: 文件路径

        Returns:
            文件内容（字节）
        """
        try:
            # 获取文件名和目录
            file_name = os.path.basename(file_path)
            dir_path = os.path.dirname(file_path)

            # 使用 tar 打包并输出到 stdout
            # -c: 创建归档  -f -: 输出到stdout  -C: 切换到目录
            # 使用 base64 编码路径以避免中文字符和特殊字符的 shell 转义问题
            import base64
            encoded_dir = base64.b64encode(dir_path.encode('utf-8')).decode('ascii')
            encoded_file = base64.b64encode(file_name.encode('utf-8')).decode('ascii')
            command = ['sh', '-c', f'tar -cf - -C "$(echo {encoded_dir} | base64 -d)" "$(echo {encoded_file} | base64 -d)"']

            logger.info(f"Starting tar download from pod {pod_name}: {file_path}")

            # 执行命令并读取 tar 数据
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

            # 分块读取 tar 数据
            tar_chunks = []
            error_chunks = []
            total_read = 0

            while resp.is_open():
                resp.update(timeout=0.05)
                if resp.peek_stdout():
                    chunk = resp.read_stdout()
                    # K8s stream 返回的是字节数据，直接使用
                    if isinstance(chunk, str):
                        # 如果是字符串，转换为字节（使用UTF-8，因为tar是二进制数据）
                        chunk = chunk.encode('utf-8', errors='surrogateescape')
                    tar_chunks.append(chunk)
                    total_read += len(chunk)

                    # 每读取 10MB 记录一次进度
                    if total_read % (10 * 1024 * 1024) < 1024 * 1024:
                        logger.debug(f"Tar download progress: {total_read / (1024 * 1024):.2f} MB")

                if resp.peek_stderr():
                    error_chunk = resp.read_stderr()
                    error_chunks.append(error_chunk if isinstance(error_chunk, str) else error_chunk.decode('utf-8'))

            # 关闭连接
            resp.close()

            # 检查错误输出
            stderr_output = ''.join(error_chunks)
            if stderr_output:
                logger.warning(f"Tar download stderr: {stderr_output}")
                if not tar_chunks:
                    raise Exception(f"Tar command failed: {stderr_output}")

            logger.info(f"Tar data read: {total_read / (1024 * 1024):.2f} MB")

            # 合并所有块
            tar_data = b''.join(tar_chunks)

            # 解压 tar 包提取文件内容
            tar_buffer = io.BytesIO(tar_data)
            with tarfile.open(fileobj=tar_buffer, mode='r') as tar:
                # 提取指定文件
                member = tar.getmember(file_name)
                file_obj = tar.extractfile(member)
                if file_obj is None:
                    raise Exception(f"Failed to extract file {file_name} from tar")
                file_content = file_obj.read()

            logger.info(f"Tar download completed successfully: {file_path}, size: {len(file_content) / (1024 * 1024):.2f} MB")

            return file_content

        except Exception as e:
            logger.error(f"Failed to download file via tar: {e}", exc_info=True)
            raise
