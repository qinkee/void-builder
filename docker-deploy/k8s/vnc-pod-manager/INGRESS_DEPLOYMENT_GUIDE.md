# OnlyOffice Ingress 企业级部署指南

## ✅ 部署完成

### 已完成的工作

1. ✅ **创建 Ingress 资源**：`onlyoffice-ingress`
2. ✅ **配置域名**：`onlyoffice.vnc.service.thinkgs.cn`
3. ✅ **DNS 已就绪**：域名解析到 `124.223.206.45`
4. ✅ **更新后端配置**：ConfigMap 已更新为使用 Ingress 域名
5. ✅ **重启 API 服务**：新配置已生效

### Ingress 信息

```yaml
域名: onlyoffice.vnc.service.thinkgs.cn
地址: 192.168.10.181, 192.168.10.182
协议: HTTP (可升级为 HTTPS)
```

---

## 🔍 部署验证

### 步骤 1：检查 OnlyOffice Pod 状态

```bash
export KUBECONFIG=~/.kube/config-k8s-remote

# 检查 Pod 运行状态
kubectl get pods -n vnc-system -l app=onlyoffice

# 预期输出：
# NAME                          READY   STATUS    RESTARTS   AGE
# onlyoffice-xxxxxxxxxx-xxxxx   1/1     Running   0          XXm
```

**如果 Pod 不是 Running 状态**：

```bash
# 查看 Pod 详情
kubectl describe pod -n vnc-system -l app=onlyoffice

# 查看日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=100
```

**常见问题**：
- **ImagePullBackOff**：镜像拉取失败，检查网络或镜像地址
- **CrashLoopBackOff**：容器启动失败，查看日志排查
- **Pending**：资源不足或节点调度问题

### 步骤 2：检查 Service 端点

```bash
# 检查 Service 是否有后端 Pod
kubectl get endpoints onlyoffice -n vnc-system

# 预期输出：
# NAME         ENDPOINTS                       AGE
# onlyoffice   10.233.xx.xx:80,10.233.xx.xx:80   XXd
```

如果 ENDPOINTS 为空，说明 Service 没有找到匹配的 Pod。

### 步骤 3：测试 Ingress 访问

```bash
# 测试域名访问
curl -I http://onlyoffice.vnc.service.thinkgs.cn/

# 预期输出：HTTP/1.1 200 OK 或 302 Found
# 如果是 404：OnlyOffice 服务可能未启动
# 如果是 502/503：OnlyOffice Pod 不健康
```

### 步骤 4：测试 OnlyOffice API

```bash
# 测试 JS API 文件
curl -I http://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js

# 预期输出：HTTP/1.1 200 OK
# Content-Type: application/javascript
```

### 步骤 5：测试 happy 应用集成

1. 启动 happy 应用：
```bash
cd /Users/david/ThinkgsProjects/shadan/happy
yarn web
```

2. 在文件树中双击 Office 文件（.docx, .xlsx, .pptx）

3. **预期行为**：
   - ✅ 新窗口打开
   - ✅ 显示加载动画
   - ✅ OnlyOffice 编辑器加载成功
   - ✅ 可以查看和编辑文件

---

## 🐛 故障排查

### 问题 1：Ingress 返回 404

**症状**：
```
HTTP/1.1 404 Not Found
Server: openresty
```

**可能原因**：
1. OnlyOffice Pod 未运行
2. OnlyOffice 服务启动中（首次启动需要 3-5 分钟）
3. Service 端口配置错误

**解决方法**：

```bash
# 1. 检查 Pod 状态
kubectl get pods -n vnc-system -l app=onlyoffice

# 2. 等待 Pod 完全就绪（查看 READY 列应为 1/1）
kubectl wait --for=condition=ready pod -l app=onlyoffice -n vnc-system --timeout=300s

# 3. 检查 Pod 日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=50

# 4. 重启 OnlyOffice Deployment（如果需要）
kubectl rollout restart deployment onlyoffice -n vnc-system
```

### 问题 2：Ingress 返回 502/503

**症状**：
```
HTTP/1.1 502 Bad Gateway
或
HTTP/1.1 503 Service Unavailable
```

**可能原因**：
1. OnlyOffice Pod 未就绪
2. 健康检查失败
3. 后端 Service 无可用端点

**解决方法**：

```bash
# 1. 检查 Pod 健康状态
kubectl get pods -n vnc-system -l app=onlyoffice -o wide

# 2. 检查健康检查配置
kubectl describe pod -n vnc-system -l app=onlyoffice | grep -A 10 "Liveness\|Readiness"

# 3. 临时禁用健康检查进行调试（修改 deployment）
# 或增加 initialDelaySeconds 给服务更多启动时间
```

### 问题 3：浏览器无法加载编辑器

**症状**：
前端错误提示：
```
无法加载 OnlyOffice API。请检查网络连接或联系管理员。
服务地址: http://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js
```

**解决方法**：

```bash
# 1. 从浏览器所在机器测试
curl http://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js

# 2. 检查浏览器控制台网络标签
# - 如果是 CORS 错误：检查 Ingress CORS 配置
# - 如果是超时：检查网络连接和防火墙

# 3. 验证后端 API 配置
kubectl get configmap vnc-manager-config -n vnc-system -o jsonpath='{.data.ONLYOFFICE_PUBLIC_URL}'
# 应该输出：http://onlyoffice.vnc.service.thinkgs.cn
```

### 问题 4：WebSocket 连接失败

**症状**：
OnlyOffice 加载成功但协作编辑功能异常

**解决方法**：

检查 Ingress WebSocket 配置：
```bash
kubectl get ingress onlyoffice-ingress -n vnc-system -o yaml | grep -i websocket

# 应该包含：
# nginx.ingress.kubernetes.io/websocket-services: onlyoffice
```

