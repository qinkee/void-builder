# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

VNC Pod Manager 是一个基于 Kubernetes 的动态 VNC 容器管理系统，通过 FastAPI 提供 RESTful API，允许用户创建、管理和访问个人专属的 Ubuntu VNC 桌面环境。系统集成了 OnlyOffice 文档服务、Happy CLI（远程 Claude Code 控制）、文件管理和技能解析等功能。

### 核心功能
- **VNC Pod 动态管理**: 基于 Token 认证创建、删除、重启 VNC 容器
- **文件管理**: 通过 FileBrowser API 操作 Pod 内文件系统
- **OnlyOffice 集成**: 提供文档在线编辑和协作
- **Happy CLI 集成**: 支持在 Pod 内运行 Happy CLI 进行远程 Claude Code 控制
- **技能解析**: 解析和管理各种任务技能（文档、表格、演示等）
- **Ingress + TCP 代理**: Web 和 SSH 双重访问方式
- **Redis 分布式锁**: 防止并发创建 Pod

## 快速开始命令

### 本地开发

```bash
# 安装依赖
pip install -r requirements.txt

# 配置环境变量（复制并编辑）
cp .env.example .env

# 运行 API 服务（开发模式）
uvicorn app.main:app --reload --port 8000

# 运行测试
pytest tests/ -v

# 生成覆盖率报告
pytest tests/ --cov=app --cov-report=html
```

### Kubernetes 部署

```bash
# 部署 OnlyOffice
./deploy.sh onlyoffice

# 构建并部署 API 服务
./deploy.sh api

# 完整部署（OnlyOffice + API）
./deploy.sh all

# 验证部署状态
./deploy.sh verify

# 查看 API 日志
kubectl logs -f deployment/vnc-manager-api -n vnc-system

# 查看 OnlyOffice 状态
kubectl get pods -n vnc-system -l app=onlyoffice
```

### Docker 镜像构建

```bash
# 构建 API 镜像
./build-api-image.sh

# 构建 VNC 镜像
./build-vnc-image.sh

# 推送镜像到仓库（在脚本内自动执行）
# 默认仓库: 192.168.10.252:31832
```

### Happy CLI 开发

```bash
# 进入 Happy CLI 目录
cd happy-cli

# 安装依赖
yarn install

# 构建
yarn build

# 运行测试
yarn test

# 启动守护进程
./bin/happy.mjs daemon start

# 检查守护进程状态
./bin/happy.mjs daemon status
```

### 运维操作

```bash
# 清理孤立资源
./cleanup-orphan-resources.sh

# 诊断 OnlyOffice 连接
./diagnose-onlyoffice.sh

# 测试网络连接
./test-network-connectivity.sh

# 扩展 VM 磁盘（如果空间不足）
./expand-vm-disk.sh

# 查看聊天记录符号链接
./read-chat.sh
```

## 系统架构

### 高层架构

```
用户/客户端
    ↓ HTTP/HTTPS
[Nginx Ingress Controller]
    ↓
[API Service (vnc-manager-api)]
    ├─ FastAPI (3 replicas)
    ├─ Token 认证
    ├─ Redis 缓存/分布式锁
    └─ Kubernetes API
        ↓
[VNC Pods (vnc-pods namespace)]
    ├─ Ubuntu Desktop (XFCE4)
    ├─ noVNC Web Access
    ├─ SSH Access (TCP Proxy)
    ├─ FileBrowser
    ├─ Happy CLI
    └─ PVC (数据持久化)
```

### 关键组件

#### 1. FastAPI 应用 (`app/main.py`)
- **主应用入口**: 初始化所有管理器（K8s、Redis、Token、Office、File、Skill）
- **全局依赖注入**: 通过 lifespan context manager 管理应用生命周期
- **CORS 配置**: 支持跨域访问（开发模式允许所有来源）
- **认证中间件**: `get_current_user` 依赖提供 Token 认证

#### 2. 核心管理器 (`app/core/`)

**K8sManager** (`k8s_client.py`):
- Pod、Service、PVC、Ingress 的 CRUD 操作
- VNC Pod 创建时自动配置：
  - VNC 密码：API Token 后 12 位
  - SSH 密码：与 VNC 密码相同
  - API Token 环境变量：用于 Void 编辑器
  - 资源配额：CPU、内存、存储
- Owner Reference：自动关联资源，级联删除

**K8sIngressManager** (`k8s_ingress.py`):
- Ingress 规则动态创建（基于用户 ID）
- 访问信息生成（noVNC URL、WebSocket URL）
- TCP 代理集成（SSH 端口映射）

