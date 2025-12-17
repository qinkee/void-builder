from pydantic_settings import BaseSettings
from typing import Optional
import os

class Settings(BaseSettings):
    # Application Settings
    app_name: str = "VNC Pod Manager"
    app_version: str = "1.0.0"
    debug: bool = False
    
    # API Settings
    api_prefix: str = "/api/v1"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    
    # Kubernetes Settings
    k8s_in_cluster: bool = True
    k8s_namespace_system: str = "vnc-system"
    k8s_namespace_pods: str = "vnc-pods"
    k8s_image_registry: str = "192.168.10.252:31832"
    k8s_vnc_image: str = "vnc/happy-claude:latest"
    
    # Redis Settings
    redis_host: str = "redis-service"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: Optional[str] = None
    redis_lock_timeout: int = 10
    
    # MySQL Settings (for user authentication)
    mysql_host: str = "192.168.10.254"
    mysql_port: int = 3306
    mysql_database: str = "im_platform"
    mysql_user: str = "root"
    mysql_password: str = "zddixczHMBbJPneN.32$#"
    
    # PostgreSQL Settings (for future use)
    db_host: str = "postgres-service"
    db_port: int = 5432
    db_name: str = "vnc_manager"
    db_user: str = "vnc_admin"
    db_password: str = "vnc_password"
    
    # Security Settings
    secret_key: str = "your-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours

    # JWT Settings for OnlyOffice
    jwt_secret_key: str = "your-jwt-secret-key-change-in-production"

    # OnlyOffice Settings
    onlyoffice_url: str = "http://onlyoffice:9980"
    onlyoffice_public_url: str = "http://localhost:9980"

    # API Base URL (for OnlyOffice callbacks)
    api_base_url: str = "http://localhost:8000"
    
    # Resource Limits - 优化后的默认值，平衡性能和资源占用
    default_cpu_request: str = "200m"      # 从500m降低，减少调度压力
    default_cpu_limit: str = "1500m"       # 从2 cores降低，避免过度分配
    default_memory_request: str = "512Mi"  # 从1Gi降低，提高节点利用率
    default_memory_limit: str = "2Gi"      # 从4Gi降低，减少内存压力
    default_storage_size: str = "10Gi"     # 保持不变
    
    # Network Settings
    vnc_port_range_start: int = 30000
    vnc_port_range_end: int = 31000
    ssh_port_range_start: int = 31001
    ssh_port_range_end: int = 32000
    vnc_domain: str = "vnc.service.thinkgs.cn"  # Domain for Ingress access
    
    # Monitoring
    enable_metrics: bool = True
    metrics_port: int = 9090

    # NFS配置（聊天记录归档）
    nfs_server: str = "192.168.10.183"  # 实际NFS服务器地址
    nfs_archive_path: str = "/home/nfs_share/minio-data/box-im/im"  # 归档目录路径（MinIO的im目录）

    # IM API配置（用于查询私聊会话和群组）
    im_api_url: str = "http://192.168.10.254:8888"  # IM平台API地址（集群内网IP）

    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()

def get_settings() -> Settings:
    """获取配置实例（用于依赖注入）"""
    return settings