---

## 🚀 性能优化

### 1. 调整超时设置

如果编辑大文件时超时，增加超时时间：

```bash
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "nginx.ingress.kubernetes.io/proxy-read-timeout": "7200",
      "nginx.ingress.kubernetes.io/proxy-send-timeout": "7200"
    }
  }
}'
```

### 2. 调整上传大小限制

如果上传大文件失败：

```bash
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "nginx.ingress.kubernetes.io/proxy-body-size": "1000m"
    }
  }
}'
```

### 3. 启用缓存

提升静态资源加载速度：

```bash
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "nginx.ingress.kubernetes.io/server-snippet": "location ~* \\.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf)$ { expires 1y; add_header Cache-Control \"public, immutable\"; }"
    }
  }
}'
```

---

## 🔒 安全加固

### 1. 配置 HTTPS

#### 方式 A：使用 cert-manager 自动签发证书

```bash
# 1. 安装 cert-manager（如果未安装）
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml

# 2. 创建 ClusterIssuer
cat <<EOF | kubectl apply -f -
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: your-email@example.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: nginx
EOF

# 3. 更新 Ingress 添加 TLS
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "cert-manager.io/cluster-issuer": "letsencrypt-prod",
      "nginx.ingress.kubernetes.io/ssl-redirect": "true"
    }
  },
  "spec": {
    "tls": [
      {
        "hosts": ["onlyoffice.vnc.service.thinkgs.cn"],
        "secretName": "onlyoffice-tls"
      }
    ]
  }
}'

# 4. 更新 ConfigMap 使用 HTTPS
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "https://onlyoffice.vnc.service.thinkgs.cn"
  }
}'

kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

#### 方式 B：使用自签名证书

```bash
# 1. 创建自签名证书
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout tls.key -out tls.crt \
  -subj "/CN=onlyoffice.vnc.service.thinkgs.cn"

# 2. 创建 Secret
kubectl create secret tls onlyoffice-tls \
  --cert=tls.crt --key=tls.key \
  -n vnc-system

# 3. 更新 Ingress
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "spec": {
    "tls": [
      {
        "hosts": ["onlyoffice.vnc.service.thinkgs.cn"],
        "secretName": "onlyoffice-tls"
      }
    ]
  }
}'
```

### 2. 限制访问来源

仅允许特定 IP 访问：

```bash
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "nginx.ingress.kubernetes.io/whitelist-source-range": "1.2.3.4/32,5.6.7.8/24"
    }
  }
}'
```

### 3. 启用基本认证

添加用户名密码保护：

```bash
# 1. 创建密码文件
htpasswd -c auth admin

# 2. 创建 Secret
kubectl create secret generic onlyoffice-basic-auth \
  --from-file=auth -n vnc-system

# 3. 更新 Ingress
kubectl patch ingress onlyoffice-ingress -n vnc-system --type merge -p '{
  "metadata": {
    "annotations": {
      "nginx.ingress.kubernetes.io/auth-type": "basic",
      "nginx.ingress.kubernetes.io/auth-secret": "onlyoffice-basic-auth",
      "nginx.ingress.kubernetes.io/auth-realm": "OnlyOffice Authentication Required"
    }
  }
}'
```

---

## 📊 监控和日志

### 查看 Ingress 访问日志

```bash
# 获取 Ingress Controller Pod
kubectl get pods -n ingress-nginx -l app.kubernetes.io/component=controller

# 查看访问日志
kubectl logs -n ingress-nginx -l app.kubernetes.io/component=controller --tail=100 | grep onlyoffice
```

### 查看 OnlyOffice 日志

```bash
# 实时查看日志
kubectl logs -n vnc-system -l app=onlyoffice -f

# 查看最近错误
kubectl logs -n vnc-system -l app=onlyoffice --tail=100 | grep -i error
```

### 监控资源使用

```bash
# 查看 Pod 资源使用
kubectl top pod -n vnc-system -l app=onlyoffice

# 查看节点资源使用
kubectl top nodes
```

---

## 📝 快速命令参考

```bash
# 设置环境变量
export KUBECONFIG=~/.kube/config-k8s-remote

# 查看 Ingress 状态
kubectl get ingress -n vnc-system

# 查看 OnlyOffice Pod 状态
kubectl get pods -n vnc-system -l app=onlyoffice

# 查看 OnlyOffice 日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=50

# 重启 OnlyOffice
kubectl rollout restart deployment onlyoffice -n vnc-system

# 重启 API 服务
kubectl rollout restart deployment vnc-manager-api -n vnc-system

# 查看配置
kubectl get configmap vnc-manager-config -n vnc-system -o yaml

# 测试访问
curl -I http://onlyoffice.vnc.service.thinkgs.cn/
```

---

## 🎯 下一步

1. **验证部署**：运行"部署验证"章节的所有步骤
2. **测试功能**：在 happy 应用中测试 Office 文件预览
3. **配置 HTTPS**（推荐）：使用 cert-manager 自动获取免费 SSL 证书
4. **监控运行**：定期检查日志和资源使用情况

---

## 🆘 获取帮助

如遇问题，请提供以下信息：

```bash
# 收集诊断信息
kubectl get pods -n vnc-system -l app=onlyoffice
kubectl get ingress -n vnc-system onlyoffice-ingress
kubectl logs -n vnc-system -l app=onlyoffice --tail=100
kubectl describe ingress onlyoffice-ingress -n vnc-system

# 测试访问
curl -v http://onlyoffice.vnc.service.thinkgs.cn/
```

附上浏览器控制台的完整错误日志。