**K8sTCPProxyManager** (`k8s_tcp_proxy.py`):
- 动态更新 Nginx TCP ConfigMap
- 为每个 Pod 分配唯一 SSH 端口（从 32222 开始）
- 自动重载 Nginx Ingress Controller

**TokenManager** (`token_manager.py`):
- Token 格式验证：`vnc-sk-proj-{project_id}-{user_id}-{random}`
- Token 黑名单管理（Redis）
- 资源配额提取

**PodFileManager** (`pod_file_manager.py`):
- FileBrowser API 代理
- 文件上传、下载、列表、删除
- 目录操作（创建、重命名）

**OnlyOfficeManager** (`office_manager.py`):
- OnlyOffice Document Server 集成
- JWT Token 生成（文件访问控制）
- 编辑器配置生成（包含回调 URL）

**SkillParser** (`skill_parser.py`):
- 技能 JSON 文件解析（从 `document-skills/` 目录）
- 技能分类：文档、表格、演示、PDF、图片
- 与 Happy CLI 集成的技能执行

#### 3. API 路由 (`app/api/v1/`)

**pods.py**: VNC Pod 生命周期管理
- `POST /api/v1/pods` - 创建 Pod（含 Redis 锁防重）
- `GET /api/v1/pods` - 列出用户所有 Pod
- `GET /api/v1/pods/{pod_name}` - 查询 Pod 状态
- `POST /api/v1/pods/{pod_name}/restart` - 重启 Pod
- `POST /api/v1/pods/{pod_name}/stop` - 停止 Pod（保留 PVC）
- `DELETE /api/v1/pods/{pod_name}` - 删除 Pod 及 PVC
- `GET /api/v1/pods/{pod_name}/logs` - 查看日志
- `GET /api/v1/pods/{pod_name}/auth/status` - 检查 Happy 认证状态
- `POST /api/v1/pods/{pod_name}/auth/login` - 执行 Happy 认证

**files.py**: 文件管理（代理 FileBrowser）
- `GET /api/v1/pods/{pod_name}/files` - 列出文件
- `POST /api/v1/pods/{pod_name}/files/upload` - 上传文件
- `GET /api/v1/pods/{pod_name}/files/download` - 下载文件
- `DELETE /api/v1/pods/{pod_name}/files` - 删除文件
- `POST /api/v1/pods/{pod_name}/files/mkdir` - 创建目录

**office.py**: OnlyOffice 文档编辑
- `GET /api/v1/pods/{pod_name}/office/config` - 获取编辑器配置
- `POST /api/v1/office/callback` - 文档保存回调

**skills.py**: 技能解析和管理
- `GET /api/v1/skills` - 列出所有技能
- `GET /api/v1/skills/{skill_name}` - 获取技能详情

**chats.py**: 聊天记录符号链接
- `GET /api/v1/chats/symlinks` - 列出所有聊天符号链接

#### 4. Happy CLI 集成 (`happy-cli/`)

**架构**:
- Node.js/TypeScript CLI 工具
- 包装 Claude Code SDK (`@anthropic-ai/claude-code`)
- WebSocket 通信（Socket.IO）
- 端到端加密（TweetNaCl）

**关键文件**:
- `bin/happy.mjs` - CLI 入口
- `src/api/apiSession.ts` - WebSocket 会话管理
- `src/claude/loop.ts` - Claude 控制循环
- `src/claude/claudeSdk.ts` - SDK 集成

**使用场景**:
- VNC Pod 内预装 Happy CLI
- 用户通过 API 触发 `happy auth login` 获取认证 URL
- 移动端扫码授权后，Pod 内 Happy 守护进程启动
- 支持远程控制 Claude Code 进行代码编辑

## 数据流

### Pod 创建流程

```
1. 用户请求 → POST /api/v1/pods
   ↓
2. Token 认证 → TokenManager.validate_token()
   ↓
3. 获取 Redis 分布式锁 → RedisLock(f"create_pod_{user_id}")
   ↓
4. 双重检查 Pod 是否存在
   ↓
5. 创建 PVC → K8sManager.create_pvc()
   ↓
6. 从数据库获取用户 API Token → db_manager.get_user_token_by_id()
   ↓
7. 计算 VNC/SSH 密码 → api_token[-12:]
   ↓
8. 创建 VNC Pod → K8sManager.create_vnc_pod()
   - 环境变量注入 VOID_SK_TOKEN
   - 资源配额设置
   - PVC 挂载到 /home/void/workspace
   ↓
9. 创建 Service → IngressManager.create_pod_service()
   ↓
10. 创建 Ingress → IngressManager.create_pod_ingress()
   ↓
11. 配置 SSH 代理 → TCPProxyManager.add_ssh_proxy()
   ↓
12. 缓存信息到 Redis → redis_client.setex(f"pod:{user_id}", 86400, pod_info)
   ↓
13. 返回访问信息（noVNC URL、SSH 端口、密码）
```

