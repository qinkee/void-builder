from fastapi import FastAPI, HTTPException, Depends, Header, BackgroundTasks, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Optional, Dict, Any
import logging
import json
import uvicorn
from contextlib import asynccontextmanager

from app.config import settings
from app.core.k8s_client import K8sManager
from app.core.k8s_ingress import K8sIngressManager
from app.core.k8s_tcp_proxy import K8sTCPProxyManager
from app.core.redis_lock import RedisLock, RedisConnectionPool
from app.core.token_manager import TokenManager
from app.core.pod_file_manager import PodFileManager
from app.core.office_manager import OnlyOfficeManager
from app.core.skill_parser import SkillParser
from app.core.task_manager import TaskManager
from app.utils.office_token import OfficeTokenManager
from app.api.v1 import pods, health, monitor, files, office, chats, skills, agents, mcp

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global instances
k8s_manager = None
ingress_manager = None
tcp_proxy_manager = None
redis_client = None
token_manager = None
pod_file_manager = None
office_manager = None
office_token_manager = None
skill_parser = None
task_manager = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    global k8s_manager, ingress_manager, tcp_proxy_manager, redis_client, token_manager
    global pod_file_manager, office_manager, office_token_manager, skill_parser, task_manager

    # Startup
    logger.info("Starting VNC Pod Manager API")

    # Initialize K8s client
    k8s_manager = K8sManager()
    ingress_manager = K8sIngressManager(k8s_manager)
    tcp_proxy_manager = K8sTCPProxyManager(k8s_manager)

    # Initialize Redis client
    redis_client = RedisConnectionPool.get_client(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=settings.redis_password
    )

    # Initialize Token Manager
    token_manager = TokenManager(redis_client=redis_client)

    # Initialize File Manager
    pod_file_manager = PodFileManager(
        k8s_client=k8s_manager,
        namespace=settings.k8s_namespace_pods
    )

    # Initialize OnlyOffice Token Manager
    office_token_manager = OfficeTokenManager(
        secret_key=settings.jwt_secret_key
    )

    # Initialize OnlyOffice Manager
    office_manager = OnlyOfficeManager(
        onlyoffice_url=settings.onlyoffice_url,
        api_base_url=settings.api_base_url,
        token_manager=office_token_manager
    )

    # Initialize Skill Parser
    skill_parser = SkillParser(
        k8s_client=k8s_manager,
        namespace=settings.k8s_namespace_pods
    )

    # Initialize Task Manager
    task_manager = TaskManager(
        redis_client=redis_client,
        task_ttl=86400  # 24 hours
    )

    # Ensure namespaces exist
    k8s_manager.create_namespace_if_not_exists(settings.k8s_namespace_pods)

    logger.info("File, OnlyOffice, Skill Parser, and Task Manager initialized")
    logger.info("VNC Pod Manager API started successfully")

    yield

    # Shutdown
    logger.info("Shutting down VNC Pod Manager API")
    if redis_client:
        redis_client.close()

# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Kubernetes VNC Pod Dynamic Management System",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "*",  # Allow all origins for development
        "http://localhost:*",
        "http://127.0.0.1:*", 
        "file://*",  # Allow file:// protocol for local HTML files
        "null"  # Allow null origin for local HTML files
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=[
        "*",
        "Accept",
        "Accept-Language",
        "Content-Language",
        "Content-Type",
        "Authorization",
        "X-Requested-With",
        "Origin",
        "X-CSRFToken"
    ],
    expose_headers=["*"]
)

# Add middleware to handle preflight OPTIONS requests
@app.middleware("http")
async def cors_handler(request: Request, call_next):
    """Handle CORS preflight requests"""
    if request.method == "OPTIONS":
        return Response(
            status_code=200,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD",
                "Access-Control-Allow-Headers": "*",
                "Access-Control-Max-Age": "86400"
            }
        )
    
    response = await call_next(request)
    
    # Add CORS headers to all responses
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
    response.headers["Access-Control-Allow-Headers"] = "*"
    
    return response

