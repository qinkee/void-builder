# OnlyOffice 集成完成报告

## 📦 已完成的工作

### 1. 前端集成 (`happy` 项目)

#### 修改文件
- ✅ `sources/config/workspace.ts` - 添加 OnlyOffice 配置
- ✅ `sources/workspace/fileActions.ts` - 实现 Office 文件预览功能

#### 功能特性
- ✅ 双击 Office 文件（.docx, .xlsx, .pptx）自动打开 OnlyOffice 编辑器
- ✅ 动态脚本加载，避免浏览器跨域限制
- ✅ 使用后端 API 返回的服务地址，支持环境自适配
- ✅ 友好的加载动画和错误提示
- ✅ 失败时自动降级为文件下载
- ✅ 完整的错误处理和日志记录

### 2. 后端 API 修复

#### 修改文件
- ✅ `app/api/v1/office.py` - 修复 API 响应格式

#### 修复内容
API 端点 `/api/v1/office/preview-config` 现在返回：
```json
{
  "onlyoffice_url": "http://vnc.service.thinkgs.cn:30980",
  "config": {
    "documentType": "word",
    "document": { ... },
    "editorConfig": { ... }
  }
}
```

### 3. 新增配置文件
- ✅ `k8s/onlyoffice-ingress.yaml` - Ingress 配置模板
- ✅ `check-onlyoffice-access.sh` - 网络诊断脚本

---

## ❌ 当前问题

### 网络连接问题
**症状**：浏览器无法加载 OnlyOffice API
```
Failed to load resource: net::ERR_CONNECTION_TIMED_OUT
http://vnc.service.thinkgs.cn:30980/web-apps/apps/api/documents/api.js
```

**原因**：NodePort 30980 被防火墙/安全组阻止

**验证命令**：
```bash
curl -I http://vnc.service.thinkgs.cn:30980/healthcheck
# 超时 = 防火墙阻止
```

---

## 🛠️ 解决方案（三选一）

### 方案 1：开放防火墙端口 ⭐ 推荐（最简单）

在云服务器控制台添加安全组规则：
- **协议**：TCP
- **端口**：30980
- **源地址**：0.0.0.0/0（或限制 IP）

**优点**：
- 配置简单，立即生效
- 不需要修改 k8s 配置

**缺点**：
- 直接暴露端口到公网
- 需要云服务商权限

### 方案 2：配置 Ingress ⭐⭐ 推荐（生产环境）

**前提**：集群已安装 Ingress Controller（nginx/traefik）

**步骤**：

1. 部署 Ingress
```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager
kubectl apply -f k8s/onlyoffice-ingress.yaml
```

2. 配置 DNS（可选，使用独立域名）
```
onlyoffice.vnc.service.thinkgs.cn -> 你的服务器 IP
```

3. 更新后端配置
```bash
export KUBECONFIG=~/.kube/config-k8s-remote

kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://onlyoffice.vnc.service.thinkgs.cn"
  }
}'

# 重启 API 服务使配置生效
kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

**优点**：
- 统一入口，便于管理
- 支持 HTTPS（配置 TLS）
- 可以设置访问控制

**缺点**：
- 需要 Ingress Controller
- 配置稍复杂

### 方案 3：本地转发（仅用于测试）

**用于快速验证功能，不适合生产**

```bash
# 终端 1：保持端口转发
export KUBECONFIG=~/.kube/config-k8s-remote
kubectl port-forward -n vnc-system svc/onlyoffice 9980:9980

# 终端 2：临时修改配置
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://localhost:9980"
  }
}'

kubectl rollout restart deployment vnc-manager-api -n vnc-system
```

---

## 🧪 测试步骤

### 1. 检查服务状态
```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager
./check-onlyoffice-access.sh
```

### 2. 验证网络连接
```bash
# 测试 OnlyOffice 服务
curl -I http://vnc.service.thinkgs.cn:30980/healthcheck

# 预期输出：HTTP/1.1 200 OK
# 如果超时 = 需要开放防火墙
```

### 3. 测试前端集成

1. 启动 happy 应用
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

4. **如果失败**：
   - 查看浏览器控制台错误
   - 检查 `onlyoffice_url` 是否可访问
   - 检查后端 API 日志

---

## 📊 架构说明

### 数据流
```
[用户浏览器]
    ↓ 双击 Office 文件
[Happy 前端]
    ↓ 调用 /api/v1/office/preview-config
[后端 API]
    ↓ 返回 { onlyoffice_url, config }
[用户浏览器]
    ↓ 加载 OnlyOffice JS API
    ↓ 初始化编辑器
[OnlyOffice 服务] ← http://vnc.service.thinkgs.cn:30980
    ↓ 下载文件 /api/v1/office/download?token=xxx
[后端 API] → [K8s Pod 文件系统]
    ↓ 用户编辑文件
[OnlyOffice 服务]
    ↓ 保存回调 /api/v1/office/callback?token=xxx
[后端 API] → [K8s Pod 文件系统] 写入编辑后的文件
```

### 关键组件

| 组件 | 地址 | 说明 |
|------|------|------|
| OnlyOffice | `onlyoffice.vnc-system.svc.cluster.local:9980` | 集群内部 |
| OnlyOffice NodePort | `vnc.service.thinkgs.cn:30980` | 外部访问（需开放） |
| 后端 API | `api.vnc.service.thinkgs.cn/api/v1` | 已可访问 |
| Happy 前端 | 用户浏览器 | 需访问 OnlyOffice |

---

## 🔒 安全说明

### 已实现的安全措施
- ✅ 临时 JWT Token（2小时有效期）
- ✅ Pod 所有权验证
- ✅ 文件路径白名单验证
- ✅ XSS 防护（HTML 转义）

### 建议的额外措施
- 🔐 启用 HTTPS（配置 TLS 证书）
- 🔐 限制 OnlyOffice 访问源 IP
- 🔐 启用 OnlyOffice JWT 验证（可选）
- 🔐 配置 CORS 策略

---

## 📝 下一步

1. **立即**：选择一个解决方案开放 OnlyOffice 访问
2. **测试**：验证 Office 文件预览功能
3. **优化**（可选）：
   - 配置 HTTPS
   - 添加文件大小限制
   - 实现文件版本历史
   - 添加协作编辑功能

---

## 🆘 故障排查

### 问题：编辑器窗口显示"加载失败"

**检查步骤**：
1. 打开浏览器开发者工具（F12）
2. 查看 Console 标签的错误信息
3. 查看 Network 标签，检查 api.js 请求状态

**常见错误**：
- `ERR_CONNECTION_TIMED_OUT` → 防火墙阻止
- `404 Not Found` → OnlyOffice 服务未运行
- `CORS error` → 需要配置 CORS

### 问题：文件保存失败

**检查步骤**：
1. 查看后端 API 日志
```bash
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=100
```

2. 检查 OnlyOffice 回调配置
```bash
kubectl logs -n vnc-system -l app=onlyoffice --tail=100
```

---

## 联系支持

如有问题，提供以下信息：
- 浏览器控制台完整错误日志
- `check-onlyoffice-access.sh` 脚本输出
- 后端 API 日志（最近 100 行）
