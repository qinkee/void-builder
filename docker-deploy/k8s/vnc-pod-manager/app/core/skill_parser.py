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
from typing import Dict, Optional, List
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

    async def parse_skill_package_multi(
        self,
        pod_name: str,
        file_url: str,
        timeout: int = 300
    ) -> List[Dict[str, str]]:
        """
        解析技能包（支持多技能）

        Args:
            pod_name: Pod 名称
            file_url: 技能包文件URL
            timeout: 超时时间（秒）

        Returns:
            技能列表: [{"name": "skill1", "description": "..."}, ...]
        """
        temp_dir = None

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

            # 4. 递归查找所有 SKILL.md 文件
            skill_dirs = await self._find_all_skill_dirs(pod_name, extract_dir)
            logger.info(f"Found {len(skill_dirs)} skill directories: {skill_dirs}")

            if not skill_dirs:
                raise ValueError("No SKILL.md found in the package")

            # 5. 并行分析所有技能
            logger.info(f"Starting parallel analysis of {len(skill_dirs)} skills")

            # 创建并行任务
            tasks = [
                self._analyze_skill_with_claude(pod_name, skill_dir, timeout)
                for skill_dir in skill_dirs
            ]

            # 并行执行所有技能分析
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # 处理结果
            skills = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Failed to analyze skill in {skill_dirs[i]}: {result}")
                    # 使用目录名作为fallback
                    skills.append({
                        "name": os.path.basename(skill_dirs[i]),
                        "description": f"分析失败: {str(result)}"
                    })
                else:
                    skills.append(result)
                    logger.info(f"Analyzed skill {i+1}/{len(skill_dirs)}: {result['name']}")

            if not skills:
                raise ValueError("Failed to analyze any skill")

            return skills

        except Exception as e:
            logger.error(f"Failed to parse skill package: {e}")
            raise HTTPException(status_code=500, detail=f"技能包解析失败: {str(e)}")

        finally:
            # 6. 清理临时文件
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

            # 修复 Windows 路径分隔符（反斜杠转正斜杠）
            await self._fix_windows_paths(pod_name, extract_dir)
            logger.info(f"Fixed Windows paths in: {extract_dir}")

            # 扁平化目录结构
            flattened_dir = await self._flatten_extracted_dir(pod_name, extract_dir)
            logger.info(f"Flattened directory: {flattened_dir}")

            return flattened_dir

        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"解压技能包失败: {str(e)}"
            )

    async def _fix_windows_paths(
        self,
        pod_name: str,
        extract_dir: str
    ):
        """
        修复 Windows 路径分隔符问题

        将包含反斜杠的文件名转换为正确的目录结构
        例如: code-review\SKILL.md -> code-review/SKILL.md
        """
        try:
            # 使用 Python 脚本在 Pod 中处理，避免 shell 转义问题
            python_script = f"""
import os
import shutil

extract_dir = "{extract_dir}"

# 遍历所有文件
for root, dirs, files in os.walk(extract_dir):
    for filename in files:
        if '\\\\' in filename:
            # 文件名包含反斜杠
            old_path = os.path.join(root, filename)

            # 将反斜杠分割成目录和文件
            parts = filename.split('\\\\')

            if len(parts) > 1:
                # 创建目标目录结构
                target_dir = os.path.join(root, *parts[:-1])
                os.makedirs(target_dir, exist_ok=True)

                # 移动文件到新位置
                target_file = os.path.join(target_dir, parts[-1])
                shutil.move(old_path, target_file)

                print(f"Fixed: {{filename}} -> {{'/'.join(parts)}}")
"""

            # 执行 Python 脚本
            command = ["python3", "-c", python_script]
            output = await self._exec_command(pod_name, command, timeout=30)

            if output.strip():
                logger.info(f"Fixed Windows paths: {output.strip()}")
            else:
                logger.info("No Windows-style paths found")

        except Exception as e:
            logger.warning(f"Failed to fix Windows paths: {e}")
            # 不抛出异常，让后续流程继续

    async def _analyze_skill_with_claude(
        self,
        pod_name: str,
        skill_dir: str,
        timeout: int
    ) -> Dict[str, str]:
        """使用 Claude CLI 快速分析技能"""
        # 优化的提示词 - 直接、精准、快速
        prompt = """Read SKILL.md in current directory and extract YAML frontmatter. Output ONLY valid JSON: {"name": "...", "description": "..."}. If description is English, translate to Chinese. No explanations."""

        # 使用 --print 模式，只读操作不需要权限确认
        command = [
            "sh", "-c",
            f"cd {skill_dir} && claude --print '{prompt}'"
        ]

        try:
            result = await self._exec_command(pod_name, command, timeout=timeout)
            logger.info(f"Claude CLI output: {result[:200]}...")  # 只记录前200字符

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
            logger.error(f"Failed to analyze skill with Claude CLI: {e}")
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

    async def _find_all_skill_dirs(
        self,
        pod_name: str,
        root_dir: str
    ) -> List[str]:
        """
        递归查找所有包含 SKILL.md 的目录

        Args:
            pod_name: Pod 名称
            root_dir: 根目录路径

        Returns:
            目录路径列表
        """
        # 首先列出目录内容以便调试
        try:
            ls_output = await self._exec_command(pod_name, ["ls", "-la", root_dir], timeout=10)
            logger.info(f"Directory contents of {root_dir}:\n{ls_output}")
        except Exception as e:
            logger.warning(f"Failed to list directory: {e}")

        # 查找所有 .md 文件以便调试
        try:
            all_md_cmd = ["find", root_dir, "-name", "*.md", "-type", "f"]
            all_md_output = await self._exec_command(pod_name, all_md_cmd, timeout=30)
            logger.info(f"All .md files found:\n{all_md_output}")
        except Exception as e:
            logger.warning(f"Failed to find .md files: {e}")

        # 查找 SKILL.md（大小写不敏感）
        command = [
            "find", root_dir,
            "-iname", "SKILL.md",  # 使用 -iname 忽略大小写
            "-type", "f"
        ]

        try:
            output = await self._exec_command(pod_name, command, timeout=30)
            logger.info(f"Find SKILL.md output: {output}")

            skill_files = [
                line.strip()
                for line in output.strip().split('\n')
                if line.strip()
            ]

            logger.info(f"Parsed skill files: {skill_files}")

            # 提取目录路径
            skill_dirs = [os.path.dirname(f) for f in skill_files]

            logger.info(f"Skill directories: {skill_dirs}")

            return skill_dirs
        except Exception as e:
            logger.error(f"Failed to find SKILL.md files: {e}")
            return []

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
        import time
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

            # 性能优化：使用小的轮询间隔（0.05秒）而不是整个 timeout
            # 同时使用 start_time 来控制整体超时
            start_time = time.time()
            poll_interval = 0.05  # 50ms 轮询间隔

            while resp.is_open():
                # 检查整体超时
                if time.time() - start_time > timeout:
                    resp.close()
                    raise TimeoutError(f"Command execution timed out after {timeout}s")

                resp.update(timeout=poll_interval)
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

        except TimeoutError:
            raise
        except Exception as e:
            logger.error(f"Failed to execute command in pod {pod_name}: {e}")
            raise