### 文件上传流程

```
1. 用户上传 → POST /api/v1/pods/{pod_name}/files/upload
   ↓
2. Token 认证 → get_current_user()
   ↓
3. Pod 所有权验证
   ↓
4. 代理到 FileBrowser → PodFileManager.upload_file()
   - 目标: http://vnc-service-{user_id}.vnc-pods.svc.cluster.local:9000
   - 路径: /api/resources/{path}
   ↓
5. FileBrowser 处理 → 写入 Pod 的 /home/void/workspace
   ↓
6. 返回上传结果
```

### OnlyOffice 编辑流程

```
1. 获取编辑器配置 → GET /api/v1/pods/{pod_name}/office/config?path=xxx
   ↓
2. OnlyOfficeManager 生成 JWT Token
   - Payload: { user_id, file_path, permissions }
   - Secret: settings.jwt_secret_key
   ↓
3. 返回配置 JSON:
   {
     "documentType": "word",
     "document": {
       "title": "xxx.docx",
       "url": "http://api.vnc.../files/download?path=xxx&token=jwt",
       "fileType": "docx",
       "key": "unique-key"
     },
     "editorConfig": {
       "callbackUrl": "http://api.vnc.../office/callback",
       "user": { "id": "user_id", "name": "user_id" }
     },
     "token": "jwt"
   }
   ↓
4. 前端加载 OnlyOffice Editor → documentserver.js
   ↓
5. OnlyOffice 请求文件 → document.url (带 JWT Token)
   ↓
6. 用户编辑...
   ↓
7. 保存回调 → POST /api/v1/office/callback
   - OnlyOffice 发送 { status, url, key }
   - API 从 url 下载新文件
   - 覆盖原文件
```

## 配置管理

### 环境变量 (`.env` / `k8s/configmap.yaml`)

```bash
# API 配置
API_HOST=0.0.0.0
API_PORT=8000
DEBUG=false

# Kubernetes
K8S_IMAGE_REGISTRY=192.168.10.252:31832
K8S_VNC_IMAGE=vnc/void-desktop:latest
K8S_NAMESPACE_SYSTEM=vnc-system
K8S_NAMESPACE_PODS=vnc-pods
VNC_DOMAIN=vnc.service.thinkgs.cn

# Redis
REDIS_HOST=redis.vnc-system.svc.cluster.local
REDIS_PORT=6379
REDIS_DB=0

# OnlyOffice
ONLYOFFICE_URL=http://onlyoffice.vnc-system.svc.cluster.local:9980
API_BASE_URL=http://api.vnc.service.thinkgs.cn

# FileBrowser
FILEBROWSER_PORT=9000

# 资源配额默认值
DEFAULT_CPU_REQUEST=500m
DEFAULT_CPU_LIMIT=2
DEFAULT_MEMORY_REQUEST=1Gi
DEFAULT_MEMORY_LIMIT=4Gi
DEFAULT_STORAGE_SIZE=10Gi

# JWT Secret
JWT_SECRET_KEY=your-secret-key-here
```

### Kubernetes 资源

**Namespaces**:
- `vnc-system`: API、Redis、OnlyOffice
- `vnc-pods`: 用户 VNC Pod

**关键配置**:
- `k8s/configmap.yaml` - 环境变量
- `k8s/secret.yaml` - JWT Secret、Redis 密码
- `k8s/deployment.yaml` - API Deployment (3 replicas)
- `k8s/service.yaml` - API Service (ClusterIP)
- `k8s/ingress.yaml` - API Ingress
- `k8s/redis.yaml` - Redis Deployment + Service
- `k8s/onlyoffice-deployment.yaml` - OnlyOffice + NodePort Service
- `k8s/rbac.yaml` - ServiceAccount + Role + RoleBinding
- `k8s/tcp-services-config.yaml` - Nginx TCP 代理配置

## 开发注意事项

### 代码风格
- Python: 使用 FastAPI 依赖注入模式
- 日志: 使用 `logging` 模块，级别 INFO
- 错误处理: 抛出 `HTTPException`，避免返回 500 时暴露敏感信息
- 异步: API 路由使用 `async def`
- 类型提示: 使用 `typing` 模块（Optional, Dict, Any）

### 重要约定

**Pod 命名**: `vnc-{user_id}`
**Service 命名**: `vnc-service-{user_id}`
**Ingress 命名**: `vnc-ingress-{user_id}`
**PVC 命名**: `pvc-{user_id}`

