# OnlyOffice NodePort 部署方案

## 方案说明

由于 NPM 服务器无法访问 Ingress Controller 网段 (10.233.105.35)，改用 **NodePort** 方式暴露 OnlyOffice 服务。

### 架构对比

**原方案（Ingress）:**
```
Browser → NPM (124.223.206.45) → Ingress Controller (10.233.105.35) ❌ 网络不通
```

**新方案（NodePort）:**
```
Browser → NPM (124.223.206.45) → Node Worker (192.168.10.181:30980) ✅ 网络畅通
```

---

## 快速配置

### 步骤 1: 在 K8s 服务器上部署 NodePort

```bash
# SSH 登录到 K8s 主节点
ssh root@192.168.10.180

# 执行配置脚本
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager
chmod +x enable-onlyoffice-nodeport.sh
./enable-onlyoffice-nodeport.sh
```

或者手动执行：

```bash
# 1. 创建 NodePort Service
kubectl apply -f - <<EOF
apiVersion: v1
kind: Service
metadata:
  name: onlyoffice-nodeport
  namespace: vnc-system
  labels:
    app: onlyoffice
spec:
  type: NodePort
  ports:
  - name: http
    port: 80
    targetPort: 80
    nodePort: 30980
    protocol: TCP
  selector:
    app: onlyoffice
EOF

# 2. 验证 Service 创建成功
kubectl get svc onlyoffice-nodeport -n vnc-system

# 3. 测试内网访问
curl -I http://192.168.10.181:30980/
curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js

# 4. 更新后端配置
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://192.168.10.181:30980"
  }
}'

# 5. 重启 API
kubectl rollout restart deployment vnc-manager-api -n vnc-system
kubectl rollout status deployment vnc-manager-api -n vnc-system
```

---

## 步骤 2: NPM 配置（外网访问）

### 选项 A: 直接 NodePort（推荐用于内网测试）

如果只需要内网访问，直接使用：
```
http://192.168.10.181:30980
```

### 选项 B: 通过 NPM 代理（外网访问）

在 NPM 中配置：

#### Proxy Host 设置
- **Domain Names**: `onlyoffice.vnc.service.thinkgs.cn`
- **Scheme**: `http`
- **Forward Hostname/IP**: `192.168.10.181`
- **Forward Port**: `30980`
- **Cache Assets**: ❌ 禁用
- **Block Common Exploits**: ✅ 启用
- **Websockets Support**: ✅ **必须启用**

#### SSL 设置
- **Force SSL**: ✅ 启用
- **HTTP/2 Support**: ✅ 启用
- **HSTS Enabled**: ✅ 启用
- **SSL Certificate**: Let's Encrypt
  - Domain: `onlyoffice.vnc.service.thinkgs.cn`

#### Custom Nginx Configuration
```nginx
# 大文件上传支持
client_max_body_size 500m;

# 长连接超时
proxy_connect_timeout 600;
proxy_send_timeout 3600;
proxy_read_timeout 3600;

# 标准代理头
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;

# WebSocket 支持
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection $connection_upgrade;

# 禁用缓冲
proxy_buffering off;
proxy_request_buffering off;
```

**重要**: 需要在 NPM 的 nginx.conf 主配置中添加（http 块）:
```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    '' close;
}
```

配置完成后，后端 ConfigMap 需要更新为：
```bash
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "https://onlyoffice.vnc.service.thinkgs.cn"
  }
}'
kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

---

## 验证测试

### 1. 内网测试

```bash
# 测试 NodePort 直接访问
curl -I http://192.168.10.181:30980/
# 预期: HTTP/1.1 308 或 302

curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js
# 预期: HTTP/1.1 200 OK, Content-Length: 64314
```

### 2. 外网测试（如果配置了 NPM）

```bash
# 测试 NPM 代理
curl -I https://onlyoffice.vnc.service.thinkgs.cn/
# 预期: HTTP/2 308 或 302

