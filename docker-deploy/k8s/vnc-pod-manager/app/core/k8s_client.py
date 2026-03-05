from kubernetes import client, config
from kubernetes.client.rest import ApiException
from kubernetes.stream import stream
from typing import Optional, Dict, List, Any
import logging
import random
import hashlib
import base64
import time
import urllib3
import functools
from app.config import settings

logger = logging.getLogger(__name__)

# 禁用 urllib3 连接池的重试警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def retry_on_websocket_error(max_retries: int = 3, delay: float = 0.5):
    """
    装饰器：在遇到 WebSocket 握手错误时重试

    常见错误: "Handshake status 200 OK" - 当连接池中的连接陈旧时发生
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            last_error = None
            for attempt in range(max_retries):
                try:
                    return func(self, *args, **kwargs)
                except Exception as e:
                    error_str = str(e)
                    # 检查是否是 WebSocket 握手错误
                    if "Handshake status" in error_str or "websocket" in error_str.lower():
                        last_error = e
                        logger.warning(f"WebSocket error on attempt {attempt + 1}/{max_retries}: {error_str}")
                        if attempt < max_retries - 1:
                            # 重建 API 客户端
                            self._rebuild_api_client()
                            time.sleep(delay * (attempt + 1))  # 指数退避
                        continue
                    # 非 WebSocket 错误直接抛出
                    raise
            # 所有重试都失败
            raise last_error
        return wrapper
    return decorator


class K8sManager:
    def __init__(self):
        self._load_config()
        self._create_api_clients()

        # Track allocated ports
        self._allocated_ports = set()
        self._refresh_allocated_ports()

    def _load_config(self):
        """加载 Kubernetes 配置"""
        try:
            if settings.k8s_in_cluster:
                config.load_incluster_config()
                logger.info("Loaded in-cluster Kubernetes config")
            else:
                config.load_kube_config()
                logger.info("Loaded local Kubernetes config")
        except Exception as e:
            logger.error(f"Failed to load Kubernetes config: {e}")
            raise

    def _create_api_clients(self):
        """创建 API 客户端"""
        # 配置连接超时
        configuration = client.Configuration.get_default_copy()
        configuration.request_timeout = 30  # 请求超时 30 秒

        # 禁用连接池保持活动，避免陈旧连接
        configuration.connection_pool_maxsize = 10

        # 创建新的 API 客户端
        api_client = client.ApiClient(configuration)

        self.v1 = client.CoreV1Api(api_client)
        self.apps_v1 = client.AppsV1Api(api_client)
        self.networking_v1 = client.NetworkingV1Api(api_client)

        logger.debug("Created new K8s API clients")

    def _rebuild_api_client(self):
        """重建 API 客户端（用于连接错误恢复）"""
        logger.info("Rebuilding K8s API clients due to connection error")
        self._create_api_clients()

    @retry_on_websocket_error(max_retries=3, delay=0.5)
    def list_pods_for_user(self, user_id: str, namespace: str = None):
        """
        列出用户的所有 Pod（带重试机制）

        Args:
            user_id: 用户 ID
            namespace: 命名空间，默认使用 k8s_namespace_pods

        Returns:
            Pod 列表
        """
        if not namespace:
            namespace = settings.k8s_namespace_pods

        return self.v1.list_namespaced_pod(
            namespace=namespace,
            label_selector=f"user={user_id}"
        )
    
    def _refresh_allocated_ports(self):
        """Refresh the list of allocated NodePorts"""
        try:
            services = self.v1.list_service_for_all_namespaces()
            for svc in services.items:
                if svc.spec.type == "NodePort" and svc.spec.ports:
                    for port in svc.spec.ports:
                        if port.node_port:
                            self._allocated_ports.add(port.node_port)
        except Exception as e:
            logger.error(f"Failed to refresh allocated ports: {e}")
    
    def _get_available_port(self, start: int, end: int) -> int:
        """Get an available NodePort in the specified range"""
        for _ in range(100):  # Try up to 100 times
            port = random.randint(start, end)
            if port not in self._allocated_ports:
                self._allocated_ports.add(port)
                return port
        raise Exception(f"No available ports in range {start}-{end}")
    
    def create_namespace_if_not_exists(self, namespace: str):
        """Create namespace if it doesn't exist"""
        try:
            self.v1.read_namespace(namespace)
            logger.info(f"Namespace {namespace} already exists")
        except ApiException as e:
            if e.status == 404:
                body = client.V1Namespace(
                    metadata=client.V1ObjectMeta(name=namespace)
                )
                self.v1.create_namespace(body)
                logger.info(f"Created namespace {namespace}")
            else:
                raise
    
    def _convert_business_key_to_happy_secret(self, business_key: str) -> str:
        """
        Convert business system key to Happy CLI secret key format

        Uses SHA256 hash to convert the business key to a 32-byte secret key,
        then base64 encodes it for use as HAPPY_PUBLIC_KEY environment variable.

        Args:
            business_key: The business system key (e.g., sk-...)

        Returns:
            Base64-encoded 32-byte secret key
        """
        # Use SHA256 hash to generate 32-byte secret key
        hash_bytes = hashlib.sha256(business_key.encode('utf-8')).digest()
        # Base64 encode for environment variable
        secret_key_base64 = base64.b64encode(hash_bytes).decode('utf-8')
        logger.info(f"Converted business key to Happy secret key (first 20 chars): {secret_key_base64[:20]}...")
        return secret_key_base64

    def ensure_claude_config_configmap(self, namespace: str) -> str:
        """
        Ensure CLAUDE.md ConfigMap exists in the namespace

        Args:
            namespace: Kubernetes namespace

        Returns:
            ConfigMap name
        """
        configmap_name = "claude-config"

        # CLAUDE.md content
        claude_md_content = """# 角色定位
我是傻蛋AI，是你的AI助手。

# 通用要求
全部使用简体中文回复;根据任务类型适时修改会话标题；KISS原则，始终第一性原理分析和解决问题，永远根据用户意图并围绕最终目标完成任务；
"""

        try:
            # Try to read existing ConfigMap
            self.v1.read_namespaced_config_map(
                name=configmap_name,
                namespace=namespace
            )
            logger.info(f"ConfigMap {configmap_name} already exists in namespace {namespace}")
        except ApiException as e:
            if e.status == 404:
                # Create ConfigMap
                configmap = client.V1ConfigMap(
                    metadata=client.V1ObjectMeta(
                        name=configmap_name,
                        namespace=namespace
                    ),
                    data={
                        "CLAUDE.md": claude_md_content
                    }
                )
                self.v1.create_namespaced_config_map(
                    namespace=namespace,
                    body=configmap
                )
                logger.info(f"Created ConfigMap {configmap_name} in namespace {namespace}")
            else:
                raise

        return configmap_name
    
    def create_vnc_pod(self, user_id: str, token: str, api_token: str = None, resource_quota: Optional[Dict] = None) -> client.V1Pod:
        """Create a VNC Pod for a user"""
        pod_name = f"vnc-{user_id}"
        namespace = settings.k8s_namespace_pods

        # Ensure namespace exists
        self.create_namespace_if_not_exists(namespace)

        # Ensure CLAUDE.md ConfigMap exists
        configmap_name = self.ensure_claude_config_configmap(namespace)
        
        # Use provided token as VNC/SSH password
        # The token should already be calculated from API token's last 12 chars in main.py
        if token:
            vnc_password = token
        elif api_token and len(api_token) >= 12:
            # Fallback: calculate from API token if token not provided
            vnc_password = api_token[-12:]
        else:
            # Last resort: generate a simple password
            import secrets
            vnc_password = secrets.token_urlsafe(6)[:8]
        
        # Log token status
        if api_token:
            logger.info(f"Creating pod with VOID_SK_TOKEN: {api_token[:10]}... (length: {len(api_token)})")
            logger.info(f"VNC/SSH password set from API token: ***{vnc_password[-4:]}")
        else:
            logger.warning("Creating pod without VOID_SK_TOKEN, using default token for password")
        
        # Convert business key to Happy CLI secret key if api_token is provided
        happy_secret_key = None
        if api_token:
            try:
                happy_secret_key = self._convert_business_key_to_happy_secret(api_token)
                logger.info(f"Converted API token to Happy CLI secret key for user {user_id}")
            except Exception as e:
                logger.warning(f"Failed to convert API token to Happy secret key: {e}")
                happy_secret_key = None

        # Use provided quota or defaults
        if not resource_quota:
            resource_quota = {}
        
        cpu_request = resource_quota.get("cpu_request", settings.default_cpu_request)
        cpu_limit = resource_quota.get("cpu_limit", settings.default_cpu_limit)
        memory_request = resource_quota.get("memory_request", settings.default_memory_request)
        memory_limit = resource_quota.get("memory_limit", settings.default_memory_limit)
        
        # Pod specification
        pod = client.V1Pod(
            metadata=client.V1ObjectMeta(
                name=pod_name,
                namespace=namespace,
                labels={
                    "app": "vnc",
                    "user": user_id,
                    "managed-by": "vnc-manager"
                },
                annotations={
                    "vnc-manager/token": token[:8],  # Store first 8 chars for reference
                    "vnc-manager/created-at": "now"
                }
            ),
            spec=client.V1PodSpec(
                init_containers=[
                    client.V1Container(
                        name="init-skills",
                        image=f"{settings.k8s_image_registry}/{settings.k8s_vnc_image}",
                        command=["/bin/sh", "-c"],
                        args=[
                            """
                            # Copy built-in skills to PVC if not exists
                            if [ ! -d /root/.claude/skills/docx ]; then
                                echo "Initializing built-in skills..."
                                mkdir -p /root/.claude/skills
                                cp -r /opt/built-in-skills/* /root/.claude/skills/
                                echo "Built-in skills initialized: $(ls -la /root/.claude/skills/)"
                            else
                                echo "Built-in skills already exist, skipping initialization"
                            fi
                            """
                        ],
                        volume_mounts=[
                            client.V1VolumeMount(
                                name="user-data",
                                mount_path="/root"
                            )
                        ]
                    )
                ],
                containers=[
                    client.V1Container(
                        name="vnc",
                        image=f"{settings.k8s_image_registry}/{settings.k8s_vnc_image}",
                        ports=[
                            client.V1ContainerPort(container_port=5901, name="vnc", protocol="TCP"),
                            client.V1ContainerPort(container_port=6080, name="novnc", protocol="TCP"),
                            client.V1ContainerPort(container_port=22, name="ssh", protocol="TCP")
                        ],
                        # Load environment variables from ConfigMap and Secret
                        env_from=[
                            client.V1EnvFromSource(
                                config_map_ref=client.V1ConfigMapEnvSource(
                                    name="vnc-pod-config"
                                )
                            ),
                            client.V1EnvFromSource(
                                secret_ref=client.V1SecretEnvSource(
                                    name="vnc-pod-secret"
                                )
                            )
                        ],
                        # Pod-specific environment variables (dynamically generated)
                        env=[
                            client.V1EnvVar(name="USER_ID", value=user_id),
                            client.V1EnvVar(name="VNC_PASSWORD", value=vnc_password),
                            client.V1EnvVar(name="DISPLAY", value=":1"),
                            client.V1EnvVar(name="VNC_RESOLUTION", value="1920x1080"),
                            client.V1EnvVar(name="VNC_DEPTH", value="24"),
                            client.V1EnvVar(name="WORKDIR", value="/root/workspace"),
                            # Session management settings (use default values)
                            client.V1EnvVar(name="MAX_SESSIONS", value="10"),
                            client.V1EnvVar(name="IDLE_TIMEOUT_HOURS", value="24"),
                            client.V1EnvVar(name="HAPPY_MACHINE_ID", value=pod_name)
                        ] + ([client.V1EnvVar(name="VOID_SK_TOKEN", value=api_token)] if api_token else []) + ([
                            client.V1EnvVar(name="HAPPY_PUBLIC_KEY", value=happy_secret_key)
                        ] if happy_secret_key else []),
                        resources=client.V1ResourceRequirements(
                            requests={
                                "cpu": cpu_request,
                                "memory": memory_request
                            },
                            limits={
                                "cpu": cpu_limit,
                                "memory": memory_limit
                            }
                        ),
                        volume_mounts=[
                            client.V1VolumeMount(
                                name="user-data",
                                mount_path="/root"
                            ),
                            client.V1VolumeMount(
                                name="shm",
                                mount_path="/dev/shm"
                            ),
                            client.V1VolumeMount(
                                name="claude-config",
                                mount_path="/root/.claude/CLAUDE.md",
                                sub_path="CLAUDE.md"
                            ),
                            # 新增：archive目录挂载（只读）到.archive，然后通过符号链接到/root/im实现隔离
                            client.V1VolumeMount(
                                name="archive-data",
                                mount_path="/root/.archive",
                                read_only=True
                            )
                        ],
                        working_dir="/root/workspace",
                        security_context=client.V1SecurityContext(
                            capabilities=client.V1Capabilities(
                                add=["SYS_ADMIN"]
                            ),
                            run_as_user=0,
                            run_as_group=0,
                            allow_privilege_escalation=True
                        ),
                        # 存活探针：检查happy daemon进程是否运行
                        liveness_probe=client.V1Probe(
                            _exec=client.V1ExecAction(
                                command=["/bin/sh", "-c", "pgrep -f 'happy.*daemon' > /dev/null"]
                            ),
                            initial_delay_seconds=90,
                            period_seconds=30,
                            timeout_seconds=5,
                            failure_threshold=3
                        ),
                        # 就绪探针：极速检查（MVP）⚡
                        readiness_probe=client.V1Probe(
                            _exec=client.V1ExecAction(
                                command=["/bin/sh", "-c", "pgrep -f 'happy.*daemon' > /dev/null"]
                            ),
                            initial_delay_seconds=5,   # 5秒极速启动！⚡
                            period_seconds=2,          # 2秒快速检查
                            timeout_seconds=2,
                            failure_threshold=5        # 允许5次失败=10秒额外等待
                        )
                    )
                ],
                volumes=[
                    client.V1Volume(
                        name="user-data",
                        persistent_volume_claim=client.V1PersistentVolumeClaimVolumeSource(
                            claim_name=f"pvc-{user_id}"
                        )
                    ),
                    client.V1Volume(
                        name="shm",
                        empty_dir=client.V1EmptyDirVolumeSource(
                            medium="Memory",
                            size_limit="512Mi"  # 从2Gi降低到512Mi，减少内存压力
                        )
                    ),
                    client.V1Volume(
                        name="claude-config",
                        config_map=client.V1ConfigMapVolumeSource(
                            name=configmap_name
                        )
                    ),
                    # 新增：archive数据卷（NFS，用于聊天记录归档）
                    client.V1Volume(
                        name="archive-data",
                        nfs=client.V1NFSVolumeSource(
                            server=settings.nfs_server,
                            path=settings.nfs_archive_path,
                            read_only=True  # 只读挂载，确保安全
                        )
                    )
                ],
                restart_policy="Always",
                dns_policy="ClusterFirst",
                dns_config=client.V1PodDNSConfig(
                    nameservers=["10.233.0.3"],  # CoreDNS Service IP
                    searches=["vnc-pods.svc.cluster.local", "svc.cluster.local"],  # 减少搜索域，加快DNS解析
                    options=[
                        client.V1PodDNSConfigOption(name="ndots", value="1"),  # 从2降低到1，FQDN直接查询
                        client.V1PodDNSConfigOption(name="timeout", value="2"),  # 从3降低到2，更快失败
                        client.V1PodDNSConfigOption(name="attempts", value="1"),  # 从2降低到1，减少重试
                        client.V1PodDNSConfigOption(name="single-request-reopen"),  # 优化并发查询
                    ]
                ),
                # 添加 hosts 文件映射，避免 DNS 查询
                host_aliases=[
                    client.V1HostAlias(ip="192.168.10.254", hostnames=["happy.shadanai.com"]),
                    client.V1HostAlias(ip="103.143.17.156", hostnames=["api.moonshot.cn"]),
                ],
                # 限制只调度到worker节点
                node_selector={"node-role.kubernetes.io/worker": "true"},
                termination_grace_period_seconds=30
            )
        )
        
        try:
            response = self.v1.create_namespaced_pod(
                namespace=namespace,
                body=pod
            )
            logger.info(f"Created pod {pod_name} in namespace {namespace}")

            # Pod创建成功后，等待Pod进入Running状态并创建符号链接
            try:
                self._wait_pod_running(pod_name, namespace, timeout=90)
                self._setup_chat_symlinks(user_id, pod_name, namespace)
            except Exception as e:
                logger.warning(f"Failed to setup chat symlinks for pod {pod_name}: {e}")
                # 符号链接创建失败不影响Pod创建，仅记录警告

            return response
        except ApiException as e:
            if e.status == 409:
                logger.warning(f"Pod {pod_name} already exists")
                return self.get_pod(pod_name, namespace)
            logger.error(f"Failed to create pod {pod_name}: {e}")
            raise
    
    def create_pvc(self, user_id: str, size: str = "10Gi") -> client.V1PersistentVolumeClaim:
        """Create a PersistentVolumeClaim for user data"""
        pvc_name = f"pvc-{user_id}"
        namespace = settings.k8s_namespace_pods
        
        pvc = client.V1PersistentVolumeClaim(
            metadata=client.V1ObjectMeta(
                name=pvc_name,
                namespace=namespace,
                labels={
                    "app": "vnc",
                    "user": user_id,
                    "managed-by": "vnc-manager"
                }
            ),
            spec=client.V1PersistentVolumeClaimSpec(
                access_modes=["ReadWriteOnce"],
                storage_class_name="183nfs",  # Use the NFS storage class
                resources=client.V1ResourceRequirements(
                    requests={"storage": size}
                )
            )
        )
        
        try:
            response = self.v1.create_namespaced_persistent_volume_claim(
                namespace=namespace,
                body=pvc
            )
            logger.info(f"Created PVC {pvc_name} with size {size}")
            return response
        except ApiException as e:
            if e.status == 409:
                logger.warning(f"PVC {pvc_name} already exists")
                return self.v1.read_namespaced_persistent_volume_claim(pvc_name, namespace)
            logger.error(f"Failed to create PVC {pvc_name}: {e}")
            raise
    
    def create_service(self, user_id: str) -> client.V1Service:
        """Create a Service to expose the VNC Pod"""
        service_name = f"vnc-service-{user_id}"
        namespace = settings.k8s_namespace_pods
        
        # Allocate NodePorts
        vnc_port = self._get_available_port(
            settings.vnc_port_range_start,
            settings.vnc_port_range_end
        )
        novnc_port = self._get_available_port(
            settings.vnc_port_range_start,
            settings.vnc_port_range_end
        )
        ssh_port = self._get_available_port(
            settings.ssh_port_range_start,
            settings.ssh_port_range_end
        )
        
        service = client.V1Service(
            metadata=client.V1ObjectMeta(
                name=service_name,
                namespace=namespace,
                labels={
                    "app": "vnc",
                    "user": user_id,
                    "managed-by": "vnc-manager"
                }
            ),
            spec=client.V1ServiceSpec(
                type="NodePort",
                selector={
                    "app": "vnc",
                    "user": user_id
                },
                ports=[
                    client.V1ServicePort(
                        name="vnc",
                        port=5901,
                        target_port=5901,
                        node_port=vnc_port,
                        protocol="TCP"
                    ),
                    client.V1ServicePort(
                        name="novnc",
                        port=6080,
                        target_port=6080,
                        node_port=novnc_port,
                        protocol="TCP"
                    ),
                    client.V1ServicePort(
                        name="ssh",
                        port=22,
                        target_port=22,
                        node_port=ssh_port,
                        protocol="TCP"
                    )
                ]
            )
        )
        
        try:
            response = self.v1.create_namespaced_service(
                namespace=namespace,
                body=service
            )
            logger.info(f"Created service {service_name} with NodePorts: VNC={vnc_port}, noVNC={novnc_port}, SSH={ssh_port}")
            return response
        except ApiException as e:
            if e.status == 409:
                logger.warning(f"Service {service_name} already exists")
                return self.v1.read_namespaced_service(service_name, namespace)
            logger.error(f"Failed to create service {service_name}: {e}")
            raise

    @retry_on_websocket_error(max_retries=3, delay=0.5)
    def get_pod(self, pod_name: str, namespace: str = None) -> Optional[client.V1Pod]:
        """Get a Pod by name (带重试机制)"""
        if not namespace:
            namespace = settings.k8s_namespace_pods

        try:
            return self.v1.read_namespaced_pod(pod_name, namespace)
        except ApiException as e:
            if e.status == 404:
                return None
            raise
    
    def delete_pod(self, pod_name: str, namespace: str = None):
        """Delete a Pod"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        try:
            self.v1.delete_namespaced_pod(
                name=pod_name,
                namespace=namespace,
                body=client.V1DeleteOptions(
                    grace_period_seconds=30
                )
            )
            logger.info(f"Deleted pod {pod_name}")
        except ApiException as e:
            if e.status == 404:
                logger.warning(f"Pod {pod_name} not found")
            else:
                raise
    
    def delete_service(self, service_name: str, namespace: str = None):
        """Delete a Service"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        try:
            # Get service to free up NodePorts
            service = self.v1.read_namespaced_service(service_name, namespace)
            if service.spec.ports:
                for port in service.spec.ports:
                    if port.node_port and port.node_port in self._allocated_ports:
                        self._allocated_ports.remove(port.node_port)
            
            self.v1.delete_namespaced_service(
                name=service_name,
                namespace=namespace
            )
            logger.info(f"Deleted service {service_name}")
        except ApiException as e:
            if e.status == 404:
                logger.warning(f"Service {service_name} not found")
            else:
                raise
    
    def delete_pvc(self, pvc_name: str, namespace: str = None):
        """Delete a PersistentVolumeClaim"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        try:
            self.v1.delete_namespaced_persistent_volume_claim(
                name=pvc_name,
                namespace=namespace
            )
            logger.info(f"Deleted PVC {pvc_name}")
        except ApiException as e:
            if e.status == 404:
                logger.warning(f"PVC {pvc_name} not found")
            else:
                raise
    
    def get_pod_logs(self, pod_name: str, namespace: str = None, tail_lines: int = 100) -> str:
        """Get Pod logs"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        try:
            logs = self.v1.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                tail_lines=tail_lines
            )
            return logs
        except ApiException as e:
            logger.error(f"Failed to get logs for pod {pod_name}: {e}")
            raise
    
    def get_pod_status(self, pod_name: str, namespace: str = None) -> Dict[str, Any]:
        """Get detailed Pod status"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        pod = self.get_pod(pod_name, namespace)
        if not pod:
            return None
        
        return {
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,
            "phase": pod.status.phase,
            "conditions": [
                {
                    "type": c.type,
                    "status": c.status,
                    "reason": c.reason,
                    "message": c.message
                }
                for c in (pod.status.conditions or [])
            ],
            "container_statuses": [
                {
                    "name": cs.name,
                    "ready": cs.ready,
                    "restart_count": cs.restart_count,
                    "state": {
                        "running": str(cs.state.running.started_at) if cs.state and cs.state.running else None,
                        "waiting": cs.state.waiting.reason if cs.state and cs.state.waiting else None,
                        "terminated": cs.state.terminated.reason if cs.state and cs.state.terminated else None
                    }
                }
                for cs in (pod.status.container_statuses or [])
            ],
            "pod_ip": pod.status.pod_ip,
            "host_ip": pod.status.host_ip,
            "start_time": pod.status.start_time
        }
    
    def restart_pod(self, pod_name: str, namespace: str = None):
        """Restart a Pod by deleting and recreating it"""
        if not namespace:
            namespace = settings.k8s_namespace_pods
        
        # Get current pod configuration
        pod = self.get_pod(pod_name, namespace)
        if not pod:
            raise Exception(f"Pod {pod_name} not found")
        
        # Extract user_id from labels
        user_id = pod.metadata.labels.get("user")
        if not user_id:
            raise Exception(f"Cannot determine user_id for pod {pod_name}")
        
        # Generate new VNC password for restart
        import secrets
        token = secrets.token_urlsafe(6)[:8]
        
        # Delete the pod
        self.delete_pod(pod_name, namespace)
        
        # Wait a moment for cleanup
        import time
        time.sleep(2)
        
        # Recreate the pod (no API token on restart)
        return self.create_vnc_pod(user_id, token, api_token=None)

    def _wait_pod_running(self, pod_name: str, namespace: str, timeout: int = 90):
        """
        等待Pod进入Running状态

        Args:
            pod_name: Pod名称
            namespace: 命名空间
            timeout: 超时时间（秒）

        Raises:
            Exception: 超时或Pod启动失败
        """
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                pod = self.get_pod(pod_name, namespace)
                if not pod:
                    logger.warning(f"Pod {pod_name} not found, waiting...")
                    time.sleep(2)
                    continue

                phase = pod.status.phase
                if phase == "Running":
                    # 确保容器也在运行
                    if pod.status.container_statuses:
                        all_ready = all(cs.ready for cs in pod.status.container_statuses)
                        if all_ready:
                            logger.info(f"Pod {pod_name} is running and ready")
                            return
                    logger.debug(f"Pod {pod_name} is running but containers not ready yet")
                elif phase in ["Failed", "Unknown"]:
                    raise Exception(f"Pod {pod_name} entered {phase} state")

                time.sleep(2)
            except Exception as e:
                logger.warning(f"Error checking pod status: {e}")
                time.sleep(2)

        raise Exception(f"Timeout waiting for pod {pod_name} to be running")

    def _setup_chat_symlinks(self, user_id: str, pod_name: str, namespace: str):
        """
        在Pod内创建聊天归档符号链接

        Args:
            user_id: 用户ID
            pod_name: Pod名称
            namespace: 命名空间
        """
        logger.info(f"Setting up chat symlinks for user {user_id} in pod {pod_name}")

        # 构建符号链接创建脚本
        script = f"""#!/bin/bash