**Token 格式**: `vnc-sk-proj-{project_id}-{user_id}-{random}`
- 例子: `vnc-sk-proj-default-user123-abc456xyz`
- project_id: 通常为 "default"
- user_id: 用户唯一标识
- random: 随机字符串

**VNC/SSH 密码生成**:
```python
# 优先级1：API Token 后 12 位
if api_token and len(api_token) >= 12:
    vnc_password = api_token[-12:]

# 优先级2：随机生成（降级方案）
else:
    vnc_password = secrets.token_urlsafe(6)[:8]
```

**Redis 锁命名**: `create_pod_{user_id}`, `delete_pod_{user_id}`, `restart_pod_{user_id}`

**Redis 缓存 Key**: `pod:{user_id}` (TTL: 86400 秒)

### 调试技巧

**查看 Pod 内文件系统**:
```bash
kubectl exec -it vnc-user123 -n vnc-pods -- ls -la /home/void/workspace
```

**测试 FileBrowser API**:
```bash
# 从 API Pod 内部测试
kubectl exec -it <api-pod> -n vnc-system -- curl http://vnc-service-user123.vnc-pods:9000/api/resources
```

**测试 OnlyOffice 连接**:
```bash
curl http://onlyoffice.vnc-system.svc.cluster.local:9980/hosting/discovery
```

**查看 Redis 数据**:
```bash
kubectl exec -it redis-<pod-id> -n vnc-system -- redis-cli
> KEYS pod:*
> GET pod:user123
```

**检查 Ingress 配置**:
```bash
kubectl describe ingress vnc-ingress-user123 -n vnc-pods
kubectl get ingress -n vnc-pods -o yaml
```

### 常见问题

**Q: Pod 创建失败 - ImagePullBackOff**
A: 检查镜像仓库连接，确保 `K8S_IMAGE_REGISTRY` 正确，检查 Secret 配置

**Q: OnlyOffice 回调失败**
A:
1. 检查 OnlyOffice 能否访问回调 URL（集群内网络）
2. 验证 JWT Token 配置一致性
3. 查看 OnlyOffice 日志：`kubectl logs -n vnc-system onlyoffice-xxx`

**Q: SSH 端口无法连接**
A:
1. 检查 TCP ConfigMap: `kubectl get cm tcp-services -n ingress-nginx -o yaml`
2. 验证 Ingress Controller 是否重载
3. 检查端口是否被占用：`ss -tlnp | grep 32xxx`

**Q: Happy CLI 认证失败**
A:
1. 检查 Pod 内 `$HAPPY_HOME_DIR` 路径（默认 `/root/.happy`）
2. 确认 `happy daemon` 正在运行
3. 查看认证日志：`kubectl logs vnc-user123 -n vnc-pods | grep -i happy`

**Q: 文件上传 413 Payload Too Large**
A: 调整 Nginx Ingress 注解:
```yaml
nginx.ingress.kubernetes.io/proxy-body-size: "100m"
```

### 扩展开发

**添加新技能**:
1. 在 `document-skills/` 创建 JSON 文件
2. 格式参考现有技能定义
3. SkillParser 会自动发现并加载

**自定义 VNC 镜像**:
1. 修改 `../../Dockerfile`（上两级目录）
2. 运行 `./build-vnc-image.sh`
3. 更新 ConfigMap 中的 `K8S_VNC_IMAGE`

**集成新的文档服务**:
1. 在 `app/core/` 创建新 Manager
2. 在 `app/main.py` 初始化
3. 在 `app/api/v1/` 添加新路由

## 安全考虑

1. **Token 管理**:
   - 永不在日志中记录完整 Token
   - 使用 Redis 黑名单机制撤销 Token
   - 定期轮换 JWT Secret

2. **网络隔离**:
   - 使用 Kubernetes NetworkPolicy（生产环境）
   - API 仅暴露必要端点

3. **资源限制**:
   - 强制 ResourceQuota 防止资源滥用
   - Pod 运行在非特权模式

4. **数据保护**:
   - PVC 使用 StorageClass 加密（如果支持）
   - 定期备份用户数据

## 相关文档

- `README.md` - 项目概述和快速开始
- `README-HAPPY.md` - Happy CLI 集成文档
- `DEPLOYMENT.md` - 部署指南
- `FILE_API_EXAMPLES.md` - 文件 API 使用示例
- `ONLYOFFICE_DEPLOYMENT_COMPLETE.md` - OnlyOffice 部署完整指南
- `TROUBLESHOOTING.md` - 故障排查
- `happy-cli/CLAUDE.md` - Happy CLI 代码库说明
