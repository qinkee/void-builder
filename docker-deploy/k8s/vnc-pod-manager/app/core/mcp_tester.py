"""MCP 服务器测试器 - 在 Pod 中验证 MCP 配置并获取工具列表

使用官方 MCP SDK 测试 MCP 服务器，支持 STDIO 和 SSE/Streamable HTTP 传输类型。
"""

import asyncio
import json
import logging
import time
from typing import List, Dict, Any, Optional
from kubernetes.stream import stream

from app.models.mcp import MCPServerStatus, MCPTool, MCPServerTestResult

logger = logging.getLogger(__name__)


class MCPTester:
    """
    MCP 服务器测试器

    在用户的 VNC Pod 中测试 MCP 服务器配置，验证连接并获取可用工具列表。
    使用 Node.js 和官方 @modelcontextprotocol/sdk 进行测试。
    """

    def __init__(self, k8s_client, namespace: str):
        """
        初始化 MCP 测试器

        Args:
            k8s_client: Kubernetes 客户端实例
            namespace: Kubernetes 命名空间
        """
        self.v1 = k8s_client.v1
        self.namespace = namespace

    def _shell_escape(self, s: str) -> str:
        """
        转义字符串用于 shell 命令

        使用单引号包裹，并处理字符串中的单引号
        """
        # 将字符串用单引号包裹，并将其中的单引号替换为 '\''
        return "'" + s.replace("'", "'\"'\"'") + "'"

    async def test_mcp_servers(
        self,
        pod_name: str,
        servers: List[Dict[str, Any]],
        timeout: int = 60
    ) -> List[MCPServerTestResult]:
        """
        并行测试多个 MCP 服务器

        Args:
            pod_name: Pod 名称
            servers: MCP 服务器配置列表
            timeout: 每个服务器的超时时间（秒）

        Returns:
            测试结果列表
        """
        if not servers:
            return []

        # 并行测试所有服务器
        tasks = [
            self._test_single_server(pod_name, server, timeout)
            for server in servers
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 处理结果，将异常转换为错误状态
        processed_results = []
        for i, result in enumerate(results):
            server_name = servers[i].get('name', f'server_{i}')

            if isinstance(result, Exception):
                logger.error(f"MCP test failed for {server_name}: {result}")
                processed_results.append(MCPServerTestResult(
                    name=server_name,
                    status=MCPServerStatus.ERROR,
                    tools=[],
                    error_message=str(result)
                ))
            else:
                processed_results.append(result)

        return processed_results

    async def _test_single_server(
        self,
        pod_name: str,
        server: Dict[str, Any],
        timeout: int
    ) -> MCPServerTestResult:
        """
        测试单个 MCP 服务器

        Args:
            pod_name: Pod 名称
            server: MCP 服务器配置
            timeout: 超时时间（秒）

        Returns:
            测试结果
        """
        server_name = server.get('name', 'unknown')
        transport = server.get('transport', 'stdio')

        start_time = time.time()

        try:
            if transport == 'stdio':
                result = await self._test_stdio_server(pod_name, server, timeout)
            elif transport == 'http':
                result = await self._test_http_server(pod_name, server, timeout)
            elif transport == 'sse':
                result = await self._test_sse_server(pod_name, server, timeout)
            else:
                return MCPServerTestResult(
                    name=server_name,
                    status=MCPServerStatus.ERROR,
                    tools=[],
                    error_message=f"不支持的传输类型: {transport}"
                )

            # 添加耗时信息
            latency_ms = int((time.time() - start_time) * 1000)
            result.latency_ms = latency_ms

            return result

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Failed to test MCP server {server_name}: {e}")
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=str(e),
                latency_ms=latency_ms
            )

    async def _test_stdio_server(
        self,
        pod_name: str,
        server: Dict[str, Any],
        timeout: int
    ) -> MCPServerTestResult:
        """
        测试 STDIO 类型的 MCP 服务器

        使用官方 MCP SDK 通过 StdioClientTransport 连接到 MCP 服务器

        Args:
            pod_name: Pod 名称
            server: MCP 服务器配置
            timeout: 超时时间（秒）

        Returns:
            测试结果
        """
        server_name = server.get('name', 'unknown')
        command = server.get('command', '')
        args = server.get('args', [])
        env = server.get('env', {})

        if not command:
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message="缺少 command 配置"
            )

        # 生成 Node.js 测试脚本（使用官方 MCP SDK）
        node_script = self._generate_node_test_script(command, args, env, timeout)

        # 在 Pod 中执行脚本（使用 bash -c 执行带单引号包裹的脚本）
        exec_command = [
            "bash", "-c",
            f"node -e {self._shell_escape(node_script)}"
        ]

        try:
            output = await self._exec_command(
                pod_name,
                exec_command,
                timeout=timeout + 30  # 额外时间用于进程启动和清理
            )

            # 解析输出
            return self._parse_test_output(server_name, output)

        except Exception as e:
            logger.error(f"Failed to execute MCP test script for {server_name}: {e}")
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=f"执行测试脚本失败: {str(e)}"
            )

    async def _test_http_server(
        self,
        pod_name: str,
        server: Dict[str, Any],
        timeout: int
    ) -> MCPServerTestResult:
        """
        测试 HTTP/Streamable HTTP 类型的 MCP 服务器

        使用官方 MCP SDK 通过 StreamableHTTPClientTransport 连接

        Args:
            pod_name: Pod 名称
            server: MCP 服务器配置
            timeout: 超时时间（秒）

        Returns:
            测试结果
        """
        server_name = server.get('name', 'unknown')
        url = server.get('url', '')
        headers = server.get('headers', {})

        if not url:
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message="缺少 url 配置"
            )

        # 生成 HTTP 测试脚本
        node_script = self._generate_http_test_script(url, headers, timeout)

        exec_command = [
            "bash", "-c",
            f"node -e {self._shell_escape(node_script)}"
        ]

        try:
            output = await self._exec_command(
                pod_name,
                exec_command,
                timeout=timeout + 10
            )

            return self._parse_test_output(server_name, output)

        except Exception as e:
            logger.error(f"Failed to execute HTTP MCP test for {server_name}: {e}")
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=f"HTTP 测试失败: {str(e)}"
            )

    async def _test_sse_server(
        self,
        pod_name: str,
        server: Dict[str, Any],
        timeout: int
    ) -> MCPServerTestResult:
        """
        测试 SSE (Server-Sent Events) 类型的 MCP 服务器

        Args:
            pod_name: Pod 名称
            server: MCP 服务器配置
            timeout: 超时时间（秒）

        Returns:
            测试结果
        """
        server_name = server.get('name', 'unknown')
        url = server.get('url', '')
        headers = server.get('headers', {})

        if not url:
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message="缺少 url 配置"
            )

        # 生成 SSE 测试脚本
        node_script = self._generate_sse_test_script(url, headers, timeout)

        exec_command = [
            "bash", "-c",
            f"node -e {self._shell_escape(node_script)}"
        ]

        try:
            output = await self._exec_command(
                pod_name,
                exec_command,
                timeout=timeout + 10
            )

            return self._parse_test_output(server_name, output)

        except Exception as e:
            logger.error(f"Failed to execute SSE MCP test for {server_name}: {e}")
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=f"SSE 测试失败: {str(e)}"
            )

    def _generate_node_test_script(
        self,
        command: str,
        args: List[str],
        env: Dict[str, str],
        timeout: int
    ) -> str:
        """
        生成用于测试 STDIO MCP 服务器的 Node.js 脚本

        使用官方 @modelcontextprotocol/sdk 进行测试
        使用绝对路径加载 CJS 版本以避免模块解析问题
        """
        # 转义参数以避免注入
        command_escaped = json.dumps(command)
        args_escaped = json.dumps(args)
        env_escaped = json.dumps(env)

        # MCP SDK 的绝对路径（全局安装）
        mcp_base = "/usr/local/lib/node_modules/@modelcontextprotocol/sdk/dist/cjs"
        mcp_client_path = f"{mcp_base}/client/index.js"
        mcp_stdio_path = f"{mcp_base}/client/stdio.js"

        return f'''
(async function() {{
    const command = {command_escaped};
    const args = {args_escaped};
    const envVars = {env_escaped};
    const timeoutMs = {timeout} * 1000;

    let transport = null;
    let client = null;

    // 设置超时
    const timeoutPromise = new Promise((_, reject) => {{
        setTimeout(() => reject(new Error("连接超时")), timeoutMs);
    }});

    try {{
        // 使用绝对路径加载 CJS 版本的 MCP SDK
        const {{ Client }} = require("{mcp_client_path}");
        const {{ StdioClientTransport }} = require("{mcp_stdio_path}");

        // 创建 STDIO 传输
        transport = new StdioClientTransport({{
            command,
            args,
            env: {{ ...process.env, ...envVars }},
            stderr: "pipe"
        }});

        // 创建客户端
        client = new Client({{
            name: "mcp-tester",
            version: "1.0.0"
        }}, {{
            capabilities: {{}}
        }});

        // 连接到服务器（带超时）
        await Promise.race([
            client.connect(transport),
            timeoutPromise
        ]);

        // 获取工具列表
        const toolsResult = await Promise.race([
            client.listTools(),
            timeoutPromise
        ]);

        const tools = toolsResult.tools || [];

        // 输出成功结果
        console.log(JSON.stringify({{
            status: "success",
            tools: tools.map(t => ({{
                name: t.name,
                description: t.description,
                inputSchema: t.inputSchema
            }}))
        }}));

    }} catch (err) {{
        // 输出错误结果
        console.log(JSON.stringify({{
            status: "error",
            error: err.message || String(err)
        }}));
        process.exit(1);
    }} finally {{
        // 清理资源并强制退出
        try {{
            if (client) await client.close();
        }} catch (e) {{}}
        try {{
            if (transport) await transport.close();
        }} catch (e) {{}}
        process.exit(0);
    }}
}})();
'''

    def _generate_http_test_script(
        self,
        url: str,
        headers: Dict[str, str],
        timeout: int
    ) -> str:
        """
        生成用于测试 HTTP/Streamable HTTP MCP 服务器的 Node.js 脚本
        使用绝对路径加载 CJS 版本以避免模块解析问题
        """
        url_escaped = json.dumps(url)
        headers_escaped = json.dumps(headers)

        # MCP SDK 的绝对路径（全局安装）
        mcp_base = "/usr/local/lib/node_modules/@modelcontextprotocol/sdk/dist/cjs"
        mcp_client_path = f"{mcp_base}/client/index.js"
        mcp_http_path = f"{mcp_base}/client/streamableHttp.js"

        return f'''
(async function() {{
    const url = {url_escaped};
    const customHeaders = {headers_escaped};
    const timeoutMs = {timeout} * 1000;

    let client = null;
    let transport = null;

    const timeoutPromise = new Promise((_, reject) => {{
        setTimeout(() => reject(new Error("连接超时")), timeoutMs);
    }});

    try {{
        // 使用绝对路径加载 CJS 版本的 MCP SDK
        const {{ Client }} = require("{mcp_client_path}");
        const {{ StreamableHTTPClientTransport }} = require("{mcp_http_path}");

        // 创建 HTTP 传输
        transport = new StreamableHTTPClientTransport(new URL(url), {{
            requestInit: {{
                headers: customHeaders
            }}
        }});

        // 创建客户端
        client = new Client({{
            name: "mcp-tester",
            version: "1.0.0"
        }}, {{
            capabilities: {{}}
        }});

        // 连接到服务器
        await Promise.race([
            client.connect(transport),
            timeoutPromise
        ]);

        // 获取工具列表
        const toolsResult = await Promise.race([
            client.listTools(),
            timeoutPromise
        ]);

        const tools = toolsResult.tools || [];

        console.log(JSON.stringify({{
            status: "success",
            tools: tools.map(t => ({{
                name: t.name,
                description: t.description,
                inputSchema: t.inputSchema
            }}))
        }}));

    }} catch (err) {{
        console.log(JSON.stringify({{
            status: "error",
            error: err.message || String(err)
        }}));
        process.exit(1);
    }} finally {{
        try {{
            if (client) await client.close();
            if (transport) await transport.close();
        }} catch (e) {{}}
        process.exit(0);
    }}
}})();
'''

    def _generate_sse_test_script(
        self,
        url: str,
        headers: Dict[str, str],
        timeout: int
    ) -> str:
        """
        生成用于测试 SSE MCP 服务器的 Node.js 脚本
        使用绝对路径加载 CJS 版本以避免模块解析问题
        """
        url_escaped = json.dumps(url)
        headers_escaped = json.dumps(headers)

        # MCP SDK 的绝对路径（全局安装）
        mcp_base = "/usr/local/lib/node_modules/@modelcontextprotocol/sdk/dist/cjs"
        mcp_client_path = f"{mcp_base}/client/index.js"
        mcp_sse_path = f"{mcp_base}/client/sse.js"

        return f'''
(async function() {{
    const url = {url_escaped};
    const customHeaders = {headers_escaped};
    const timeoutMs = {timeout} * 1000;

    let client = null;
    let transport = null;

    const timeoutPromise = new Promise((_, reject) => {{
        setTimeout(() => reject(new Error("连接超时")), timeoutMs);
    }});

    try {{
        // 使用绝对路径加载 CJS 版本的 MCP SDK
        const {{ Client }} = require("{mcp_client_path}");
        const {{ SSEClientTransport }} = require("{mcp_sse_path}");

        // 创建 SSE 传输
        transport = new SSEClientTransport(new URL(url), {{
            requestInit: {{
                headers: customHeaders
            }}
        }});

        // 创建客户端
        client = new Client({{
            name: "mcp-tester",
            version: "1.0.0"
        }}, {{
            capabilities: {{}}
        }});

        // 连接到服务器
        await Promise.race([
            client.connect(transport),
            timeoutPromise
        ]);

        // 获取工具列表
        const toolsResult = await Promise.race([
            client.listTools(),
            timeoutPromise
        ]);

        const tools = toolsResult.tools || [];

        console.log(JSON.stringify({{
            status: "success",
            tools: tools.map(t => ({{
                name: t.name,
                description: t.description,
                inputSchema: t.inputSchema
            }}))
        }}));

    }} catch (err) {{
        console.log(JSON.stringify({{
            status: "error",
            error: err.message || String(err)
        }}));
        process.exit(1);
    }} finally {{
        try {{
            if (client) await client.close();
            if (transport) await transport.close();
        }} catch (e) {{}}
        process.exit(0);
    }}
}})();
'''

    def _parse_test_output(
        self,
        server_name: str,
        output: str
    ) -> MCPServerTestResult:
        """
        解析测试脚本的输出

        Args:
            server_name: 服务器名称
            output: 脚本输出

        Returns:
            测试结果
        """
        try:
            # 尝试从输出中提取 JSON
            # 查找最后一个 JSON 对象（脚本可能有其他输出）
            lines = output.strip().split('\n')

            for line in reversed(lines):
                line = line.strip()
                if line.startswith('{') and line.endswith('}'):
                    try:
                        result = json.loads(line)

                        if result.get('status') == 'success':
                            tools = []
                            for tool in result.get('tools', []):
                                tools.append(MCPTool(
                                    name=tool.get('name', ''),
                                    description=tool.get('description'),
                                    inputSchema=tool.get('inputSchema')
                                ))

                            return MCPServerTestResult(
                                name=server_name,
                                status=MCPServerStatus.SUCCESS,
                                tools=tools
                            )
                        else:
                            return MCPServerTestResult(
                                name=server_name,
                                status=MCPServerStatus.ERROR,
                                tools=[],
                                error_message=result.get('error', '未知错误')
                            )
                    except json.JSONDecodeError:
                        continue

            # 没有找到有效的 JSON 输出
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=f"无法解析测试输出: {output[:500]}"
            )

        except Exception as e:
            logger.error(f"Failed to parse test output for {server_name}: {e}")
            return MCPServerTestResult(
                name=server_name,
                status=MCPServerStatus.ERROR,
                tools=[],
                error_message=f"解析输出失败: {str(e)}"
            )

    async def _exec_command(
        self,
        pod_name: str,
        command: list,
        timeout: int = 30
    ) -> str:
        """
        在 Pod 中执行命令

        Args:
            pod_name: Pod 名称
            command: 命令列表
            timeout: 超时时间（秒）

        Returns:
            命令输出
        """
        import time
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

            # stderr 中的内容可能只是警告，不一定是错误
            # 只有当没有 stdout 输出时才考虑 stderr 是错误
            stdout_content = ''.join(output)
            stderr_content = ''.join(errors)

            # 记录 stderr 用于调试
            if stderr_content:
                logger.debug(f"MCP test stderr for {pod_name}: {stderr_content[:500]}")

            if not stdout_content and stderr_content:
                raise RuntimeError(f"命令执行失败: {stderr_content}")

            return stdout_content

        except TimeoutError:
            raise
        except Exception as e:
            logger.error(f"Failed to execute command in pod {pod_name}: {e}")
            raise
