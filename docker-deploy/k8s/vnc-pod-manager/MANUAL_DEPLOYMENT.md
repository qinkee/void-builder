# OnlyOffice Ingress 部署问题分析和解决方案

## 当前状态总结

### ✅ 已确认正常的部分
1. **OnlyOffice Pod**：运行正常（Running 13天）
2. **OnlyOffice Service**：完全正常
   - 端口 80：返回 308 重定向到 `/welcome/`
   - API JS文件：返回 200 OK（64KB）
3. **DNS 解析**：正确解析到 124.223.206.45
4. **后端配置**：ConfigMap 已更新为使用 Ingress 域名

### ❌ 问题定位
**Ingress 路由不工作**：Ingress Controller 返回 404，无法将请求路由到 OnlyOffice Service

### 🔍 诊断结果

从集群内部测试：
```bash
$ curl -I http://onlyoffice.vnc-system.svc.cluster.local/
HTTP/1.1 308 Permanent Redirect
Location: http://onlyoffice.vnc-system.svc.cluster.local/welcome/

$ curl -I http://onlyoffice.vnc-system.svc.cluster.local/web-apps/apps/api/documents/api.js
HTTP/1.1 200 OK
Content-Length: 64314
```

通过 Ingress 测试：
```bash
$ curl -I http://onlyoffice.vnc.service.thinkgs.cn/
HTTP/1.1 404 Not Found
Server: openresty  # Ingress Controller 返回的
```

**结论**：Service 100% 正常，但 Ingress 路由配置有问题。

---

## 🛠️ 解决方案（需手动执行）

由于 kubectl 权限限制，需要在有完整权限的服务器上执行：

### 步骤 1：登录到 Kubernetes 主节点

```bash
ssh root@192.168.10.180  # 或你的主节点 IP
```

### 步骤 2：删除现有 Ingress（清理环境）

```bash
kubectl delete ingress onlyoffice-ingress -n vnc-system
kubectl delete ingress onlyoffice-test -n vnc-system  # 如果存在
```

### 步骤 3：应用最新的 Ingress 配置

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: onlyoffice-ingress
  namespace: vnc-system
  annotations:
    nginx.ingress.kubernetes.io/ssl-redirect: "false"
    nginx.ingress.kubernetes.io/proxy-body-size: "500m"
    nginx.ingress.kubernetes.io/proxy-read-timeout: "3600"
    nginx.ingress.kubernetes.io/proxy-send-timeout: "3600"
    nginx.ingress.kubernetes.io/proxy-connect-timeout: "600"
    nginx.ingress.kubernetes.io/websocket-services: "onlyoffice"
    nginx.ingress.kubernetes.io/proxy-http-version: "1.1"
    nginx.ingress.kubernetes.io/enable-cors: "true"
    nginx.ingress.kubernetes.io/cors-allow-origin: "*"
    nginx.ingress.kubernetes.io/cors-allow-methods: "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    nginx.ingress.kubernetes.io/cors-allow-headers: "DNT,X-CustomHeader,Keep-Alive,User-Agent,X-Requested-With,If-Modified-Since,Cache-Control,Content-Type,Authorization"
    nginx.ingress.kubernetes.io/configuration-snippet: |
      proxy_set_header Upgrade \$http_upgrade;
      proxy_set_header Connection "upgrade";
      proxy_set_header X-Forwarded-Proto \$scheme;
      proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
spec:
  ingressClassName: nginx
  rules:
  - host: onlyoffice.vnc.service.thinkgs.cn
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: onlyoffice
            port:
              number: 80
EOF
```

### 步骤 4：验证 Ingress 创建

```bash
kubectl get ingress -n vnc-system
# 应该看到 onlyoffice-ingress

kubectl describe ingress onlyoffice-ingress -n vnc-system
# 检查 Rules 和 Backend 配置
```

### 步骤 5：检查 Ingress Controller 日志

```bash
# 查看 Ingress Controller Pod
kubectl get pods -n ingress-nginx -l app.kubernetes.io/component=controller

# 查看日志（替换为实际 Pod 名称）
kubectl logs -n ingress-nginx <controller-pod-name> --tail=100 | grep onlyoffice
```

### 步骤 6：测试访问

```bash
# 等待 30 秒让配置生效
sleep 30

# 测试访问
curl -I http://onlyoffice.vnc.service.thinkgs.cn/

# 应该返回 308 或 200，而不是 404
```

---

## 🐛 可能的问题和排查

### 问题 1：Still 404

**可能原因**：Ingress Controller 配置缓存

**解决**：
```bash
# 重启 Ingress Controller
kubectl rollout restart deployment -n ingress-nginx <ingress-controller-name>
```

### 问题 2：Ingress ADDRESS 为空

**可能原因**：Ingress Controller 未就绪

**解决**：
```bash
# 检查 Ingress Controller 状态
kubectl get pods -n ingress-nginx

# 查看 Service
kubectl get svc -n ingress-nginx
```

### 问题 3：域名解析问题

**验证**：
```bash
# 从集群内测试域名
kubectl run test-dns --image=curlimages/curl --rm -i --restart=Never -n vnc-system -- \
  curl -H "Host: onlyoffice.vnc.service.thinkgs.cn" -I http://onlyoffice/
```

---

## 📋 检查清单

手动执行后，验证以下项目：

- [ ] Ingress 已创建：`kubectl get ingress -n vnc-system`
- [ ] Ingress 有 ADDRESS：检查 `ADDRESS` 列不为空
- [ ] Service 端点正常：`kubectl get endpoints onlyoffice -n vnc-system`
- [ ] HTTP 测试通过：`curl -I http://onlyoffice.vnc.service.thinkgs.cn/`
- [ ] API JS 可访问：`curl -I http://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js`

---

## 🎯 测试 happy 应用

一旦 HTTP 测试返回 308/200/302（而不是 404），立即测试：

```bash
cd /Users/david/ThinkgsProjects/shadan/happy
yarn web
```

在文件树中双击 Office 文件，应该会打开 OnlyOffice 编辑器。

---

## 📞 如果仍然失败

提供以下信息：

```bash
# 收集诊断信息
kubectl get ingress -n vnc-system -o yaml > ingress.yaml
kubectl describe ingress onlyoffice-ingress -n vnc-system > ingress-describe.txt
kubectl logs -n ingress-nginx <controller-pod> --tail=200 > controller-logs.txt
kubectl get endpoints onlyoffice -n vnc-system -o yaml > endpoints.yaml

# 测试
curl -v http://onlyoffice.vnc.service.thinkgs.cn/ > curl-test.txt 2>&1
```

发送这些文件以便进一步诊断。

---

## 🔄 备选方案：使用 NodePort（临时）

如果 Ingress 持续有问题，可以临时使用 NodePort：

```bash
# 更新后端配置
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://vnc.service.thinkgs.cn:30980"
  }
}'

# 重启 API
kubectl rollout restart deployment vnc-manager-api -n vnc-system

# 开放防火墙端口 30980
sudo iptables -A INPUT -p tcp --dport 30980 -j ACCEPT
sudo service iptables save
```

然后测试：`http://vnc.service.thinkgs.cn:30980`

---

## 📝 最终配置文件

完整的 Ingress 配置已保存在：
```
/Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager/k8s/onlyoffice-ingress.yaml
```

Service 配置（端口已改为 80）：
```
/Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager/k8s/onlyoffice-deployment.yaml
```
