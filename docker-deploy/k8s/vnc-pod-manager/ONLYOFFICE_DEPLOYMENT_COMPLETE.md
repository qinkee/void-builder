# OnlyOffice 部署完成 - 验证和测试指南

## 📋 部署状态总结

### ✅ 已完成的配置

1. **Kubernetes 集群配置**
   - OnlyOffice Pod: 运行正常 (Running 13天)
   - Service: 端口已改为标准 80 端口
   - Ingress: 企业级配置已部署 (WebSocket、CORS、大文件支持)
   - ConfigMap: 后端已配置 `ONLYOFFICE_PUBLIC_URL=https://onlyoffice.vnc.service.thinkgs.cn`

2. **后端 API 配置**
   - `/api/v1/office/preview-config` 端点返回正确的公网URL
   - 支持 JWT 认证 (使用 tokenKey)
   - 为每个文件生成2小时有效期的访问令牌
   - API 已重启并使用最新配置

3. **前端代码更新**
   - `fileActions.ts`: OnlyOffice 集成已启用
   - 支持 .docx、.xlsx、.pptx 文件预览和编辑
   - 动态加载 OnlyOffice API 脚本
   - 错误处理和降级机制 (失败时自动下载)

### 🔧 待完成的配置 (NPM)

**在 NPM 界面配置以下内容:**

#### Proxy Host 设置
- **Domain Names**: `onlyoffice.vnc.service.thinkgs.cn`
- **Scheme**: `http`
- **Forward Hostname/IP**: `10.233.105.35`
- **Forward Port**: `80`
- **Cache Assets**: ❌ 禁用
- **Block Common Exploits**: ✅ 启用
- **Websockets Support**: ✅ **必须启用** (关键配置)

#### SSL 设置
- **Force SSL**: ✅ 启用
- **HTTP/2 Support**: ✅ 启用
- **HSTS Enabled**: ✅ 启用
- **SSL Certificate**: Let's Encrypt (自动申请)
  - Domain: `onlyoffice.vnc.service.thinkgs.cn`

#### Custom Nginx Configuration (高级选项卡)
```nginx
# 大文件上传支持
client_max_body_size 500m;

# 长连接超时设置 (OnlyOffice 编辑会话可能很长)
proxy_connect_timeout 600;
proxy_send_timeout 3600;
proxy_read_timeout 3600;

# 标准代理头
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;

# WebSocket 支持 (协作编辑必需)
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection $connection_upgrade;

# 禁用缓冲 (提升实时性)
proxy_buffering off;
proxy_request_buffering off;
```

**重要提示**: 需要在 NPM 的 `nginx.conf` 主配置中添加 `map` 指令 (通常在 http 块中):
```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    '' close;
}
```

---

## 🧪 验证步骤

### 步骤 1: 验证 NPM HTTPS 访问

在**外网服务器 (124.223.206.45)** 或你的本地电脑执行:

```bash
# 测试 HTTPS 主页
curl -I https://onlyoffice.vnc.service.thinkgs.cn/

# 预期结果:
# HTTP/2 308 (重定向到 /welcome/)
# 或 HTTP/2 302/200
# 绝对不应该是 404

# 测试 OnlyOffice API JS 文件
curl -I https://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js

# 预期结果:
# HTTP/2 200 OK
# Content-Type: application/javascript
# Content-Length: 64314 (大约)
```

### 步骤 2: 浏览器测试 OnlyOffice 界面

在浏览器中访问:
```
https://onlyoffice.vnc.service.thinkgs.cn/welcome/
```

**预期结果**: 看到 OnlyOffice Document Server 欢迎页面

### 步骤 3: 测试 Happy 应用集成

```bash
# 进入 happy 项目目录
cd /Users/david/ThinkgsProjects/shadan/happy

# 启动 Web 应用
yarn web
```

**测试流程**:
1. 在浏览器中打开 happy 应用 (通常是 `http://localhost:19006`)
2. 登录到你的账户
3. 进入工作区 (Workspace) 文件树
4. **双击任意 Office 文件** (.docx、.xlsx 或 .pptx)

**预期结果**:
- 新窗口/标签页打开
- 显示 "正在加载编辑器..." 加载动画
- OnlyOffice 编辑器成功加载文件
- 可以查看和编辑文件内容
- 编辑后的内容自动保存

### 步骤 4: 测试编辑功能