# Dependency to get authenticated user from token
async def get_current_user(authorization: str = Header(None)):
    """Extract and validate user from Authorization header"""
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header missing")
    
    # Support both "Bearer token" and direct token
    token = authorization
    if authorization.startswith("Bearer "):
        token = authorization[7:]
    
    # Check if token is blacklisted
    if token_manager.is_blacklisted(token):
        raise HTTPException(status_code=401, detail="Token has been revoked")
    
    # Validate token
    user_info = token_manager.validate_token(token)
    if not user_info:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    return user_info

# API Routes
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "endpoints": {
            "health": "/health",
            "ready": "/ready",
            "metrics": "/metrics",
            "api_docs": "/docs",
            "pods": "/api/v1/pods"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}

@app.get("/ready")
async def readiness_check():
    """Readiness check endpoint"""
    try:
        # Check Redis connection
        redis_client.ping()

        # Check K8s API access (使用简单的 API 调用，避免 WebSocket)
        # 使用 read_namespace 而不是 list_namespace，更轻量级
        k8s_manager.v1.read_namespace(settings.k8s_namespace_system)

        return {"status": "ready"}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        raise HTTPException(status_code=503, detail="Service not ready")

@app.post("/api/v1/pods")
async def create_pod(
    background_tasks: BackgroundTasks,
    user_info: dict = Depends(get_current_user),
    resource_quota: Optional[Dict[str, str]] = None
):
    """
    Create a VNC Pod for the authenticated user
    
    - **Authorization**: Required (Bearer token or direct token)
    - **resource_quota**: Optional resource limits override
    """
    user_id = user_info["user_id"]
    # VNC password will be set from API token in k8s_client.create_vnc_pod
    # But we need to know what it will be for returning to the user
    vnc_password = None  # Will be determined after we get the API token
    
    try:
        # Check if pod already exists
        existing_pod = k8s_manager.get_pod(f"vnc-{user_id}")
        if existing_pod and existing_pod.status.phase in ["Running", "Pending"]:
            # 性能优化：优先使用 Redis 缓存的 access_info，避免 K8s API 调用
            cached_pod_info = redis_client.get(f"pod:{user_id}")
            if cached_pod_info:
                pod_data = json.loads(cached_pod_info)
                cached_access_info = pod_data.get("access_info")
                if cached_access_info:
                    # 直接使用缓存的 access_info（节省 ~0.3s K8s API 调用）
                    return {
                        "status": "exists",
                        "message": "Pod already exists and is running",
                        "pod_name": f"vnc-{user_id}",
                        "access_info": cached_access_info
                    }

            # 缓存未命中，回退到 K8s API 查询
            access_info = ingress_manager.get_pod_access_info(user_id, settings.vnc_domain, None)
            return {
                "status": "exists",
                "message": "Pod already exists and is running",
                "pod_name": f"vnc-{user_id}",
                "access_info": access_info
            }
        
        # Use distributed lock to prevent concurrent creation
        lock = RedisLock(redis_client, f"create_pod_{user_id}", timeout=30)
        
        with lock.acquire_context():
            # Double-check after acquiring lock
            existing_pod = k8s_manager.get_pod(f"vnc-{user_id}")
            if existing_pod and existing_pod.status.phase in ["Running", "Pending"]:
                # 性能优化：优先使用 Redis 缓存的 access_info
                cached_pod_info = redis_client.get(f"pod:{user_id}")
                if cached_pod_info:
                    pod_data = json.loads(cached_pod_info)
                    cached_access_info = pod_data.get("access_info")
                    if cached_access_info:
                        return {
                            "status": "exists",
                            "message": "Pod already exists",
                            "pod_name": f"vnc-{user_id}",
                            "access_info": cached_access_info
                        }

                # 缓存未命中，回退到 K8s API 查询
                access_info = ingress_manager.get_pod_access_info(user_id, settings.vnc_domain, None)
                return {
                    "status": "exists",
                    "message": "Pod already exists",
                    "pod_name": f"vnc-{user_id}",
                    "access_info": access_info
                }
            
            # Extract resource quota from token or use provided
            if not resource_quota:
                resource_quota = user_info.get("resource_quota", {})
            
            # Create PVC for user data
            pvc = k8s_manager.create_pvc(
                user_id=user_id,
                size=resource_quota.get("storage", settings.default_storage_size)
            )
            
            # Get the actual user token from database using user_info
            # user_info contains db_user_id which is the actual integer ID in database
            from app.core.database import get_db_manager
            db_manager = get_db_manager()
            
            # Get user's actual token from database
            db_user_id = user_info.get("db_user_id")
            if db_user_id:
                api_token = db_manager.get_user_token_by_id(db_user_id)
                if api_token:
                    logger.info(f"Retrieved user token from database for user ID: {db_user_id}")
                    logger.info(f"Token length: {len(api_token)}, starts with: {api_token[:10]}...")
                else:
                    logger.warning(f"Could not retrieve token from database for user ID: {db_user_id}")
                    api_token = None
            else:
                logger.warning("No db_user_id found in user_info")
                logger.warning(f"user_info keys: {user_info.keys()}")
                api_token = None
            
            # Calculate VNC password from API token (last 12 characters)
            if api_token and len(api_token) >= 12:
                vnc_password = api_token[-12:]
                logger.info(f"VNC/SSH password will be last 12 chars of API token: ***{vnc_password[-4:]}")
            else:
                # Fallback to generated password
                import secrets
                vnc_password = secrets.token_urlsafe(6)[:8]
                logger.warning(f"No API token or too short, using generated password")
            
            # Create the VNC Pod with VNC password and API token
            pod = k8s_manager.create_vnc_pod(
                user_id=user_id,
                token=vnc_password,  # Pass the calculated password
                api_token=api_token,  # Pass API token for void (from database)
                resource_quota=resource_quota
            )
            
            # Create ClusterIP Service
            service = ingress_manager.create_pod_service(user_id)
            
            # Create Ingress for web access
            ingress = ingress_manager.create_pod_ingress(
                user_id=user_id,
                domain=settings.vnc_domain
            )
            
            # Add SSH proxy configuration
            ssh_info = tcp_proxy_manager.add_ssh_proxy(user_id)
            
            # Get access information with password for auto-login
            access_info = ingress_manager.get_pod_access_info(user_id, settings.vnc_domain, vnc_password)
            # Add SSH info to access_info
            access_info["ssh"] = ssh_info
            
            # Store pod info in Redis
            pod_info = {
                "pod_name": pod.metadata.name,
                "user_id": user_id,
                "created_at": pod.metadata.creation_timestamp.isoformat() if pod.metadata.creation_timestamp else None,
                "service_name": service.metadata.name,
                "ingress_name": ingress.metadata.name,
                "access_info": access_info,
                "vnc_password": vnc_password  # Include VNC password in cache
            }
            redis_client.setex(
                f"pod:{user_id}",
                86400,  # Cache for 24 hours
                json.dumps(pod_info)
            )
            
            logger.info(f"Successfully created pod for user {user_id}")
            
            return {
                "status": "created",
                "message": "Pod created successfully",
                "pod_name": pod.metadata.name,
                "access_info": access_info,
                "vnc_password": vnc_password  # Return VNC password to user
            }
            
    except Exception as e:
        logger.error(f"Failed to create pod for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/pods/{pod_name}/stop")
