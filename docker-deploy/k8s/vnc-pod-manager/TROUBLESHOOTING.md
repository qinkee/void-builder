# OnlyOffice 访问问题解决方案

## 问题诊断

### 当前错误
```
无法加载 OnlyOffice API。请检查网络连接或联系管理员。
服务地址: http://onlyoffice.vnc-system.svc.cluster.local:9980/web-apps/apps/api/documents/api.js
```

### 原因分析
1. **地址错误（已修复）**：后端现在会返回公网地址
2. **防火墙阻止**：NodePort 30980 无法从公网访问
3. **浏览器限制**：无法访问 Kubernetes 集群内部 DNS

---

## 解决方案

### 🎯 方案 1：临时本地测试（快速验证功能）

**适用场景**：快速测试功能是否正常

**步骤**：

1. 运行配置脚本
```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager
./setup-local-test.sh
```

2. 启动端口转发（保持此终端运行）
```bash
kubectl port-forward -n vnc-system svc/onlyoffice 9980:9980
```

3. 在另一个终端启动 happy 应用
```bash
cd /Users/david/ThinkgsProjects/shadan/happy
yarn web
```

4. 测试 Office 文件预览

5. **测试完成后恢复配置**
```bash
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://vnc.service.thinkgs.cn:30980",
    "API_BASE_URL": "http://vnc-manager-api-service.vnc-system.svc.cluster.local:8000"
  }
}'
kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

**优点**：
- ✅ 快速验证功能
- ✅ 无需修改云服务器配置

**缺点**：
- ❌ 仅用于本地测试
- ❌ 需要保持 port-forward 运行
- ❌ 无法远程访问

---

### 🎯 方案 2：开放防火墙端口（推荐生产环境）

**适用场景**：正式部署，需要从任何位置访问

**步骤**：

#### 2.1 检查当前防火墙规则

登录云服务器检查：
```bash
# 检查 iptables 规则
sudo iptables -L -n -v | grep 30980

# 或检查 firewalld
sudo firewall-cmd --list-ports
```

#### 2.2 添加防火墙规则

**如果使用 iptables**：
```bash
# 允许 30980 端口
sudo iptables -A INPUT -p tcp --dport 30980 -j ACCEPT

# 保存规则
sudo service iptables save  # CentOS/RHEL
# 或
sudo iptables-save > /etc/iptables/rules.v4  # Ubuntu/Debian
```

**如果使用 firewalld**：
```bash
# 添加端口
sudo firewall-cmd --permanent --add-port=30980/tcp

# 重载配置
sudo firewall-cmd --reload

# 验证
sudo firewall-cmd --list-ports
```

**如果使用云服务商安全组**（阿里云/腾讯云/AWS等）：

1. 登录云服务商控制台
2. 找到你的 ECS/CVM 实例
3. 进入"安全组"设置
4. 添加入站规则：
   - 协议：TCP
   - 端口范围：30980
   - 授权对象：0.0.0.0/0（或限制为特定 IP）
5. 保存并应用

#### 2.3 验证端口开放

```bash
# 从本地测试
curl -I http://vnc.service.thinkgs.cn:30980/healthcheck

# 预期输出：HTTP/1.1 200 OK
```

#### 2.4 无需修改应用配置

ConfigMap 已经配置正确，端口开放后直接可用：
```bash
# 查看当前配置
kubectl get configmap vnc-manager-config -n vnc-system -o jsonpath='{.data.ONLYOFFICE_PUBLIC_URL}'
# 输出应该是：http://vnc.service.thinkgs.cn:30980
```

**优点**：
- ✅ 可以从任何位置访问
- ✅ 无需额外组件
- ✅ 配置简单

**缺点**：
- ⚠️ 需要云服务器权限
- ⚠️ 直接暴露端口到公网

---

### 🎯 方案 3：配置 Ingress（企业级方案）

**适用场景**：已有 Ingress Controller，需要统一入口和 HTTPS

**前提**：集群已安装 Nginx Ingress Controller 或 Traefik

**步骤**：

#### 3.1 部署 Ingress
```bash
kubectl apply -f k8s/onlyoffice-ingress.yaml
```

#### 3.2 配置 DNS（可选）

添加 A 记录：
```
onlyoffice.vnc.service.thinkgs.cn -> 你的服务器公网 IP
```

或使用主域名的子路径。

#### 3.3 更新 ConfigMap
```bash
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://onlyoffice.vnc.service.thinkgs.cn"
  }
}'

kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

#### 3.4 （可选）配置 HTTPS

创建 TLS Secret：
```bash
kubectl create secret tls onlyoffice-tls \
  --cert=path/to/tls.crt \
  --key=path/to/tls.key \
  -n vnc-system
```

更新 Ingress 添加 TLS 配置：
```yaml
spec:
  tls:
  - hosts:
    - onlyoffice.vnc.service.thinkgs.cn
    secretName: onlyoffice-tls
```

**优点**：
- ✅ 统一入口管理
- ✅ 支持 HTTPS
- ✅ 可以配置访问控制
- ✅ 更安全

**缺点**：
- ❌ 需要 Ingress Controller
- ❌ 配置较复杂

---

## 推荐步骤

### 阶段 1：验证功能（今天）
使用**方案 1（本地测试）**快速验证集成是否正常工作

### 阶段 2：开放访问（本周）
使用**方案 2（防火墙）**让服务对外可用

### 阶段 3：生产优化（可选）
使用**方案 3（Ingress + HTTPS）**提升安全性

---

## 故障排查

### 问题：kubectl 命令无权限

**现象**：
```
error: the server doesn't have a resource type "deployment"
```

**解决**：
检查 kubeconfig 和 RBAC 权限：
```bash
# 检查当前上下文
kubectl config current-context

# 检查服务账号权限
kubectl auth can-i get deployments -n vnc-system
```

### 问题：端口转发断开

**现象**：
```
error: lost connection to pod
```

**解决**：
重新启动 port-forward，添加 `--address 0.0.0.0` 允许远程访问：
```bash
kubectl port-forward -n vnc-system svc/onlyoffice 9980:9980 --address 0.0.0.0
```

### 问题：防火墙规则不生效

**检查步骤**：
1. 确认规则已添加
2. 确认规则已保存
3. 检查云服务商安全组
4. 测试从外部访问：`telnet vnc.service.thinkgs.cn 30980`

---

## 当前配置状态

### ConfigMap 配置
```yaml
ONLYOFFICE_PUBLIC_URL: http://vnc.service.thinkgs.cn:30980
ONLYOFFICE_URL: http://onlyoffice.vnc-system.svc.cluster.local:9980
API_BASE_URL: http://vnc-manager-api-service.vnc-system.svc.cluster.local:8000
```

### 服务信息
- **内部地址**：`onlyoffice.vnc-system.svc.cluster.local:9980`
- **外部地址**：`vnc.service.thinkgs.cn:30980` （需要开放防火墙）
- **NodePort**：30980

---

## 下一步

1. **选择一个方案**并执行
2. **测试验证**：双击 Office 文件应该正常打开编辑器
3. **反馈结果**：如有问题提供浏览器控制台错误信息

如果需要帮助，请提供：
- 选择的方案
- 执行的命令
- 遇到的错误信息（截图或复制完整错误）