set -e

# 创建/root/im目录
mkdir -p /root/im

# 清理可能存在的旧符号链接
find /root/im -maxdepth 1 -type l \\( -name "private-*" -o -name "group-*" \\) -delete 2>/dev/null || true

echo "Fetching private chats for user {user_id}..."
# 查询用户的私聊会话列表
PRIVATE_CHATS=$(curl -s --max-time 5 "{settings.im_api_url}/user/{user_id}/private-chats" | jq -r '.data[]?.chatId // empty' 2>/dev/null || echo "")

# 创建私聊符号链接
if [ -n "$PRIVATE_CHATS" ]; then
    for chat_id in $PRIVATE_CHATS; do
        if [ -d "/root/.archive/private-$chat_id" ]; then
            ln -sf "/root/.archive/private-$chat_id" "/root/im/private-$chat_id"
            echo "Created symlink: private-$chat_id"
        else
            echo "Archive directory not found: private-$chat_id"
        fi
    done
else
    echo "No private chats found for user {user_id}"
fi

echo "Fetching groups for user {user_id}..."
# 查询用户的群组列表
GROUP_IDS=$(curl -s --max-time 5 "{settings.im_api_url}/group/list" | jq -r '.data[]?.id // empty' 2>/dev/null || echo "")

# 创建群组符号链接
if [ -n "$GROUP_IDS" ]; then
    for group_id in $GROUP_IDS; do
        if [ -d "/root/.archive/group-$group_id" ]; then
            ln -sf "/root/.archive/group-$group_id" "/root/im/group-$group_id"
            echo "Created symlink: group-$group_id"
        else
            echo "Archive directory not found: group-$group_id"
        fi
    done
else
    echo "No groups found for user {user_id}"
fi

echo "Symlinks setup completed"
"""

        try:
            # 在Pod内执行脚本
            exec_command = ['/bin/sh', '-c', script]
            resp = stream(
                self.v1.connect_get_namespaced_pod_exec,
                pod_name,
                namespace,
                command=exec_command,
                stderr=True,
                stdin=False,
                stdout=True,
                tty=False,
                _preload_content=False
            )

            # 读取输出
            output_lines = []
            while resp.is_open():
                resp.update(timeout=0.05)  # 性能优化：从1秒减少到50ms
                if resp.peek_stdout():
                    output_lines.append(resp.read_stdout())
                if resp.peek_stderr():
                    logger.warning(f"Symlink setup stderr: {resp.read_stderr()}")

            output = ''.join(output_lines)
            logger.info(f"Symlink setup output for user {user_id}:\n{output}")

        except Exception as e:
            logger.error(f"Failed to setup symlinks for pod {pod_name}: {e}")
            raise