async def stop_pod(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    Stop a VNC Pod (keeps PVC for data persistence)
    
    - **pod_name**: Name of the pod to stop
    - **Authorization**: Required
    
    This endpoint stops the pod but preserves the PVC, allowing data to be retained.
    The pod can be recreated later and will use the same PVC.
    """
    user_id = user_info["user_id"]
    
    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to stop this pod")
    
    try:
        # Use distributed lock (90 seconds to account for pod termination wait)
        lock = RedisLock(redis_client, f"stop_pod_{user_id}", timeout=90)
        
        with lock.acquire_context():
            # Delete Ingress
            ingress_manager.delete_pod_ingress(user_id)
            
            # Delete Service
            k8s_manager.delete_service(f"vnc-service-{user_id}")
            
            # Delete Pod
            k8s_manager.delete_pod(pod_name)
            
            # Wait for pod to be completely deleted (max 60 seconds)
            import time
            max_wait = 60
            wait_interval = 2
            elapsed = 0
            
            while elapsed < max_wait:
                pod = k8s_manager.get_pod(pod_name)
                if not pod:
                    # Pod is completely deleted
                    logger.info(f"Pod {pod_name} fully terminated after {elapsed} seconds")
                    break
                    
                logger.info(f"Waiting for pod {pod_name} to terminate... (status: {pod.status.phase})")
                time.sleep(wait_interval)
                elapsed += wait_interval
            else:
                logger.warning(f"Pod {pod_name} still terminating after {max_wait} seconds, proceeding anyway")
            
            # Note: SSH proxy removal is already handled in ingress_manager.delete_pod_ingress()
            # which was called above, so we don't need to call it again here
            
            # Keep PVC for data persistence (do NOT delete it)
            logger.info(f"PVC pvc-{user_id} is preserved for data persistence")
            
            # Clear Redis cache
            redis_client.delete(f"pod:{user_id}")
            
            logger.info(f"Successfully stopped pod {pod_name} (PVC preserved)")
            
            return {
                "status": "stopped",
                "message": "Pod stopped successfully, PVC preserved",
                "pod_name": pod_name,
                "pvc_preserved": True
            }
            
    except Exception as e:
        logger.error(f"Failed to stop pod {pod_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/v1/pods/{pod_name}")
async def delete_pod(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    Delete a VNC Pod and its PVC (permanent deletion)
    
    - **pod_name**: Name of the pod to delete
    - **Authorization**: Required
    
    WARNING: This endpoint permanently deletes the pod AND its PVC, 
    which will result in data loss. Use /stop endpoint if you want to preserve data.
    """
    user_id = user_info["user_id"]
    
    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to delete this pod")
    
    try:
        # Use distributed lock (90 seconds to account for pod termination wait)
        lock = RedisLock(redis_client, f"delete_pod_{user_id}", timeout=90)
        
        with lock.acquire_context():
            # Delete Ingress
            ingress_manager.delete_pod_ingress(user_id)
            
            # Delete Service
            k8s_manager.delete_service(f"vnc-service-{user_id}")
            
            # Delete Pod
            k8s_manager.delete_pod(pod_name)
            
            # Wait for pod to be completely deleted (max 60 seconds)
            import time
            max_wait = 60
            wait_interval = 2
            elapsed = 0
            
            while elapsed < max_wait:
                pod = k8s_manager.get_pod(pod_name)
                if not pod:
                    # Pod is completely deleted
                    logger.info(f"Pod {pod_name} fully terminated after {elapsed} seconds")
                    break
                    
                logger.info(f"Waiting for pod {pod_name} to terminate... (status: {pod.status.phase})")
                time.sleep(wait_interval)
                elapsed += wait_interval
            else:
                logger.warning(f"Pod {pod_name} still terminating after {max_wait} seconds, proceeding anyway")
            
            # Note: SSH proxy removal is already handled in ingress_manager.delete_pod_ingress()
            # which was called above, so we don't need to call it again here
            
            # Delete PVC (permanent data deletion)
            try:
                k8s_manager.delete_pvc(f"pvc-{user_id}")
                logger.info(f"Deleted PVC pvc-{user_id}")
            except Exception as pvc_error:
                logger.warning(f"Failed to delete PVC pvc-{user_id}: {pvc_error}")
                # Continue even if PVC deletion fails
            
            # Clear Redis cache
            redis_client.delete(f"pod:{user_id}")
            
            logger.info(f"Successfully deleted pod {pod_name} and PVC")
            
            return {
                "status": "deleted",
                "message": "Pod and PVC deleted successfully (data permanently removed)",
                "pod_name": pod_name,
                "pvc_deleted": True
            }
            
    except Exception as e:
        logger.error(f"Failed to delete pod {pod_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/pods/{pod_name}")
async def get_pod_status(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    Get pod status and details
    
    - **pod_name**: Name of the pod
    - **Authorization**: Required
    """
    user_id = user_info["user_id"]
    
    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")
    
    try:
        # 带重试的 K8s API 调用，防止间歇性连接失败
        status = None
        last_error = None
        for attempt in range(3):
            try:
                status = k8s_manager.get_pod_status(pod_name)
                break
            except Exception as e:
                last_error = e
                logger.warning(f"get_pod_status attempt {attempt + 1} failed: {e}")
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(0.5 * (attempt + 1))

        if status is None and last_error:
            raise last_error
        if not status:
            raise HTTPException(status_code=404, detail="Pod not found")

        # 性能优化：优先使用 Redis 缓存的 access_info
        cached_pod_info = redis_client.get(f"pod:{user_id}")
        if cached_pod_info:
            pod_data = json.loads(cached_pod_info)
            cached_access_info = pod_data.get("access_info")
            if cached_access_info:
                status["access_info"] = cached_access_info
                return status

        # 缓存未命中，回退到 K8s API 查询（带容错）
        try:
            access_info = ingress_manager.get_pod_access_info(user_id, settings.vnc_domain, None)
            status["access_info"] = access_info
        except Exception as e:
            logger.warning(f"Failed to get access_info, returning status without it: {e}")
            status["access_info"] = None

        return status
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get pod status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/pods/{pod_name}/restart")
async def restart_pod(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    Restart a VNC Pod
    
    - **pod_name**: Name of the pod to restart
    - **Authorization**: Required
    """
    user_id = user_info["user_id"]
    
    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to restart this pod")
    
    try:
        # Use distributed lock
        lock = RedisLock(redis_client, f"restart_pod_{user_id}", timeout=30)
        
        with lock.acquire_context():
            # Get current pod info
            pod = k8s_manager.get_pod(pod_name)
            if not pod:
                raise HTTPException(status_code=404, detail="Pod not found")
            
            # Delete the pod (it will be recreated by deployment/replicaset if configured)
            k8s_manager.delete_pod(pod_name)
            
            # Wait a moment
            import time
            time.sleep(2)
            
            # Get user's API token from database for password generation
            from app.core.database import get_db_manager
            db_manager = get_db_manager()
            db_user_id = user_info.get("db_user_id")
            api_token = None
            vnc_password = None
            
            if db_user_id:
                api_token = db_manager.get_user_token_by_id(db_user_id)
                if api_token and len(api_token) >= 12:
                    vnc_password = api_token[-12:]
                    logger.info(f"Using API token's last 12 chars for VNC/SSH password: ***{vnc_password[-4:]}")
            
            if not vnc_password:
                # Fallback to generated password
                import secrets
                vnc_password = secrets.token_urlsafe(6)[:8]
                logger.warning("Using generated password for restart")
            
            # Recreate the pod with calculated password
            new_pod = k8s_manager.create_vnc_pod(
                user_id=user_id,
                token=vnc_password,  # Use calculated password
                api_token=api_token,
                resource_quota=user_info.get("resource_quota", {})
            )
            
            logger.info(f"Successfully restarted pod {pod_name}")
            
            return {
                "status": "restarted",
                "message": "Pod restarted successfully",
                "old_pod_name": pod_name,
                "new_pod_name": new_pod.metadata.name
            }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to restart pod {pod_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/pods/{pod_name}/logs")
async def get_pod_logs(
    pod_name: str,
    tail_lines: int = 100,
    user_info: dict = Depends(get_current_user)
):
    """
    Get pod logs
    
    - **pod_name**: Name of the pod
    - **tail_lines**: Number of lines to return from the end
    - **Authorization**: Required
    """
    user_id = user_info["user_id"]
    
    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")
    
    try:
        logs = k8s_manager.get_pod_logs(pod_name, tail_lines=tail_lines)
        return {
            "pod_name": pod_name,
            "logs": logs,
            "tail_lines": tail_lines
        }
        
    except Exception as e:
        logger.error(f"Failed to get pod logs: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/pods")
async def list_user_pods(user_info: dict = Depends(get_current_user)):
    """
    List all pods for the authenticated user
    
    - **Authorization**: Required
    """
    user_id = user_info["user_id"]
    
    try:
        # Get pods with user label (使用带重试机制的方法)
        pods = k8s_manager.list_pods_for_user(user_id)
        
        pod_list = []
        for pod in pods.items:
            try:
                pod_info = {
                    "name": pod.metadata.name if pod.metadata else "unknown",
                    "status": pod.status.phase if pod.status and pod.status.phase else "Unknown",
                    "created_at": str(pod.metadata.creation_timestamp) if pod.metadata and pod.metadata.creation_timestamp else None,
                    "pod_ip": pod.status.pod_ip if pod.status else None,
                    "host_ip": pod.status.host_ip if pod.status else None
                }
                pod_list.append(pod_info)
            except Exception as pod_error:
                logger.warning(f"Error processing pod: {pod_error}", exc_info=True)
                continue
        
        return {
            "user_id": user_id,
            "pods": pod_list,
            "count": len(pod_list)
        }
        
    except Exception as e:
        logger.error(f"Failed to list pods for user {user_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to list pods: {str(e)}")

@app.get("/api/v1/pods/{pod_name}/auth/status")
async def get_pod_auth_status(
    pod_name: str,
    user_info: dict = Depends(get_current_user)
):
    """
    Check Happy authentication status in pod

    - **pod_name**: Name of the pod
    - **Authorization**: Required
    """
    user_id = user_info["user_id"]

    # Verify pod ownership
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")

    try:
        # 性能优化：合并两次 K8s exec 为一次调用
        from kubernetes.stream import stream
        v1 = k8s_manager.v1

        # 合并检查命令：同时检查凭证文件和 daemon 状态
        # 优化：读取 daemon.state.json 并验证 PID（毫秒级，比 happy daemon status 快100倍）
        combined_cmd = ["/bin/sh", "-c", """
HAPPY_DIR=${HAPPY_HOME_DIR:-$HOME/.happy}
if [ -f "$HAPPY_DIR/access.key" ]; then
    echo "AUTH:authenticated"
    STATE_FILE="$HAPPY_DIR/daemon.state.json"
    if [ -f "$STATE_FILE" ]; then
        PID=$(grep -o '"pid": *[0-9]*' "$STATE_FILE" | grep -o '[0-9]*')
        if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
            echo "DAEMON:running"
        else
            echo "DAEMON:not_running"
        fi
    else
        echo "DAEMON:not_running"
    fi
else
    echo "AUTH:not_authenticated"
    echo "DAEMON:none"
fi
"""]

        resp = stream(
            v1.connect_get_namespaced_pod_exec,
            pod_name,
            settings.k8s_namespace_pods,
            command=combined_cmd,
            stderr=True,
            stdin=False,
            stdout=True,
            tty=False,
            _preload_content=False
        )

        output = ""
        while resp.is_open():
            resp.update(timeout=0.05)
            if resp.peek_stdout():
                output += resp.read_stdout()

        resp.close()

        # 解析合并的输出
        is_authenticated = "AUTH:authenticated" in output
        daemon_status = None
        if is_authenticated:
            daemon_status = "running" if "DAEMON:running" in output else "not_running"

        return {
            "pod_name": pod_name,
            "authenticated": is_authenticated,
            "daemon_status": daemon_status,
            "message": "Authenticated and daemon running" if (is_authenticated and daemon_status == "running") else "Not authenticated or daemon not running"
        }

    except Exception as e:
        logger.error(f"Failed to check auth status for pod {pod_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/pods/{pod_name}/auth/login")
async def execute_pod_auth_login(
    pod_name: str,
    force: bool = False,
    user_info: dict = Depends(get_current_user)
):
    """
    Execute 'happy auth login' command in pod and return the auth URL.
    Runs blocking K8s stream calls in a thread to avoid blocking the event loop.
    """
    user_id = user_info["user_id"]
    
    if not pod_name.endswith(f"-{user_id}"):
        raise HTTPException(status_code=403, detail="Not authorized to access this pod")
    
    import asyncio

    def _do_auth_login_sync():
        from kubernetes.stream import stream as k8s_stream
        import time, re

        v1 = k8s_manager.v1
        ns = settings.k8s_namespace_pods

        def exec_cmd(cmd_str, timeout=10):
            resp = k8s_stream(v1.connect_get_namespaced_pod_exec, pod_name, ns,
                              command=['/bin/sh', '-c', cmd_str],
                              container='vnc', stderr=True, stdin=False, stdout=True, tty=False,
                              _preload_content=True, _request_timeout=timeout)
            return resp.strip() if resp else ''

        # Check if credentials already exist or auth in progress (skip if force=true)
        if not force:
            check = exec_cmd('test -f ${HAPPY_HOME_DIR:-$HOME/.happy}/access.key && echo exists || echo missing')
            if check == 'exists':
                return {"credentials_created": True, "status": "success",
                        "message": "Already authenticated", "auth_url": None, "stdout": None}
            # If another happy auth login is already running, don't start a second one
            auth_running = exec_cmd("pgrep -f 'happy auth login' > /dev/null 2>&1 && echo running || echo idle")
            if auth_running == 'running':
                return {"credentials_created": False, "status": "pending",
                        "message": "Authentication already in progress", "auth_url": None, "stdout": None}

        # Remove old credentials if force
        if force:
            exec_cmd('rm -f ${HAPPY_HOME_DIR:-$HOME/.happy}/access.key ${HAPPY_HOME_DIR:-$HOME/.happy}/*.lock; pkill -f "happy.*daemon" 2>/dev/null; true', timeout=5)
            time.sleep(2)

        # Kill stale happy auth processes
        exec_cmd("pkill -f 'happy auth login' 2>/dev/null; true", timeout=5)
        time.sleep(1)

        # Start happy auth login in background
        timestamp = int(time.time())
        log_file = f"/tmp/happy-auth-{timestamp}.log"
        exec_cmd(f"nohup happy auth login > {log_file} 2>&1 &", timeout=5)

        # Wait for auth process to generate output
        time.sleep(8)

        # Read log file
        stdout = exec_cmd(f"cat {log_file} 2>/dev/null", timeout=5)

        # Extract auth URL
        url_matches = re.findall(r'http[s]?://[^\s]+/terminal/connect#key=[^\s]+', stdout)
        auth_url = url_matches[0] if url_matches else None

        cleaned = re.sub(r'\x1b\[[0-9;]*[mGKHJ]', '', stdout)
        cleaned = re.sub(r'\r\n|\r', '\n', cleaned).strip()

        return {"pod_name": pod_name, "command": "happy auth login",
                "auth_url": auth_url, "credentials_created": False,
                "status": "pending", "message": "Authentication in progress",
                "stdout": cleaned[:500] if cleaned else None}

    try:
        result = await asyncio.to_thread(_do_auth_login_sync)
        return result
    except Exception as e:
        logger.error(f"Failed to execute auth login for pod {pod_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Import additional modules
import prometheus_client
from prometheus_client import Counter, Histogram, Gauge

# Metrics
pod_creation_counter = Counter('vnc_pod_creations_total', 'Total number of pod creation attempts')
pod_deletion_counter = Counter('vnc_pod_deletions_total', 'Total number of pod deletion attempts')
active_pods_gauge = Gauge('vnc_active_pods', 'Number of active VNC pods')
api_request_duration = Histogram('vnc_api_request_duration_seconds', 'API request duration')

@app.get("/metrics")
async def get_metrics():
    """Prometheus metrics endpoint"""
    return prometheus_client.generate_latest()

# Register new routers
app.include_router(files.router, prefix="/api/v1")
app.include_router(office.router, prefix="/api/v1")
app.include_router(skills.router, prefix="/api/v1")
app.include_router(skills.tasks_router, prefix="/api/v1")  # 任务查询独立路由
app.include_router(agents.router, prefix="/api/v1")
app.include_router(mcp.router, prefix="/api/v1")  # MCP 测试路由
app.include_router(chats.router, prefix="/api/v1/chats", tags=["聊天符号链接"])

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug
    )