1. **打开一个 .docx 文件**
2. 尝试编辑文本、修改格式
3. 等待几秒 (自动保存)
4. 关闭编辑器窗口
5. 重新双击同一文件
6. 验证修改已保存

---

## 🐛 故障排查

### 问题 1: curl 返回 404

**可能原因**: NPM 配置未生效或配置错误

**解决方法**:
1. 检查 NPM 中 Proxy Host 是否已保存
2. 检查 Forward IP 是否为 `10.233.105.35`
3. 检查 Forward Port 是否为 `80`
4. 重启 NPM 服务:
   ```bash
   # 在 NPM 服务器上
   docker restart nginx-proxy-manager  # 或你的 NPM 容器名
   ```

### 问题 2: HTTPS 证书无法申请

**可能原因**: DNS 未正确解析或 Let's Encrypt 速率限制

**解决方法**:
1. 验证 DNS 解析:
   ```bash
   nslookup onlyoffice.vnc.service.thinkgs.cn
   # 应该返回: 124.223.206.45
   ```
2. 如果 DNS 正确，等待几分钟后重试
3. 查看 NPM 日志: `docker logs nginx-proxy-manager`

### 问题 3: OnlyOffice 加载但显示错误

**可能原因**: WebSocket 连接失败

**验证方法**:
1. 打开浏览器开发者工具 (F12)
2. 切换到 Network 标签
3. 筛选 WS (WebSocket) 连接
4. 双击 Office 文件
5. 检查是否有 WebSocket 连接且状态为 "101 Switching Protocols"

**解决方法**:
- 确保 NPM 中 "Websockets Support" 已启用
- 确保 Custom Nginx Configuration 包含 WebSocket 配置
- 检查 `map $http_upgrade $connection_upgrade` 是否已添加

### 问题 4: 文件无法保存

**可能原因**: OnlyOffice 回调 URL 无法访问后端 API

**检查**:
```bash
# 在集群内测试后端 API
kubectl run test-api --image=curlimages/curl --rm -i -n vnc-system -- \
  curl -I https://api.vnc.service.thinkgs.cn/api/v1/office/callback

# 应该返回 405 (Method Not Allowed) 或其他非 404 响应
```

**解决方法**:
- 检查 API Ingress 配置
- 确保 `api.vnc.service.thinkgs.cn` 也在 NPM 中配置
- 查看后端日志: `kubectl logs -n vnc-system -l app=vnc-manager-api --tail=100`

### 问题 5: 双击文件后显示 "无法打开 Office 文件预览"

**排查步骤**:
1. **检查浏览器控制台**: F12 → Console 查看错误信息
2. **检查 Network 标签**: 找到失败的请求 (通常是红色的)
3. **常见错误和解决方法**:

   - **401 Unauthorized**: 用户未登录或 token 过期
     - 解决: 重新登录 happy 应用

   - **403 Forbidden**: 文件权限不足
     - 解决: 检查文件所有者和权限

   - **404 Not Found**: 文件不存在或路径错误
     - 解决: 验证文件路径是否正确

   - **500 Internal Server Error**: 后端错误
     - 解决: 查看后端日志
     ```bash
     kubectl logs -n vnc-system -l app=vnc-manager-api --tail=50
     ```

   - **CORS Error**: 跨域请求被阻止
     - 解决: 检查 OnlyOffice Ingress 的 CORS 配置
     ```bash
     kubectl describe ingress onlyoffice-ingress -n vnc-system | grep cors
     ```

---

