"""技能包解析器"""

import os
import shutil
import tempfile
import zipfile
import tarfile
import rarfile
import gzip
import json
import asyncio
import logging
import requests
from typing import Dict, Optional
from kubernetes.stream import stream
from fastapi import HTTPException

logger = logging.getLogger(__name__)


class SkillParser:
    """技能包解析器 - 下载、解压、分析和清理技能包"""

    def __init__(self, k8s_client, namespace: str):
        """
        初始化

        Args:
            k8s_client: K8s 客户端实例
            namespace: K8s 命名空间
        """
        self.v1 = k8s_client.v1
        self.namespace = namespace

    async def parse_skill_package(
        self,
        pod_name: str,
        file_url: str,
        timeout: int = 300
    ) -> Dict[str, str]:
        """
        解析技能包

        Args:
            pod_name: Pod 名称
            file_url: 技能包文件URL
            timeout: 超时时间（秒）

        Returns:
            包含技能名称和描述的字典: {"name": "技能名称", "description": "技能描述"}
        """
        temp_dir = None
        skill_file_path = None

        try:
            # 1. 在 Pod 中创建临时目录
            temp_dir = await self._create_temp_directory(pod_name)
            logger.info(f"Created temp directory in pod {pod_name}: {temp_dir}")

            # 2. 下载技能包到 Pod
            skill_file_path = await self._download_file_to_pod(
                pod_name, file_url, temp_dir
            )
            logger.info(f"Downloaded skill package to: {skill_file_path}")

            # 3. 解压技能包
            extract_dir = await self._extract_package(pod_name, skill_file_path, temp_dir)
            logger.info(f"Extracted skill package to: {extract_dir}")

            # 4. 使用 Happy CLI 分析技能
            skill_info = await self._analyze_skill_with_happy(
                pod_name, extract_dir, timeout
            )
            logger.info(f"Analyzed skill: {skill_info}")

            return skill_info

        except Exception as e:
            logger.error(f"Failed to parse skill package: {e}")
            raise HTTPException(status_code=500, detail=f"技能包解析失败: {str(e)}")

        finally:
            # 5. 清理临时文件
            if temp_dir:
                try:
                    await self._cleanup_temp_directory(pod_name, temp_dir)
                    logger.info(f"Cleaned up temp directory: {temp_dir}")
                except Exception as e:
                    logger.warning(f"Failed to cleanup temp directory: {e}")

    async def _create_temp_directory(self, pod_name: str) -> str:
        """在 Pod 中创建临时目录"""
        temp_dir_name = f"skill_temp_{os.urandom(8).hex()}"
        temp_dir = f"/tmp/{temp_dir_name}"

        command = ["mkdir", "-p", temp_dir]
        await self._exec_command(pod_name, command)

        return temp_dir

    async def _download_file_to_pod(
        self,
        pod_name: str,
        file_url: str,
        temp_dir: str
    ) -> str:
        """下载文件到 Pod 的临时目录"""
        # 从URL中提取文件名
        filename = os.path.basename(file_url.split('?')[0])
        if not filename or filename == '':
            filename = 'skill_package.zip'

        file_path = os.path.join(temp_dir, filename)

        # 使用 curl 下载文件到 Pod
        command = [
            "curl",
            "-s",  # 静默模式，不显示进度信息
            "-L",  # 跟随重定向
            "-f",  # 失败时返回错误
            "-o", file_path,
            file_url
        ]

        try:
            await self._exec_command(pod_name, command, timeout=120)
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"下载技能包失败: {str(e)}"
            )

        return file_path

    async def _flatten_extracted_dir(
        self,
        pod_name: str,
        extract_dir: str
    ) -> str:
        """
        处理解压后的目录结构，自动剥离单一顶层目录

        如果解压后只有一个顶层目录，将其内容提升到解压目录；
        如果有多个顶层项（文件或目录），保持原样。

        Args:
            pod_name: Pod 名称
            extract_dir: 解压目录

        Returns:
            扁平化后的目录路径（可能与输入相同）
        """
        try:
            # 列出解压目录的所有内容（包括隐藏文件，排除 . 和 ..）
            list_cmd = ["sh", "-c", f"ls -A '{extract_dir}' 2>/dev/null || echo ''"]
            output = await self._exec_command(pod_name, list_cmd)
            items = [item.strip() for item in output.strip().split('\n') if item.strip()]

            if not items:
                logger.warning(f"Extract directory is empty: {extract_dir}")
                return extract_dir

            logger.info(f"Found {len(items)} top-level items in extracted package")

            # 如果只有一个顶层项，检查是否为目录
            if len(items) == 1:
                item_name = items[0]
                item_path = os.path.join(extract_dir, item_name)

                # 检查是否为目录
                check_dir_cmd = ["sh", "-c", f"test -d '{item_path}' && echo 'dir' || echo 'file'"]
                result = await self._exec_command(pod_name, check_dir_cmd)

                if result.strip() == 'dir':
                    # 单一顶层目录，使用该目录作为新的根目录
                    logger.info(f"Detected single top-level directory: {item_name}, using it as root")
                    return item_path

            # 多个顶层项或单个文件，保持原样
            logger.info(f"Multiple top-level items or single file, keeping original structure")
            return extract_dir

        except Exception as e:
            logger.error(f"Failed to flatten directory structure: {e}")
            # 如果扁平化失败，返回原始目录
            logger.warning("Directory flattening failed, using original structure")
            return extract_dir

    async def _extract_package(
        self,
        pod_name: str,
        file_path: str,
        temp_dir: str
    ) -> str:
        """
        解压技能包

        支持的压缩格式：zip, tar, tar.gz, tgz, tar.bz2, rar, 7z, gz

        解压后会自动扁平化目录结构：
        - 如果解压后只有一个顶层目录，直接使用该目录
        - 如果有多个顶层项，使用解压目录
        """
        extract_dir = os.path.join(temp_dir, "extracted")

        # 创建解压目录
        await self._exec_command(pod_name, ["mkdir", "-p", extract_dir])

        # 根据文件扩展名选择解压命令
        if file_path.endswith('.zip'):
            # 使用 python3 解压 zip 文件（因为 unzip 命令可能不可用）
            python_script = f"""
import zipfile
with zipfile.ZipFile("{file_path}", "r") as zip_ref:
    zip_ref.extractall("{extract_dir}")
"""
            command = ["python3", "-c", python_script]
        elif file_path.endswith('.tar.gz') or file_path.endswith('.tgz'):
            command = ["tar", "-xzf", file_path, "-C", extract_dir]
        elif file_path.endswith('.tar.bz2'):
            command = ["tar", "-xjf", file_path, "-C", extract_dir]
        elif file_path.endswith('.tar'):
            command = ["tar", "-xf", file_path, "-C", extract_dir]
        elif file_path.endswith('.rar'):
            # 使用 unrar 解压 RAR 文件
            command = ["unrar", "x", "-o+", file_path, extract_dir + "/"]
        elif file_path.endswith('.7z'):
            # 使用 7z 解压 7z 文件
            command = ["7z", "x", f"-o{extract_dir}", file_path, "-y"]
        elif file_path.endswith('.gz') and not file_path.endswith('.tar.gz'):
            # 单独的 .gz 文件（非 .tar.gz）
            command = ["sh", "-c", f"gunzip -c '{file_path}' > '{extract_dir}/{os.path.basename(file_path)[:-3]}'"]
        else:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件格式: {file_path}"
            )

        try:
            await self._exec_command(pod_name, command, timeout=60)
            logger.info(f"Package extracted to: {extract_dir}")

            # 扁平化目录结构
            flattened_dir = await self._flatten_extracted_dir(pod_name, extract_dir)
            logger.info(f"Flattened directory: {flattened_dir}")

            return flattened_dir

        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"解压技能包失败: {str(e)}"
            )

    async def _analyze_skill_with_happy(
        self,
        pod_name: str,
        skill_dir: str,
        timeout: int
    ) -> Dict[str, str]:
        """使用 Happy CLI 分析技能"""
        # 构造 Happy CLI 命令 - 让Claude读取SKILL.md并提取name和description
        # 关闭全域感知和联网搜索，只关注当前目录
        prompt = """关闭全域感知，关闭联网搜索。

请检查当前目录中的SKILL.md文件，提取YAML frontmatter中的name和description字段。

技能包结构说明：
- 必须包含SKILL.md文件
- SKILL.md文件开头有YAML frontmatter（用---包围）
- frontmatter中包含name（技能名称）和description（技能描述）字段

请按以下步骤操作：
1. 查找SKILL.md文件（可能在当前目录或子目录中）
2. 读取SKILL.md文件内容
3. 解析YAML frontmatter，提取name和description字段
4. 返回JSON格式: {"name": "技能名称", "description": "技能描述（中文翻译）"}

注意：description如果是英文，请翻译成中文。"""

        command = [
            "sh", "-c",
            f"cd {skill_dir} && happy --print '{prompt}'"
        ]

        try:
            result = await self._exec_command(pod_name, command, timeout=timeout)
            logger.info(f"Happy CLI output: {result}")

            # 尝试从输出中提取 JSON
            skill_info = self._extract_json_from_output(result)

            if not skill_info or 'name' not in skill_info:
                # 如果没有找到有效的 JSON，返回默认值
                return {
                    "name": os.path.basename(skill_dir),
                    "description": "技能分析中..."
                }

            return {
                "name": skill_info.get("name", "未知技能"),
                "description": skill_info.get("description", "暂无描述")
            }

        except Exception as e:
            logger.error(f"Failed to analyze skill with Happy CLI: {e}")
            # 返回默认值而不是抛出异常
            return {
                "name": os.path.basename(skill_dir),
                "description": f"分析失败: {str(e)}"
            }

    def _extract_json_from_output(self, output: str) -> Optional[Dict]:
        """从输出中提取 JSON 数据"""
        try:
            # 查找 JSON 对象
            start_idx = output.find('{')
            end_idx = output.rfind('}')

            if start_idx != -1 and end_idx != -1:
                json_str = output[start_idx:end_idx + 1]
                return json.loads(json_str)

        except Exception as e:
            logger.warning(f"Failed to extract JSON from output: {e}")

        return None

    async def _cleanup_temp_directory(self, pod_name: str, temp_dir: str):
        """清理临时目录"""
        command = ["rm", "-rf", temp_dir]
        await self._exec_command(pod_name, command)

    async def _exec_command(
        self,
        pod_name: str,
        command: list,
        timeout: int = 30
    ) -> str:
        """在 Pod 中执行命令"""
        try:
            # 执行命令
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

            # 读取输出
            output = []
            errors = []

            while resp.is_open():
                resp.update(timeout=timeout)
                if resp.peek_stdout():
                    output.append(resp.read_stdout())
                if resp.peek_stderr():
                    errors.append(resp.read_stderr())

            resp.close()

            # 检查是否有错误
            if errors:
                error_msg = ''.join(errors)
                if error_msg.strip():  # 只有非空错误才抛出异常
                    raise RuntimeError(f"Command failed: {error_msg}")

            return ''.join(output)

        except Exception as e:
            logger.error(f"Failed to execute command in pod {pod_name}: {e}")
            raise
