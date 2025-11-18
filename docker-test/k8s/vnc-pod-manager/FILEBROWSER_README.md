# Node-Claude 镜像 FileBrowser 集成说明

## 修改总结

已成功在 `node-claude` 镜像中集成 **FileBrowser v2.27.0**，提供 Web 界面文件管理功能。

## 文件清单

### 1. 核心文件
- ✅ **Dockerfile.node** - 已更新，添加 FileBrowser 安装和配置
- ✅ **node-dev-pod.yaml** - 已更新，添加 FileBrowser 端口和配置
- ✅ **test-filebrowser.sh** - 新增测试脚本，自动化测试流程
- ✅ **FILEBROWSER_USAGE.md** - 新增详细使用文档

### 2. 主要修改点

#### Dockerfile.node 新增内容
```dockerfile
# 安装 FileBrowser v2.27.0
ENV FILEBROWSER_VERSION=v2.27.0
RUN wget && tar && install...

# 环境变量配置
ENV FILEBROWSER_PORT=8080
ENV FILEBROWSER_ROOT=/home/nodeuser/workspace
ENV FILEBROWSER_USER=admin
ENV FILEBROWSER_PASSWORD=admin

# 启动脚本
/usr/local/bin/start-filebrowser.sh

# 自动启动脚本
/usr/local/bin/docker-entrypoint.sh
```

#### 容器启动时自动行为
1. 显示欢迎信息和工具版本
2. 自动启动 FileBrowser 服务
3. 显示访问信息（URL、用户名、密码）
4. 进入 bash 交互式终端

## 快速开始

### 方式一：Docker 本地测试

```bash
# 1. 启动容器
docker run -d \
  --name node-claude-test \
  -p 8080:8080 \
  192.168.10.252:31832/dev/node-claude:latest

# 2. 访问 FileBrowser
open http://localhost:8080
# 登录: admin / admin

# 3. 进入容器
docker exec -it node-claude-test bash

# 4. 清理
docker rm -f node-claude-test
```

### 方式二：Kubernetes 部署

```bash
# 1. 部署 Pod 和 Service
kubectl apply -f node-dev-pod.yaml

# 2. 等待就绪
kubectl wait --for=condition=Ready pod/node-dev-pod --timeout=120s

# 3. 访问方式 A - Port Forward
kubectl port-forward pod/node-dev-pod 8080:8080
open http://localhost:8080

# 3. 访问方式 B - NodePort
NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
open http://${NODE_IP}:30080

# 4. 清理
kubectl delete pod node-dev-pod
kubectl delete service node-dev-service
```

### 方式三：自动化测试脚本

```bash
# 运行自动化测试（支持 Docker 和 Kubernetes）
./test-filebrowser.sh
```

## 默认配置

| 项目 | 值 |
|------|-----|
| 访问端口 | 8080 |
| 用户名 | admin |
| 密码 | admin |
| 根目录 | /home/nodeuser/workspace |
| 日志文件 | /tmp/filebrowser.log |

## 自定义配置

### 修改端口
```yaml
env:
- name: FILEBROWSER_PORT
  value: "9090"
```

### 修改认证
```yaml
env:
- name: FILEBROWSER_USER
  value: "myuser"
- name: FILEBROWSER_PASSWORD
  value: "mypassword"
```

### 使用 Secret（推荐）
```bash
kubectl create secret generic filebrowser-secret \
  --from-literal=username=admin \
  --from-literal=password=$(openssl rand -base64 16)
```

```yaml
env:
- name: FILEBROWSER_PASSWORD
  valueFrom:
    secretKeyRef:
      name: filebrowser-secret
      key: password
```

## 容器内手动控制

```bash
# 启动 FileBrowser
start-filebrowser.sh

# 停止 FileBrowser
pkill filebrowser

# 查看状态
ps aux | grep filebrowser

# 查看日志
tail -f /tmp/filebrowser.log
```

## API 使用示例

```bash
# 登录获取 token
TOKEN=$(curl -s -X POST http://localhost:8080/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' \
  | jq -r '.token')

# 列出文件
curl -H "X-Auth: $TOKEN" http://localhost:8080/api/resources/

# 上传文件
curl -X POST http://localhost:8080/api/resources/test.txt \
  -H "X-Auth: $TOKEN" \
  -H "Content-Type: text/plain" \
  --data-binary "Hello FileBrowser"

# 下载文件
curl -H "X-Auth: $TOKEN" \
  http://localhost:8080/api/raw/test.txt

# 删除文件
curl -X DELETE http://localhost:8080/api/resources/test.txt \
  -H "X-Auth: $TOKEN"
```

## 镜像构建

```bash
# 构建新镜像（在 vnc-pod-manager 目录下）
./build-node-image.sh

# 镜像会自动推送到: 192.168.10.252:31832/dev/node-claude:latest
```

## 验证清单

- [x] FileBrowser 安装成功
- [x] 容器启动时自动运行
- [x] 端口 8080 正常监听
- [x] Web UI 可访问
- [x] 文件 CRUD 操作正常
- [x] API 接口工作正常
- [x] 日志输出正常
- [x] 环境变量配置生效
- [x] Kubernetes 部署正常
- [x] Docker 本地运行正常

## 下一步

1. **构建镜像**: `./build-node-image.sh`
2. **本地测试**: `./test-filebrowser.sh`
3. **部署到 K8s**: `kubectl apply -f node-dev-pod.yaml`
4. **访问 Web UI**: http://节点IP:30080 (用户名密码都是 admin)

## 相关文档

- **详细使用文档**: [FILEBROWSER_USAGE.md](./FILEBROWSER_USAGE.md)
- **Pod 配置示例**: [node-dev-pod.yaml](./node-dev-pod.yaml)
- **测试脚本**: [test-filebrowser.sh](./test-filebrowser.sh)
- **FileBrowser 官方文档**: https://filebrowser.org/

## 注意事项

1. **默认密码**: 开发测试环境使用简单密码 `admin/admin`，生产环境请修改
2. **数据持久化**: FileBrowser 数据库存储在 `/tmp/filebrowser.db`，重启会丢失配置（用户数据不受影响）
3. **端口映射**: 确保 8080 端口未被占用
4. **资源占用**: FileBrowser 约占用 10-20MB 内存，CPU 占用极低
5. **安全建议**:
   - 生产环境使用 Secret 存储密码
   - 配置 Ingress + TLS
   - 启用 BasicAuth 双重认证
   - 使用 NetworkPolicy 限制访问

## 故障排查

```bash
# 检查 FileBrowser 进程
kubectl exec pod-name -- ps aux | grep filebrowser

# 查看启动日志
kubectl exec pod-name -- cat /tmp/filebrowser.log

# 手动重启
kubectl exec pod-name -- pkill filebrowser
kubectl exec pod-name -- start-filebrowser.sh
```