## 📊 架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                         用户浏览器                                │
│                                                                 │
│  1. 访问 Happy App (https://your-app.com)                      │
│  2. 双击 Office 文件                                            │
│  3. 调用后端 API 获取 OnlyOffice 配置                          │
│  4. 新窗口加载 OnlyOffice 编辑器                               │
│                                                                 │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ HTTPS
                 │
┌────────────────▼────────────────────────────────────────────────┐
│           NPM (124.223.206.45:443)                              │
│                                                                 │
│  - SSL 终止 (Let's Encrypt)                                     │
│  - 路由: onlyoffice.vnc.service.thinkgs.cn → 10.233.105.35:80  │
│  - WebSocket 升级                                               │
│                                                                 │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ HTTP (内网)
                 │
┌────────────────▼────────────────────────────────────────────────┐
│        Ingress Controller (10.233.105.35:80)                    │
│                                                                 │
│  - 路由规则: Host = onlyoffice.vnc.service.thinkgs.cn          │
│  - Backend: onlyoffice Service (vnc-system namespace)           │
│  - 配置: CORS、WebSocket、大文件支持                           │
│                                                                 │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ ClusterIP
                 │
┌────────────────▼────────────────────────────────────────────────┐
│         OnlyOffice Service (onlyoffice.vnc-system:80)           │
│                                                                 │
│  - Type: ClusterIP                                              │
│  - Port: 80 → TargetPort: 80                                    │
│  - Selector: app=onlyoffice                                     │
│                                                                 │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ Pod Network
                 │
┌────────────────▼────────────────────────────────────────────────┐
│         OnlyOffice Pod (10.234.22.121:80)                       │
│                                                                 │
│  - Image: onlyoffice/documentserver                             │
│  - 状态: Running (13天)                                         │
│  - 功能: 文档编辑、协作、格式转换                              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      数据流程                                   │
│                                                                 │
│  1. 用户请求 → NPM (HTTPS)                                      │
│  2. NPM → Ingress Controller (HTTP)                             │
│  3. Ingress → OnlyOffice Service                                │
│  4. Service → OnlyOffice Pod                                    │
│  5. OnlyOffice 返回编辑器页面                                   │
│  6. WebSocket 连接建立 (协作编辑)                              │
│  7. 编辑后通过 callback URL 保存到后端 API                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📝 配置文件位置

所有配置文件已保存在:
```
/Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager/
├── k8s/
│   ├── onlyoffice-deployment.yaml    # OnlyOffice Pod 和 Service
│   ├── onlyoffice-ingress.yaml       # Ingress 配置
│   └── onlyoffice-ingress-test.yaml  # 测试用简化 Ingress
├── onlyoffice-nginx-upstream.conf    # NPM 配置参考
├── MANUAL_DEPLOYMENT.md              # 手动部署指南 (旧)
└── ONLYOFFICE_DEPLOYMENT_COMPLETE.md # 本文档
```

前端代码:
```
/Users/david/ThinkgsProjects/shadan/happy/sources/
├── workspace/
│   ├── fileActions.ts                # OnlyOffice 集成逻辑
│   └── fileUtils.ts                  # 文件类型判断
└── config/
    └── workspace.ts                  # 配置常量
```

---

## ✅ 最终检查清单

在告知用户"OnlyOffice 已成功部署"之前，请验证:

- [ ] NPM Proxy Host 已配置并保存
- [ ] Let's Encrypt 证书已成功申请
- [ ] `curl -I https://onlyoffice.vnc.service.thinkgs.cn/` 返回 308/302/200 (不是 404)
- [ ] `curl -I https://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js` 返回 200 OK
- [ ] 浏览器可以访问 `https://onlyoffice.vnc.service.thinkgs.cn/welcome/`
- [ ] Happy 应用中双击 Office 文件可以打开编辑器
- [ ] 编辑器可以加载文件内容
- [ ] 编辑内容可以保存

---

## 🎯 下一步优化 (可选)

1. **性能优化**:
   - 配置 OnlyOffice 集群模式 (多副本)
   - 添加 Redis 缓存
   - 配置文档服务器预热

2. **安全加固**:
   - 启用 JWT Secret 验证
   - 配置文件访问白名单
   - 限制文件大小和类型

3. **监控和日志**:
   - 集成 Prometheus 监控
   - 配置访问日志分析
   - 设置告警规则

4. **用户体验**:
   - 添加加载进度提示
   - 支持文件版本历史
   - 实现多人协作提示

---

## 📞 支持

如遇问题，请提供以下信息:

```bash
# 收集诊断信息
kubectl get ingress onlyoffice-ingress -n vnc-system -o yaml > onlyoffice-ingress.yaml
kubectl get svc onlyoffice -n vnc-system -o yaml > onlyoffice-service.yaml
kubectl get pods -n vnc-system -l app=onlyoffice > onlyoffice-pods.txt
kubectl logs -n vnc-system -l app=onlyoffice --tail=100 > onlyoffice-logs.txt
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=100 > api-logs.txt

# 测试结果
curl -v https://onlyoffice.vnc.service.thinkgs.cn/ > curl-test.txt 2>&1

# NPM 配置截图
# 在 NPM 界面截图: Proxy Hosts 列表、SSL 设置、Custom Nginx Configuration
```

---

**部署日期**: 2025-12-05
**最后更新**: 2025-12-05
**版本**: 1.0
