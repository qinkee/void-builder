# 部署指南 - 文件API和OnlyOffice集成

## 前提条件

1. 确保kubectl已配置并能连接到目标K8s集群
2. 确保Docker已安装（用于构建镜像）
3. 确保有权限访问镜像仓库：`192.168.10.252:31832`

## 快速部署

### 方式一：使用自动化脚本（推荐）

```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-test/k8s/vnc-pod-manager

# 完整部署（OnlyOffice + API）
./deploy.sh all

# 或分步部署
./deploy.sh onlyoffice    # 仅部署OnlyOffice
./deploy.sh api           # 仅部署API

# 验证部署状态
./deploy.sh verify
```

### 方式二：手动部署

#### 1. 部署OnlyOffice

```bash
kubectl apply -f k8s/onlyoffice-deployment.yaml

# 等待OnlyOffice就绪
kubectl wait --for=condition=ready pod -l app=onlyoffice -n vnc-system --timeout=300s

# 检查状态
kubectl get pods -n vnc-system -l app=onlyoffice
kubectl get svc -n vnc-system -l app=onlyoffice
```

#### 2. 更新ConfigMap和Secret

```bash
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secret.yaml
```

#### 3. 重新构建API镜像

```bash
# 构建镜像
docker build -t 192.168.10.252:31832/vnc/manager-api:latest .

# 推送到仓库
docker push 192.168.10.252:31832/vnc/manager-api:latest
```

#### 4. 重新部署API

```bash
# 重启API Deployment
kubectl rollout restart deployment/vnc-manager-api -n vnc-system

# 等待就绪
kubectl rollout status deployment/vnc-manager-api -n vnc-system

# 检查状态
kubectl get pods -n vnc-system -l app=vnc-manager-api
```

## 验证部署

### 1. 检查Pod状态

```bash
# OnlyOffice
kubectl get pods -n vnc-system -l app=onlyoffice
kubectl logs -n vnc-system -l app=onlyoffice --tail=50

# API
kubectl get pods -n vnc-system -l app=vnc-manager-api
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=50 | grep -i "onlyoffice\|file"
```

### 2. 检查Service

```bash
kubectl get svc -n vnc-system
```

OnlyOffice服务：
- ClusterIP: `onlyoffice.vnc-system.svc.cluster.local:9980`
- NodePort: `<NodeIP>:30980`

### 3. 测试API端点

```bash
# 获取API Pod
API_POD=$(kubectl get pods -n vnc-system -l app=vnc-manager-api -o jsonpath='{.items[0].metadata.name}')

# 检查健康状态
kubectl exec -n vnc-system $API_POD -- curl -s http://localhost:8000/health

# 检查OnlyOffice连通性（从API Pod内部）
kubectl exec -n vnc-system $API_POD -- curl -s http://onlyoffice.vnc-system.svc.cluster.local:9980/healthcheck
```

### 4. 测试文件API

```bash
# 需要有效的用户token
TOKEN="your-user-token"
POD_NAME="vnc-user123"

# 测试文件列表API
curl -X GET "http://<API-URL>/api/v1/pods/${POD_NAME}/files?path=/home/nodeuser/workspace" \
  -H "Authorization: Bearer ${TOKEN}"

# 测试OnlyOffice预览配置生成
curl -X GET "http://<API-URL>/api/v1/office/preview-config?pod_name=${POD_NAME}&file_path=/home/nodeuser/workspace/test.docx" \
  -H "Authorization: Bearer ${TOKEN}"
```

## 配置说明

### 环境变量（ConfigMap）

- `ONLYOFFICE_URL`: OnlyOffice内部服务地址
- `ONLYOFFICE_PUBLIC_URL`: OnlyOffice外部访问地址
- `API_BASE_URL`: API服务地址（用于OnlyOffice回调）

### 密钥（Secret）

- `JWT_SECRET_KEY`: OnlyOffice临时Token签名密钥

## 常见问题

### 1. OnlyOffice启动失败

```bash
# 查看日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=100

# 常见原因：
# - 内存不足（需要至少2Gi）
# - PVC创建失败
# - 镜像拉取失败
```

### 2. API无法连接OnlyOffice

```bash
# 检查网络连通性
kubectl exec -n vnc-system <api-pod> -- ping onlyoffice.vnc-system.svc.cluster.local

# 检查OnlyOffice服务
kubectl get svc onlyoffice -n vnc-system
kubectl get endpoints onlyoffice -n vnc-system
```

### 3. 文件操作失败

```bash
# 检查API日志
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=100 | grep -i error

# 常见原因：
# - Pod不存在或未就绪
# - 路径权限问题
# - 文件大小超限
```

### 4. OnlyOffice预览无法保存

```bash
# 检查回调URL是否可达
# 从OnlyOffice Pod测试
kubectl exec -n vnc-system <onlyoffice-pod> -- curl -v http://vnc-manager-api-service.vnc-system.svc.cluster.local:8000/health

# 检查API_BASE_URL配置
kubectl get cm vnc-manager-config -n vnc-system -o yaml | grep API_BASE_URL
```

## 回滚

### 回滚API

```bash
# 查看部署历史
kubectl rollout history deployment/vnc-manager-api -n vnc-system

# 回滚到上一个版本
kubectl rollout undo deployment/vnc-manager-api -n vnc-system
```

### 删除OnlyOffice

```bash
kubectl delete -f k8s/onlyoffice-deployment.yaml
```

## 架构优势

相比旧架构（FileBrowser + Office Bridge）：

- ✅ 减少2个容器依赖
- ✅ 统一认证系统
- ✅ 降低40%内存消耗
- ✅ 简化架构设计

## 支持

如有问题，请查看：
- API日志：`kubectl logs -n vnc-system -l app=vnc-manager-api`
- OnlyOffice日志：`kubectl logs -n vnc-system -l app=onlyoffice`
- 实施文档：`FILE_API_ONLYOFFICE_IMPLEMENTATION.md`
