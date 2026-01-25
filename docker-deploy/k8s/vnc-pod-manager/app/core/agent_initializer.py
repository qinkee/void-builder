"""智能体初始化器 - 负责下载技能包、配置系统提示和初始化 MCP 服务器"""

import os
import json
import logging
import httpx
from typing import Dict, List, Optional
from kubernetes.stream import stream
from redis import Redis
from datetime import datetime

from app.models.agent import AgentAPIResponse, AgentData
from app.core.task_manager import TaskManager
from app.config import settings

logger = logging.getLogger(__name__)


class AgentInitializer:
    """智能体初始化器"""

    def __init__(
        self,
        k8s_client,
        namespace: str,
        pod_file_manager,
        skill_parser,
        task_manager: TaskManager,
        redis_client: Redis
    ):
        """
        初始化

        Args:
            k8s_client: K8s 客户端实例
            namespace: K8s 命名空间
            pod_file_manager: Pod 文件管理器
            skill_parser: 技能解析器
            task_manager: 任务管理器
            redis_client: Redis 客户端（用于版本缓存）
        """
        self.v1 = k8s_client.v1
        self.namespace = namespace
        self.pod_file_manager = pod_file_manager
        self.skill_parser = skill_parser
        self.task_manager = task_manager
        self.redis = redis_client
        self.version_cache_ttl = 7 * 24 * 3600  # 7天

    async def initialize_agent(
        self,
        pod_name: str,
        agent_id: str,
        task_id: str,
        user_token: str = None,
        timeout: int = 600,
        version: int = None
    ):
        """
        初始化智能体（后台任务）

        Args:
            pod_name: Pod 名称
            agent_id: 智能体 ID
            task_id: 任务 ID
            user_token: 用户 API token（用于 IM API 认证）
            timeout: 超时时间（秒）
            version: 智能体配置版本号（用于去重）
        """
        try:
            # 更新状态为处理中
            self.task_manager.update_task_status(
                task_id,
                status="processing",
                current_step="fetching_agent"
            )

            # 1. 获取智能体信息
            logger.info(f"Task {task_id}: Fetching agent info for agent_id: {agent_id}")
            agent_data = await self._fetch_agent_info(agent_id, user_token)

            # 如果智能体不存在（历史会话场景），直接标记为成功
            if agent_data is None:
                logger.info(f"Task {task_id}: Agent {agent_id} not found. This is a legacy session. Marking as success.")
                self.task_manager.complete_task(task_id)
                return

            # 更新任务的总数信息
            total_skills = len(agent_data.skills) if agent_data.skills else 0
            total_mcp = len(agent_data.mcp.servers) if agent_data.mcp and agent_data.mcp.enabled else 0

            self.task_manager.update_task_status(
                task_id,
                **{
                    "progress.total_skills": total_skills,
                    "progress.total_mcp_servers": total_mcp
                }
            )

            # 2. 下载并安装技能包
            skills_cached = False
            if agent_data.skills:
                # 检查技能包缓存
                if version is not None:
                    skills_cache_key = f"agent_init_skills:{pod_name}:{agent_id}:{version}"
                    skills_cached = self.redis.get(skills_cache_key)
                    if skills_cached:
                        logger.info(f"Task {task_id}: Skills version {version} already installed. Skipping skill installation.")
                        # 更新任务进度（标记为已完成，但不实际安装）
                        for skill in agent_data.skills:
                            self.task_manager.add_skill_installed(task_id, skill.name)

                # 如果没有缓存，执行安装
                if not skills_cached:
                    self.task_manager.update_task_status(task_id, current_step="installing_skills")
                    logger.info(f"Task {task_id}: Installing {len(agent_data.skills)} skills")

                    # 按 fileUrl 分组技能（去重）
                    from collections import defaultdict
                    file_url_to_skills = defaultdict(list)
                    for skill in agent_data.skills:
                        file_url_to_skills[str(skill.fileUrl)].append(skill)

                    logger.info(f"Task {task_id}: Found {len(file_url_to_skills)} unique file URLs for {len(agent_data.skills)} skills")

                    # 按 fileUrl 安装技能包
                    for file_url, skills in file_url_to_skills.items():
                        skill_names = [skill.name for skill in skills]
                        try:
                            await self._install_skills_from_package(pod_name, file_url, skill_names)
                            # 更新任务进度
                            for skill in skills:
                                self.task_manager.add_skill_installed(task_id, skill.name)
                                logger.info(f"Task {task_id}: Skill installed: {skill.name}")
                        except Exception as e:
                            error_msg = f"Failed to install skills from {file_url}: {str(e)}"
                            logger.error(error_msg)
                            self.task_manager.add_error(task_id, error_msg)

                    # 安装成功后写入缓存
                    if version is not None:
                        self.redis.setex(skills_cache_key, self.version_cache_ttl, "1")
                        logger.info(f"Task {task_id}: Cached skills installation for version {version}")

            # 3. 创建 CLAUDE.md 文件
            self.task_manager.update_task_status(task_id, current_step="creating_claude_md")
            logger.info(f"Task {task_id}: Creating CLAUDE.md file")

            try:
                await self._create_claude_md(pod_name, agent_data.systemPrompt)
                self.task_manager.set_claude_md_created(task_id, True)
                logger.info(f"Task {task_id}: CLAUDE.md created successfully")
            except Exception as e:
                error_msg = f"Failed to create CLAUDE.md: {str(e)}"
                logger.error(error_msg)
                self.task_manager.add_error(task_id, error_msg)

            # 4. 初始化 MCP 服务器
            mcp_cached = False
            if agent_data.mcp and agent_data.mcp.enabled and agent_data.mcp.servers:
                # 检查 MCP 缓存
                if version is not None:
                    mcp_cache_key = f"agent_init_mcp:{pod_name}:{agent_id}:{version}"
                    mcp_cached = self.redis.get(mcp_cache_key)
                    if mcp_cached:
                        logger.info(f"Task {task_id}: MCP version {version} already configured. Skipping MCP configuration.")
                        # 更新任务进度（标记为已完成，但不实际配置）
                        for mcp_server in agent_data.mcp.servers:
                            self.task_manager.add_mcp_server_initialized(task_id, mcp_server.name)

                # 如果没有缓存，执行配置
                if not mcp_cached:
                    self.task_manager.update_task_status(task_id, current_step="configuring_mcp")
                    logger.info(f"Task {task_id}: Initializing {len(agent_data.mcp.servers)} MCP servers")

                    for mcp_server in agent_data.mcp.servers:
                        try:
                            await self._install_mcp_server(pod_name, mcp_server)
                            self.task_manager.add_mcp_server_initialized(task_id, mcp_server.name)
                            logger.info(f"Task {task_id}: MCP server initialized: {mcp_server.name}")
                        except Exception as e:
                            error_msg = f"Failed to initialize MCP server {mcp_server.name}: {str(e)}"
                            logger.error(error_msg)
                            self.task_manager.add_error(task_id, error_msg)

                    # 配置成功后写入缓存
                    if version is not None:
                        self.redis.setex(mcp_cache_key, self.version_cache_ttl, "1")
                        logger.info(f"Task {task_id}: Cached MCP configuration for version {version}")

            # 5. 写入当前智能体信息文件（供 happy-cli 读取）
            await self._write_current_agent_info(pod_name, agent_id, agent_data.name if hasattr(agent_data, 'name') else None)
            logger.info(f"Task {task_id}: Current agent info written to /root/.happy/current_agent.json")

            # 6. 标记任务完成（先让前端显示成功状态，推荐问题异步生成）
            self.task_manager.complete_task(task_id)
            logger.info(f"Task {task_id}: Agent initialization completed (recommendations generating in background)")

            # 7. 异步生成推荐问题（后台执行，不阻塞）
            # 使用 asyncio.create_task 在后台生成，前端可以继续轮询获取推荐问题
            import asyncio
            asyncio.create_task(self._generate_recommendations_background(task_id, pod_name, agent_data))

        except Exception as e:
            error_msg = f"Agent initialization failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            self.task_manager.fail_task(task_id, error_msg)

    async def _generate_recommendations_background(
        self,
        task_id: str,
        pod_name: str,
        agent_data: AgentData
    ) -> None:
        """
        后台异步生成推荐问题（不阻塞主流程）
        """
        try:
            logger.info(f"Task {task_id}: Starting background recommendation generation")
            recommendations = await self._generate_recommendations(pod_name, agent_data, timeout=30)
            if recommendations:
                self.task_manager.set_recommendations(task_id, recommendations)
                logger.info(f"Task {task_id}: Background generated {len(recommendations)} recommendations")
            else:
                logger.info(f"Task {task_id}: No recommendations generated in background")
        except Exception as e:
            logger.warning(f"Task {task_id}: Background recommendation generation failed (non-fatal): {e}")

    async def _fetch_agent_info(self, agent_id: str, user_token: str = None) -> Optional[AgentData]:
        """
        从 API 获取智能体信息

        Args:
            agent_id: 智能体 ID
            user_token: 用户 API token（用于认证）

        Returns:
            智能体数据对象，如果智能体不存在返回 None（历史会话场景）
        """
        api_url = f"{settings.im_api_url}/agent/{agent_id}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # 构建请求头 - 必须包含 token-key
                headers = {}
                if user_token:
                    headers["token-key"] = user_token

                logger.info(f"Fetching agent info from {api_url} with token: {user_token[:20] if user_token else 'None'}...")
                response = await client.get(api_url, headers=headers)

                # 如果是404，说明智能体不存在（可能是历史会话），优雅降级
                if response.status_code == 404:
                    logger.warning(f"Agent {agent_id} not found (404). This might be a legacy session. Skipping initialization.")
                    return None

                response.raise_for_status()
                data = response.json()

                # 检查data字段是否为空（智能体不存在的另一种情况）
                if not data or data.get('data') is None:
                    logger.warning(f"Agent {agent_id} has no data. This might be a legacy session. Skipping initialization.")
                    return None

                # 解析响应
                agent_response = AgentAPIResponse(**data)

                # 验证返回码
                if agent_response.code != 200:
                    # 如果是智能体不存在的错误码，也优雅降级
                    if agent_response.code == 404:
                        logger.warning(f"Agent {agent_id} not found (API code 404). This might be a legacy session. Skipping initialization.")
                        return None
                    raise ValueError(f"API returned error code: {agent_response.code}, message: {agent_response.message}")

                return agent_response.data

        except httpx.HTTPStatusError as e:
            # 404 错误特殊处理
            if e.response.status_code == 404:
                logger.warning(f"Agent {agent_id} not found (HTTP 404). This might be a legacy session. Skipping initialization.")
                return None
            logger.error(f"Failed to fetch agent info: {e}")
            raise RuntimeError(f"Failed to fetch agent info from API: {str(e)}")
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch agent info: {e}")
            raise RuntimeError(f"Failed to fetch agent info from API: {str(e)}")
        except Exception as e:
            logger.error(f"Error parsing agent info: {e}")
            raise RuntimeError(f"Error parsing agent info: {str(e)}")

    async def _flatten_extracted_dir(
        self,
        pod_name: str,
        extract_dir: str,
        target_dir: str
    ):
        """
        处理解压后的目录结构，自动剥离单一顶层目录

        如果解压后只有一个顶层目录，将其内容移动到目标目录；
        如果有多个顶层项（文件或目录），直接移动所有内容到目标目录。

        Args:
            pod_name: Pod 名称
            extract_dir: 解压临时目录
            target_dir: 最终目标目录
        """
        try:
            # 列出解压目录的所有内容（包括隐藏文件，排除 . 和 ..）
            list_cmd = ["sh", "-c", f"ls -A '{extract_dir}' 2>/dev/null || echo ''"]
            output = await self._exec_command(pod_name, list_cmd)
            items = [item.strip() for item in output.strip().split('\n') if item.strip()]

            if not items:
                logger.warning(f"Extract directory is empty: {extract_dir}")
                return

            logger.info(f"Found {len(items)} top-level items in extracted package")

            # 如果只有一个顶层项，检查是否为目录
            if len(items) == 1:
                item_name = items[0]
                item_path = os.path.join(extract_dir, item_name)

                # 检查是否为目录
                check_dir_cmd = ["sh", "-c", f"test -d '{item_path}' && echo 'dir' || echo 'file'"]
                result = await self._exec_command(pod_name, check_dir_cmd)

                if result.strip() == 'dir':
                    # 单一顶层目录，保持目录结构（不扁平化）
                    logger.info(f"Detected single top-level directory: {item_name}, preserving directory structure")

                    # 移动整个目录到目标目录
                    move_cmd = ["mv", item_path, target_dir]
                    await self._exec_command(pod_name, move_cmd)
                    logger.info(f"Moved directory: {item_name} -> {target_dir}")
                    return

            # 多个顶层项或单个文件，直接移动所有内容
            logger.info(f"Moving all {len(items)} items to target directory")
            move_cmd = ["sh", "-c",
                f"mv '{extract_dir}'/* '{target_dir}'/ 2>/dev/null || true; "
                f"mv '{extract_dir}'/.[!.]* '{target_dir}'/ 2>/dev/null || true"
            ]
            await self._exec_command(pod_name, move_cmd)
            logger.info(f"Moved all contents from extract directory")

        except Exception as e:
            logger.error(f"Failed to flatten directory structure: {e}")
            # 不抛出异常，让解压继续，即使扁平化失败也不影响基本功能
            logger.warning("Directory flattening failed, but extraction may still be usable")

    async def _copy_skill_directories(
        self,
        pod_name: str,
        source_dir: str,
        skill_names: List[str]
    ):
        """
        从源目录复制指定的技能目录到 /root/.claude/skills/

        支持两种技能包格式：
        1. 目录格式：skill-name/SKILL.md
        2. 文件格式：skill-name\SKILL.md (Windows路径格式的文件名)

        Args:
            pod_name: Pod 名称
            source_dir: 源目录（扁平化后的临时目录）
            skill_names: 需要安装的技能名称列表
        """
        skills_dir = "/root/.claude/skills"

        try:
            # 列出源目录的所有顶层项（包括隐藏文件，排除 . 和 ..）
            list_cmd = ["sh", "-c", f"ls -A '{source_dir}' 2>/dev/null || echo ''"]
            output = await self._exec_command(pod_name, list_cmd)
            items = [item.strip() for item in output.strip().split('\n') if item.strip()]

            if not items:
                logger.warning(f"Source directory is empty: {source_dir}")
                return

            logger.info(f"Found {len(items)} items in source directory, filtering for {len(skill_names)} configured skills")

            # 筛选并复制在 skill_names 中的项
            copied_count = 0
            skipped_count = 0

            # 检查是否有Windows路径格式的文件（如 skill-name\SKILL.md）
            windows_path_files = [item for item in items if '\\' in item and item.endswith('\\SKILL.md')]
            
            if windows_path_files:
                # 处理Windows路径格式的技能包
                logger.info(f"Detected Windows path format files: {len(windows_path_files)} skills")
                
                for file_name in windows_path_files:
                    # 提取技能名称（去掉 \SKILL.md 后缀）
                    skill_name = file_name.replace('\\SKILL.md', '')
                    
                    if skill_name in skill_names:
                        # 创建技能目录
                        target_skill_dir = os.path.join(skills_dir, skill_name)
                        await self._exec_command(pod_name, ["mkdir", "-p", target_skill_dir])
                        
                        # 复制SKILL.md文件
                        source_file = os.path.join(source_dir, file_name)
                        target_file = os.path.join(target_skill_dir, "SKILL.md")
                        
                        cp_cmd = ["cp", source_file, target_file]
                        await self._exec_command(pod_name, cp_cmd)
                        
                        logger.info(f"✓ Installed skill: '{skill_name}' -> {target_skill_dir}")
                        copied_count += 1
                    else:
                        logger.info(f"✗ Skipped item: '{file_name}' (skill '{skill_name}' not in configured skills)")
                        skipped_count += 1
            else:
                # 处理标准目录格式的技能包
                for item_name in items:
                    if item_name in skill_names:
                        source_path = os.path.join(source_dir, item_name)
                        target_path = os.path.join(skills_dir, item_name)

                        # 如果目标已存在，先删除（覆盖安装）
                        await self._exec_command(pod_name, ["rm", "-rf", target_path])

                        # 复制目录或文件
                        cp_cmd = ["cp", "-r", source_path, target_path]
                        await self._exec_command(pod_name, cp_cmd)

                        logger.info(f"✓ Installed skill: '{item_name}' -> {target_path}")
                        copied_count += 1
                    else:
                        logger.info(f"✗ Skipped item: '{item_name}' (not in configured skills)")
                        skipped_count += 1

            logger.info(f"Skill installation summary: {copied_count} installed, {skipped_count} skipped")

        except Exception as e:
            logger.error(f"Failed to copy skill directories: {e}")
            raise

    async def _install_skills_from_package(
        self,
        pod_name: str,
        file_url: str,
        skill_names: List[str]
    ):
        """
        下载并安装技能包到 /root/.claude/skills/ 目录，只安装指定的技能

        支持的压缩格式：zip, tar, tar.gz, tgz, tar.bz2, rar, 7z, gz

        解压后会自动扁平化目录结构，然后只复制配置中指定的技能目录

        Args:
            pod_name: Pod 名称
            file_url: 技能包文件 URL
            skill_names: 需要安装的技能名称列表（按目录名称精确匹配）
        """
        skills_dir = "/root/.claude/skills"

        try:
            # 1. 确保 skills 目录存在
            await self._exec_command(pod_name, ["mkdir", "-p", skills_dir])

            # 2. 创建临时目录
            temp_dir = await self.skill_parser._create_temp_directory(pod_name)

            try:
                # 3. 下载技能包
                skill_file = await self.skill_parser._download_file_to_pod(
                    pod_name, file_url, temp_dir
                )

                # 4. 创建临时解压目录和扁平化目标目录
                extract_temp_dir = os.path.join(temp_dir, "extracted")
                flatten_temp_dir = os.path.join(temp_dir, "flattened")
                await self._exec_command(pod_name, ["mkdir", "-p", extract_temp_dir])
                await self._exec_command(pod_name, ["mkdir", "-p", flatten_temp_dir])

                # 5. 根据文件类型解压到临时目录
                if skill_file.endswith('.zip'):
                    # 使用 Python 解压 ZIP 文件
                    python_script = f"""
import zipfile
with zipfile.ZipFile("{skill_file}", "r") as zip_ref:
    zip_ref.extractall("{extract_temp_dir}")
"""
                    await self._exec_command(
                        pod_name,
                        ["python3", "-c", python_script]
                    )
                elif skill_file.endswith(('.tar.gz', '.tgz')):
                    await self._exec_command(
                        pod_name,
                        ["tar", "-xzf", skill_file, "-C", extract_temp_dir]
                    )
                elif skill_file.endswith('.tar.bz2'):
                    await self._exec_command(
                        pod_name,
                        ["tar", "-xjf", skill_file, "-C", extract_temp_dir]
                    )
                elif skill_file.endswith('.tar'):
                    await self._exec_command(
                        pod_name,
                        ["tar", "-xf", skill_file, "-C", extract_temp_dir]
                    )
                elif skill_file.endswith('.rar'):
                    # 使用 unrar 解压 RAR 文件
                    await self._exec_command(
                        pod_name,
                        ["unrar", "x", "-o+", skill_file, extract_temp_dir + "/"]
                    )
                elif skill_file.endswith('.7z'):
                    # 使用 7z 解压 7z 文件
                    await self._exec_command(
                        pod_name,
                        ["7z", "x", f"-o{extract_temp_dir}", skill_file, "-y"]
                    )
                elif skill_file.endswith('.gz') and not skill_file.endswith('.tar.gz'):
                    # 单独的 .gz 文件（非 .tar.gz）
                    # gunzip 会解压到当前目录，文件名去掉 .gz
                    await self._exec_command(
                        pod_name,
                        ["sh", "-c", f"gunzip -c '{skill_file}' > '{extract_temp_dir}/{os.path.basename(skill_file)[:-3]}'"]
                    )
                else:
                    raise ValueError(f"Unsupported file format: {skill_file}")

                logger.info(f"Package extracted to temporary directory: {extract_temp_dir}")

                # 6. 扁平化目录结构（到另一个临时目录）
                await self._flatten_extracted_dir(pod_name, extract_temp_dir, flatten_temp_dir)
                logger.info(f"Directory structure flattened to: {flatten_temp_dir}")

                # 7. 只复制指定的技能目录到目标位置
                await self._copy_skill_directories(pod_name, flatten_temp_dir, skill_names)
                logger.info(f"Skills {skill_names} installed from package: {file_url}")

            finally:
                # 8. 清理临时目录
                await self.skill_parser._cleanup_temp_directory(pod_name, temp_dir)

        except Exception as e:
            logger.error(f"Failed to install skills {skill_names} from {file_url}: {e}")
            raise

    async def _create_claude_md(
        self,
        pod_name: str,
        system_prompt: str
    ):
        """
        创建 /root/workspace/CLAUDE.md 文件

        Args:
            pod_name: Pod 名称
            system_prompt: 系统提示内容（直接写入）
        """
        claude_md_path = "/root/workspace/CLAUDE.md"

        try:
            # 确保 workspace 目录存在
            await self._exec_command(pod_name, ["mkdir", "-p", "/root/workspace"])

            # 写入文件内容
            content = system_prompt.encode('utf-8')
            self.pod_file_manager.write_file(pod_name, claude_md_path, content)

            logger.info(f"Created CLAUDE.md at {claude_md_path}")

        except Exception as e:
            logger.error(f"Failed to create CLAUDE.md: {e}")
            raise

    async def _install_mcp_server(
        self,
        pod_name: str,
        mcp_server
    ):
        """
        安装和配置 MCP 服务器

        支持两种传输类型：
        1. stdio: 本地进程（使用 command + args + env）
        2. http: 远程服务（使用 url + headers）

        对于旧格式（只有 url 字段），会自动判断：
        - 如果 url 以 http:// 或 https:// 开头，视为 http 传输
        - 否则视为 stdio 传输，url 作为 command

        Args:
            pod_name: Pod 名称
            mcp_server: MCP 服务器配置
        """
        try:
            # 1. 准备服务器配置
            server_config = {}

            # 判断传输类型
            if hasattr(mcp_server, 'transport') and mcp_server.transport:
                # 新格式：明确指定传输类型
                if mcp_server.transport == 'http':
                    # HTTP 传输
                    server_config = {
                        "type": "stdio",
                        "command": "curl",  # 或使用专门的 HTTP MCP 代理
                        "args": [mcp_server.url] if mcp_server.url else [],
                        "env": mcp_server.headers or {}
                    }
                    logger.info(f"Configuring HTTP MCP server: {mcp_server.name} -> {mcp_server.url}")
                elif mcp_server.transport == 'stdio':
                    # Stdio 传输
                    server_config = {
                        "type": "stdio",
                        "command": mcp_server.command or "",
                        "args": mcp_server.args or [],
                        "env": mcp_server.env or {}
                    }
                    logger.info(f"Configuring Stdio MCP server: {mcp_server.name} -> {mcp_server.command}")
                else:
                    raise ValueError(f"Unknown transport type: {mcp_server.transport}")
            else:
                # 旧格式：自动判断（向后兼容）
                if hasattr(mcp_server, 'url') and mcp_server.url:
                    url = mcp_server.url
                    if url.startswith('http://') or url.startswith('https://'):
                        # HTTP URL
                        server_config = {
                            "type": "stdio",
                            "command": "curl",
                            "args": [url],
                            "env": {}
                        }
                        logger.info(f"Auto-detected HTTP MCP server: {mcp_server.name} -> {url}")
                    else:
                        # Stdio command
                        server_config = {
                            "type": "stdio",
                            "command": url,
                            "args": [],
                            "env": {}
                        }
                        logger.info(f"Auto-detected Stdio MCP server: {mcp_server.name} -> {url}")
                else:
                    raise ValueError("MCP server missing transport type or url field")

            # 2. 更新 Claude 配置文件
            config_path = "/root/.claude.json"

            # 读取现有配置
            try:
                config_content = self.pod_file_manager.read_file(pod_name, config_path)
                config = json.loads(config_content.decode('utf-8'))
            except:
                # 如果文件不存在或解析失败，创建新配置
                config = {"mcpServers": {}}

            # 添加 MCP 服务器配置
            if "mcpServers" not in config:
                config["mcpServers"] = {}

            config["mcpServers"][mcp_server.name] = server_config

            # 写回配置文件
            config_content = json.dumps(config, indent=2, ensure_ascii=False).encode('utf-8')
            self.pod_file_manager.write_file(pod_name, config_path, config_content)

            logger.info(f"MCP server {mcp_server.name} successfully configured in .claude.json")

        except Exception as e:
            logger.error(f"Failed to install MCP server {mcp_server.name}: {e}")
            raise

    async def _write_current_agent_info(
        self,
        pod_name: str,
        agent_id: str,
        agent_name: str = None
    ):
        """
        写入当前智能体信息到 /root/.happy/current_agent.json

        happy-cli 的 sendUsageData 会读取此文件来获取 agentId/agentName，
        用于在 usage-report 中标记当前智能体信息。

        Args:
            pod_name: Pod 名称
            agent_id: 智能体 ID
            agent_name: 智能体名称（可选）
        """
        agent_info_path = "/root/.happy/current_agent.json"

        try:
            # 确保 .happy 目录存在
            await self._exec_command(pod_name, ["mkdir", "-p", "/root/.happy"])

            # 构建智能体信息
            agent_info = {
                "agentId": str(agent_id),
                "agentName": agent_name,
                "updatedAt": datetime.now().isoformat()
            }

            # 写入 JSON 文件
            content = json.dumps(agent_info, ensure_ascii=False, indent=2).encode('utf-8')
            self.pod_file_manager.write_file(pod_name, agent_info_path, content)

            logger.info(f"Written current agent info: agentId={agent_id}, agentName={agent_name}")

        except Exception as e:
            logger.warning(f"Failed to write current agent info (non-fatal): {e}")
            # 不抛出异常，这是非关键性操作

    async def _generate_recommendations(
        self,
        pod_name: str,
        agent_data: AgentData,
        timeout: int = 30  # 使用 haiku 模型，超时时间减少到 30 秒
    ) -> List[str]:
        """
        使用 Claude Code CLI 生成个性化推荐问题

        根据智能体的配置（技能、MCP、系统提示）和用户 IM 数据生成推荐

        Args:
            pod_name: Pod 名称
            agent_data: 智能体数据
            timeout: 超时时间（秒）

        Returns:
            推荐问题列表（最多3个）
        """
        try:
            # 构建 prompt
            prompt = self._build_recommendation_prompt(agent_data)

            # 转义 prompt 中的特殊字符用于 shell
            escaped_prompt = prompt.replace("'", "'\\''")

            # 执行 Claude Code CLI
            # 使用 --print 模式获取纯文本输出，--dangerously-skip-permissions 跳过权限检查
            # 使用 --model haiku 加速生成（推荐问题是简单任务）
            # 注意：--dangerously-skip-permissions 不能在 root 用户下使用，需要切换到 void 用户
            shell_script = f"""
# 确保 void 用户存在
if ! id -u void >/dev/null 2>&1; then
    useradd -m -s /bin/bash void 2>/dev/null || true
fi

# 获取必要的环境变量
ANTHROPIC_API_KEY="${{ANTHROPIC_API_KEY}}"
ANTHROPIC_BASE_URL="${{ANTHROPIC_BASE_URL}}"
ANTHROPIC_MODEL="${{ANTHROPIC_MODEL}}"
ANTHROPIC_SMALL_FAST_MODEL="${{ANTHROPIC_SMALL_FAST_MODEL}}"

# 以 void 用户身份运行 Claude CLI，传递环境变量
# 使用 haiku 模型加速生成
su - void -c "ANTHROPIC_API_KEY='$ANTHROPIC_API_KEY' ANTHROPIC_BASE_URL='$ANTHROPIC_BASE_URL' ANTHROPIC_MODEL='$ANTHROPIC_MODEL' ANTHROPIC_SMALL_FAST_MODEL='$ANTHROPIC_SMALL_FAST_MODEL' claude --print --model haiku --dangerously-skip-permissions '{escaped_prompt}'"
"""
            command = ["sh", "-c", shell_script]

            logger.info(f"Executing Claude CLI (haiku) for recommendations in pod {pod_name}")
            result = await self._exec_command(pod_name, command, timeout=timeout)

            # 解析结果（期望格式：每行一个问题）
            if not result or not result.strip():
                logger.warning("Claude CLI returned empty result")
                return []

            lines = [line.strip() for line in result.strip().split('\n') if line.strip()]

            # 简单清理，不做严格过滤
            recommendations = []
            for line in lines:
                # 移除序号前缀（如 "1. "、"- "、"• " 等）
                import re
                cleaned = re.sub(r'^[\d]+[\.\)\-\s]+|^[\-\•\*\s]+', '', line).strip()

                # 移除可能的引号
                cleaned = cleaned.strip('"\'')

                # 基本长度检查
                if cleaned and 5 < len(cleaned) < 100:
                    recommendations.append(cleaned)
                    if len(recommendations) >= 3:
                        break

            logger.info(f"Parsed {len(recommendations)} recommendations from Claude CLI output")
            return recommendations

        except Exception as e:
            logger.error(f"Failed to generate recommendations: {e}")
            return []

    def _build_recommendation_prompt(self, agent_data: AgentData) -> str:
        """
        构建用于生成推荐问题的 prompt（精简版，确保稳定输出3条）

        Args:
            agent_data: 智能体数据

        Returns:
            完整的 prompt 字符串
        """
        # 收集智能体能力信息（精简）
        skills_info = ""
        if agent_data.skills:
            skill_names = [s.name for s in agent_data.skills[:3]]
            skills_info = f"技能: {', '.join(skill_names)}"

        # 精简的 prompt，确保稳定输出3条有效问题
        prompt = f"""为"{agent_data.agentName}"生成3个推荐问题。能力:{agent_data.description or '通用助手'} {skills_info}

规则:只输出3行,每行一个用户请求,口语化,如"帮我..."。不要序号,不要解释。

帮我写一份工作周报
我想分析这个数据的趋势
能帮我优化这段代码吗

现在输出3个问题:"""

        return prompt

    async def _exec_command(
        self,
        pod_name: str,
        command: List[str],
        timeout: int = 30
    ) -> str:
        """
        在 Pod 中执行命令

        Args:
            pod_name: Pod 名称
            command: 命令列表
            timeout: 超时时间

        Returns:
            命令输出
        """
        return await self.skill_parser._exec_command(pod_name, command, timeout)
