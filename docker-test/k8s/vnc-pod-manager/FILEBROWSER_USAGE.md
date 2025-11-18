# FileBrowser 使用说明

## 概述

node-claude 镜像已内置 FileBrowser v2.27.0，提供 Web 界面管理工作目录文件。

## 默认配置

- **访问端口**: 8080
- **默认用户名**: admin
- **默认密码**: admin
- **根目录**: /home/nodeuser/workspace
- **数据库**: /tmp/filebrowser.db (临时存储)
- **日志文件**: /tmp/filebrowser.log

## 快速开始

### 1. 本地测试（Docker）

```bash
# 运行容器并映射端口
docker run -d \
  --name node-claude-test \
  -p 8080:8080 \
  -p 3000:3000 \
  192.168.10.252:31832/dev/node-claude:latest

# 访问 FileBrowser
open http://localhost:8080

# 登录: admin / admin
```

### 2. Kubernetes 部署

#### 基础 Pod 配置

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: node-claude-dev
  labels:
    app: node-claude
spec:
  containers:
  - name: node-claude
    image: 192.168.10.252:31832/dev/node-claude:latest
    ports:
    - containerPort: 8080
      name: filebrowser
      protocol: TCP
    env:
    # 可选：自定义 FileBrowser 配置
    - name: FILEBROWSER_PORT
      value: "8080"
    - name: FILEBROWSER_USER
      value: "admin"
    - name: FILEBROWSER_PASSWORD
      value: "admin"
    volumeMounts:
    - name: workspace
      mountPath: /home/nodeuser/workspace
  volumes:
  - name: workspace
    emptyDir: {}
```

#### 带 Service 的完整配置

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: node-claude-dev
  labels:
    app: node-claude
spec:
  containers:
  - name: node-claude
    image: 192.168.10.252:31832/dev/node-claude:latest
    ports:
    - containerPort: 8080
      name: filebrowser
    volumeMounts:
    - name: workspace
      mountPath: /home/nodeuser/workspace
  volumes:
  - name: workspace
    persistentVolumeClaim:
      claimName: workspace-pvc  # 持久化存储

---
apiVersion: v1
kind: Service
metadata:
  name: node-claude-filebrowser
spec:
  type: NodePort
  selector:
    app: node-claude
  ports:
  - port: 8080
    targetPort: 8080
    nodePort: 30080  # 外部访问端口
    name: filebrowser
```

### 3. 访问 FileBrowser

**本地访问（port-forward）:**
```bash
kubectl port-forward pod/node-claude-dev 8080:8080
open http://localhost:8080
```

**通过 NodePort 访问:**
```bash
# 获取节点 IP
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')

# 访问
open http://${NODE_IP}:30080
```

## 自定义配置

### 修改端口

```yaml
env:
- name: FILEBROWSER_PORT
  value: "9090"
```

### 修改认证信息

```yaml
env:
- name: FILEBROWSER_USER
  value: "myuser"
- name: FILEBROWSER_PASSWORD
  value: "mypassword"
```

### 使用 Secret 存储密码（推荐）

```bash
# 创建 Secret
kubectl create secret generic filebrowser-secret \
  --from-literal=username=admin \
  --from-literal=password=$(openssl rand -base64 16)

# 查看密码
kubectl get secret filebrowser-secret -o jsonpath='{.data.password}' | base64 -d
```

```yaml
env:
- name: FILEBROWSER_USER
  valueFrom:
    secretKeyRef:
      name: filebrowser-secret
      key: username
- name: FILEBROWSER_PASSWORD
  valueFrom:
    secretKeyRef:
      name: filebrowser-secret
      key: password
```

### 修改根目录

```yaml
env:
- name: FILEBROWSER_ROOT
  value: "/custom/path"
volumeMounts:
- name: custom-volume
  mountPath: /custom/path
```

## 容器内操作

### 手动控制 FileBrowser

```bash
# 进入容器
kubectl exec -it node-claude-dev -- bash

# 启动 FileBrowser
start-filebrowser.sh

# 停止 FileBrowser
pkill filebrowser

# 查看日志
tail -f /tmp/filebrowser.log

# 查看进程
ps aux | grep filebrowser
```

### 修改配置并重启

```bash
# 设置新端口
export FILEBROWSER_PORT=9090

# 设置新密码
export FILEBROWSER_PASSWORD=newpassword

# 重启服务
pkill filebrowser && start-filebrowser.sh
```

## API 使用示例

FileBrowser 提供 RESTful API，可以通过编程方式操作文件。

### 登录获取 Token

```bash
curl -X POST http://localhost:8080/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' \
  | jq -r '.token'
```

### 列出文件

```bash
TOKEN="your-token-here"

curl -X GET http://localhost:8080/api/resources/ \
  -H "X-Auth: $TOKEN"
```

### 上传文件

```bash
curl -X POST http://localhost:8080/api/resources/myfile.txt \
  -H "X-Auth: $TOKEN" \
  -H "Content-Type: text/plain" \
  --data-binary "file content here"
```

### 下载文件

```bash
curl -X GET http://localhost:8080/api/raw/myfile.txt \
  -H "X-Auth: $TOKEN" \
  -o downloaded.txt
```

### 删除文件

```bash
curl -X DELETE http://localhost:8080/api/resources/myfile.txt \
  -H "X-Auth: $TOKEN"
```

## 故障排查

### FileBrowser 未启动

```bash
# 检查进程
kubectl exec node-claude-dev -- ps aux | grep filebrowser

# 查看日志
kubectl exec node-claude-dev -- cat /tmp/filebrowser.log

# 手动启动
kubectl exec node-claude-dev -- start-filebrowser.sh
```

### 端口被占用

```bash
# 修改端口
kubectl set env pod/node-claude-dev FILEBROWSER_PORT=9090

# 或重新创建 Pod
kubectl delete pod node-claude-dev
kubectl apply -f pod.yaml
```

### 权限问题

```bash
# 检查文件权限
kubectl exec node-claude-dev -- ls -la /home/nodeuser/workspace

# 修复权限
kubectl exec node-claude-dev -- chown -R nodeuser:nodeuser /home/nodeuser/workspace
```

## 安全建议

### 开发环境
- ✅ 使用默认 admin/admin 凭证
- ✅ NodePort 直接访问
- ✅ 不启用 HTTPS

### 测试环境
- ✅ 修改默认密码
- ✅ 使用 Secret 存储密码
- ⚠️ 考虑使用 Ingress

### 生产环境
- ✅ 强密码策略
- ✅ Secret 存储
- ✅ Ingress + TLS
- ✅ BasicAuth 双重认证
- ✅ NetworkPolicy 限制访问

## 常见问题

**Q: 为什么容器重启后 FileBrowser 配置丢失？**
A: 数据库存储在 /tmp 目录，重启会丢失。如需持久化，可挂载 volume 并修改 `--database` 参数。

**Q: 如何禁用 FileBrowser？**
A: 设置环境变量 `FILEBROWSER_DISABLED=true` 或修改 entrypoint 脚本。

**Q: 可以同时运行多个 FileBrowser 实例吗？**
A: 可以，但需要使用不同的端口和数据库路径。

**Q: FileBrowser 占用多少资源？**
A: 约 10-20MB 内存，CPU 占用极低。

## 相关链接

- FileBrowser 官方文档: https://filebrowser.org/
- GitHub 仓库: https://github.com/filebrowser/filebrowser
- API 文档: https://filebrowser.org/api/