curl -I https://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js
# 预期: HTTP/2 200 OK
```

### 3. Happy 应用测试

```bash
cd /Users/david/ThinkgsProjects/shadan/happy
yarn web
```

在浏览器中：
1. 登录应用
2. 进入工作区文件树
3. 双击任意 Office 文件 (.docx, .xlsx, .pptx)
4. 应该打开 OnlyOffice 编辑器

---

## 端口防火墙配置

如果外网 NPM 服务器需要直接访问 NodePort (30980)，需要在 K8s 节点上开放端口：

```bash
# 在 node-181 (192.168.10.181) 上执行
sudo firewall-cmd --zone=public --add-port=30980/tcp --permanent
sudo firewall-cmd --reload

# 验证端口开放
sudo firewall-cmd --list-ports | grep 30980
```

---

## 故障排查

### 问题 1: NodePort 无法访问

**检查 Service:**
```bash
kubectl get svc onlyoffice-nodeport -n vnc-system
# 确认 TYPE=NodePort, PORTS 包含 30980
```

**检查 Pod:**
```bash
kubectl get pods -n vnc-system -l app=onlyoffice
# 确认状态为 Running
```

**检查端口监听:**
```bash
# 在任意 worker 节点执行
sudo netstat -tulpn | grep 30980
# 应该看到 kube-proxy 在监听
```

### 问题 2: NPM 代理失败

**检查网络连通性:**
```bash
# 在 NPM 服务器 (124.223.206.45) 上执行
curl -I http://192.168.10.181:30980/
# 如果超时或拒绝连接，检查：
# 1. 防火墙规则
# 2. 路由配置
# 3. 网络策略
```

### 问题 3: WebSocket 连接失败

**检查浏览器开发者工具:**
1. F12 → Network → WS (WebSocket)
2. 查看是否有 WebSocket 连接且状态为 "101 Switching Protocols"
3. 如果失败，检查 NPM 的 WebSocket 配置

---

## 优缺点对比

### NodePort 方案
**优点:**
- ✅ 配置简单
- ✅ 不依赖 Ingress Controller
- ✅ NPM 服务器可以直接访问 (192.168.10.181:30980)
- ✅ 适合小规模部署

**缺点:**
- ❌ 端口范围固定 (30000-32767)
- ❌ 每个 Node 都会监听端口（资源消耗）
- ❌ 如果 Pod 调度到其他 Node，仍然可以通过任意 Node IP 访问（这是优点也是缺点）

### Ingress 方案
**优点:**
- ✅ 标准端口 (80/443)
- ✅ 统一入口点
- ✅ 更好的负载均衡
- ✅ 企业级方案

**缺点:**
- ❌ 需要 Ingress Controller
- ❌ 本例中 NPM 网络不通

---

## 推荐配置

**场景 1: 仅内网访问**
```
后端配置: ONLYOFFICE_PUBLIC_URL=http://192.168.10.181:30980
直接访问: http://192.168.10.181:30980
```

**场景 2: 需要外网访问（通过 NPM）**
```
后端配置: ONLYOFFICE_PUBLIC_URL=https://onlyoffice.vnc.service.thinkgs.cn
NPM 转发: onlyoffice.vnc.service.thinkgs.cn → 192.168.10.181:30980
外网访问: https://onlyoffice.vnc.service.thinkgs.cn
```

**场景 3: 需要外网访问（不用 NPM，直接开放端口）**
```bash
# 在外网服务器 (124.223.206.45) 添加端口转发
iptables -t nat -A PREROUTING -p tcp --dport 9830 -j DNAT --to-destination 192.168.10.181:30980
iptables -t nat -A POSTROUTING -j MASQUERADE

# 后端配置
ONLYOFFICE_PUBLIC_URL=http://vnc.service.thinkgs.cn:9830
```

---

## 下一步

1. **执行配置脚本**: `./enable-onlyoffice-nodeport.sh`
2. **测试内网访问**: `curl http://192.168.10.181:30980/`
3. **测试 Happy 应用**: 双击 Office 文件
4. **（可选）配置 NPM**: 如需外网访问

---

**配置日期**: 2025-12-05
**方案版本**: NodePort 1.0
