# FileBrowser + OnlyOffice 集成方案总结

## 架构概述

### 最终架构
```
┌─────────────────────────────────────────────────────────────────┐
│                        用户浏览器访问                             │
└────────────┬────────────────────────────────────────────────────┘
             │
             │ http://localhost:8080 (FileBrowser)
             ▼
┌─────────────────────────────────────────────────────────────────┐
│  Node-Claude 容器 (每用户一个实例)                                │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ FileBrowser (端口 8080)                                   │  │
│  │ - Web 文件管理界面                                         │  │
│  │ - JWT 认证                                                 │  │
│  │ - 自定义 JavaScript 注入                                   │  │
│  │ - Office 文件显示 "👁️ 预览" 按钮                          │  │
│  └──────────────┬───────────────────────────────────────────┘  │
│                 │ 点击预览按钮                                   │
│                 ▼                                                │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Office Bridge (端口 8081) - 后台服务                      │  │
│  │ - Express.js 中间层                                        │  │
│  │ - /file/* 文件代理（绕过 FileBrowser JWT）                │  │
│  │ - /preview 预览页面生成                                    │  │
│  │ - /api/files 文档列表 API                                  │  │
│  └──────────────┬───────────────────────────────────────────┘  │
│                 │                                                │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Workspace: /home/nodeuser/workspace                       │  │
│  │ - 用户文件存储                                             │  │
│  │ - demo.docx, test.xlsx 等                                 │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────┼───────────────────────────────────────────────┘
                  │
                  │ http://onlyoffice-service/file/demo.docx
                  ▼
┌─────────────────────────────────────────────────────────────────┐
│  OnlyOffice Document Server (所有用户共享)                        │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Document Server (端口 80/NodePort 30090)                  │  │
│  │ - Word/Excel/PowerPoint 渲染引擎                          │  │
│  │ - JWT_ENABLED=false                                       │  │
│  │ - WOPI_ENABLED=true                                       │  │
│  │ - Nginx 已禁用 secure_link 验证                           │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Volume Mounts:                                            │  │
│  │ - /var/www/onlyoffice/Data (文档数据)                     │  │
│  │ - /var/lib/onlyoffice/documentserver/App_Data (缓存)     │  │
│  │ - /var/log/onlyoffice (日志)                              │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 用户工作流程
1. 用户访问 http://localhost:8080 进入 FileBrowser
2. 在 FileBrowser 中浏览文件，Office 文件旁显示 "👁️ 预览" 按钮
3. 点击预览按钮 → 打开 Office Bridge 预览页面
4. Office Bridge 从 FileBrowser 获取文件（JWT 认证）
5. Office Bridge 通过 /file/* 端点提供无认证文件访问
6. OnlyOffice 从 Office Bridge 获取文件并渲染
7. 用户在浏览器中查看/编辑文档

---

## 完成的工作

### 1. OnlyOffice 403 错误修复

**问题诊断:**
- 错误: `GET /cache/files/data/doc_*/Editor.bin 403 (Forbidden)`
- 根本原因:
  - ✅ 缺少 `/var/lib/onlyoffice/documentserver/App_Data` 卷挂载
  - ✅ 缓存文件权限错误 (root:root 而非 ds:ds)
  - ✅ Nginx secure_link 验证阻止直接访问

**解决方案:**
- 添加第二个卷挂载到 onlyoffice-deployment.yaml:181-182
- 创建 configure-onlyoffice.sh 脚本自动配置:
  - 等待 OnlyOffice 服务启动 (健康检查)
  - 生成新的 ds-docservice.conf（禁用 secure_link）
  - 备份原配置并替换
  - 重新加载 Nginx
- 使用 postStart lifecycle hook 自动执行配置

**相关文件:**
- `onlyoffice-deployment.yaml` - 添加 app-data 卷和配置脚本
- `configure-onlyoffice.sh` - 禁用 secure_link 的配置脚本

### 2. Office Bridge 视口填充优化

**问题:** 预览页面未占满 100% 视口高度

**解决方案:** 使用 Flexbox 布局
```css
body {
  height: 100vh;
  display: flex;
  flex-direction: column;
}
.header {
  flex-shrink: 0;  /* 固定高度 */
}
#editor {
  flex: 1;  /* 填充剩余空间 */
}
```

**相关文件:**
- `office-bridge.js:347-365` - 预览页面样式更新

### 3. FileBrowser JavaScript 注入系统

**实现原理:**
- FileBrowser 支持自定义 branding 目录
- 通过 `--branding.files` 参数启用
- 创建 `/opt/filebrowser-branding/custom.js` 注入脚本
- 创建 `/opt/filebrowser-branding/header.html` 加载脚本

**JavaScript 注入逻辑:**
```javascript
// 使用 MutationObserver 监听 DOM 变化
const observer = new MutationObserver(() => addPreviewButtons());

// 为 Office 文件添加预览按钮
function addPreviewButtons() {
  const fileItems = document.querySelectorAll('[data-dir="false"]');
  fileItems.forEach(item => {
    // 检查是否为 Office 文件
    if (isOfficeFile(filename)) {
      // 创建预览按钮
      const btn = document.createElement('button');
      btn.onclick = () => {
        window.open(`${OFFICE_BRIDGE_URL}/preview?file=${fullPath}`, '_blank');
      };
    }
  });
}
```

**相关文件:**
- `Dockerfile.node:88-168` - FileBrowser branding 配置
- `Dockerfile.node:171-198` - 启动脚本更新

### 4. Dockerfile 持久化

**所有容器修改已写入 Dockerfile.node:**
- ✅ Office Bridge 文件权限 644
- ✅ FileBrowser branding 目录和脚本
- ✅ Office Bridge 注入 JavaScript
- ✅ 启动脚本启用 branding
- ✅ Entrypoint 自动启动服务

**关键改动:**
```dockerfile
# Line 212: Office Bridge 文件权限
RUN chmod 644 /opt/office-bridge/office-bridge.js

# Lines 88-168: FileBrowser branding
RUN mkdir -p /opt/filebrowser-branding
RUN cat > /opt/filebrowser-branding/custom.js <<'JSEOF'
(function() {
  // 预览按钮注入逻辑
})();
JSEOF

# Lines 171-198: 启动脚本启用 branding
filebrowser config set --database "$DB_PATH" --branding.files "$BRANDING_DIR"
```

---

## 配置文件清单

### 核心配置文件

1. **Dockerfile.node** - Node-Claude 容器镜像
   - 位置: `/Users/david/.../vnc-pod-manager/Dockerfile.node`
   - 用途: 定义包含 FileBrowser + Office Bridge 的容器
   - 关键配置:
     - FileBrowser v2.27.0
     - Office Bridge (Express.js)
     - Custom JavaScript 注入
     - 环境变量配置

2. **office-bridge.js** - Office Bridge 服务代码
   - 位置: `/Users/david/.../vnc-pod-manager/office-bridge.js`
   - 用途: FileBrowser 和 OnlyOffice 的中间层
   - 关键端点:
     - `/file/*` - 文件代理（绕过 JWT）
     - `/preview` - 预览页面生成
     - `/api/files` - 文档列表
     - `/health` - 健康检查

3. **onlyoffice-deployment.yaml** - K8s 部署配置
   - 位置: `/Users/david/.../vnc-pod-manager/onlyoffice-deployment.yaml`
   - 用途: 定义 OnlyOffice 部署和服务
   - 组件:
     - ConfigMap: local.json + configure-onlyoffice.sh
     - Deployment: 资源限制、卷挂载、lifecycle hook
     - Service: NodePort 30090

4. **configure-onlyoffice.sh** - OnlyOffice 配置脚本
   - 位置: ConfigMap 中内嵌
   - 用途: 禁用 Nginx secure_link 验证
   - 执行时机: postStart lifecycle hook

### 辅助脚本

5. **build-node-image.sh** - Docker 镜像构建脚本
   - 构建并推送到私有仓库: 192.168.10.252:31832/dev/node-claude:latest

6. **start-onlyoffice-with-volume.sh** - Docker Compose 启动脚本
   - 创建 office-network
   - 启动 OnlyOffice 容器
   - 启动 Node-Claude 容器
   - 配置卷挂载和环境变量

---

## 环境变量配置

### Node-Claude 容器

```bash
# FileBrowser
FILEBROWSER_PORT=8080
FILEBROWSER_ROOT=/home/nodeuser/workspace
FILEBROWSER_USER=admin
FILEBROWSER_PASSWORD=admin

# Office Bridge
OFFICE_BRIDGE_PORT=8081
FILEBROWSER_URL=http://localhost:8080
ONLYOFFICE_URL=http://onlyoffice:80  # K8s: http://onlyoffice-service
ONLYOFFICE_PUBLIC_URL=http://localhost:9980  # 用户浏览器访问
OFFICE_BRIDGE_INTERNAL_URL=http://node-claude:8081  # OnlyOffice 内部访问
WORKSPACE_PATH=/home/nodeuser/workspace

# Anthropic / Happy
ANTHROPIC_BASE_URL=https://api.moonshot.cn/anthropic
ANTHROPIC_AUTH_TOKEN=sk-OXWBALN2ktFHfpq6V8FqJrO0ZBBXXjiksnWobloldkA2HpBJ
ANTHROPIC_MODEL=kimi-k2-turbo-preview
ANTHROPIC_SMALL_FAST_MODEL=kimi-k2-thinking
HAPPY_SERVER_URL=https://happy.shadanai.com
HAPPY_WEBAPP_URL=https://happy.shadanai.com
```

### OnlyOffice 容器

```bash
JWT_ENABLED=false
WOPI_ENABLED=true
```

---

## 部署步骤

### Docker 部署 (测试/开发)

```bash
# 1. 构建 Node-Claude 镜像
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-test/k8s/vnc-pod-manager
./build-node-image.sh

# 2. 创建 Docker 网络
docker network create office-network

# 3. 启动 OnlyOffice
docker run -d --name onlyoffice \
  --network office-network \
  -p 9980:80 \
  -e JWT_ENABLED=false \
  -e WOPI_ENABLED=true \
  -v /tmp/onlyoffice-data:/var/www/onlyoffice/Data \
  -v /tmp/onlyoffice-app-data:/var/lib/onlyoffice/documentserver/App_Data \
  onlyoffice/documentserver:latest

# 4. 配置 OnlyOffice（禁用 secure_link）
# 等待 30 秒后执行
docker exec onlyoffice bash -c 'curl -s http://localhost/healthcheck'
# 然后应用配置脚本（脚本内容见 configure-onlyoffice.sh）

# 5. 启动 Node-Claude
docker run -d --name node-claude \
  --network office-network \
  -p 8080:8080 -p 8081:8081 \
  -e ONLYOFFICE_URL=http://onlyoffice:80 \
  -e ONLYOFFICE_PUBLIC_URL=http://localhost:9980 \
  -e OFFICE_BRIDGE_INTERNAL_URL=http://node-claude:8081 \
  192.168.10.252:31832/dev/node-claude:latest

# 6. 测试访问
# FileBrowser: http://localhost:8080
# Office Bridge: http://localhost:8081
# OnlyOffice: http://localhost:9980
```

### Kubernetes 部署 (生产)

```bash
# 1. 应用 OnlyOffice 配置
kubectl apply -f onlyoffice-deployment.yaml

# 2. 等待 OnlyOffice 就绪
kubectl wait --for=condition=available --timeout=300s deployment/onlyoffice-deployment

# 3. 创建 Node-Claude 部署 (示例)
kubectl create deployment node-claude \
  --image=192.168.10.252:31832/dev/node-claude:latest \
  --replicas=1

# 4. 配置环境变量
kubectl set env deployment/node-claude \
  ONLYOFFICE_URL=http://onlyoffice-service \
  ONLYOFFICE_PUBLIC_URL=http://<node-ip>:30090 \
  OFFICE_BRIDGE_INTERNAL_URL=http://node-claude:8081

# 5. 暴露服务
kubectl expose deployment node-claude \
  --port=8080 --target-port=8080 --name=filebrowser \
  --type=NodePort

kubectl expose deployment node-claude \
  --port=8081 --target-port=8081 --name=office-bridge \
  --type=ClusterIP
```

---

## 验证和测试

### 1. 验证 FileBrowser 启动

```bash
# Docker
docker exec node-claude ps aux | grep filebrowser

# Kubernetes
kubectl exec <pod-name> -- ps aux | grep filebrowser

# 检查日志
docker exec node-claude tail -f /tmp/filebrowser.log
kubectl logs <pod-name> -f | grep FileBrowser
```

### 2. 验证 Office Bridge 启动

```bash
# Docker
docker exec node-claude ps aux | grep "office-bridge"

# Kubernetes
kubectl exec <pod-name> -- ps aux | grep "office-bridge"

# 检查日志
docker exec node-claude tail -f /tmp/office-bridge.log
kubectl logs <pod-name> -f | grep "Office Bridge"
```

### 3. 验证 OnlyOffice 配置

```bash
# Docker
docker exec onlyoffice cat /etc/nginx/includes/ds-docservice.conf | grep "secure_link"

# Kubernetes
kubectl exec <onlyoffice-pod> -- cat /etc/nginx/includes/ds-docservice.conf | grep "secure_link"

# 应该看到注释掉的 secure_link 行
```

### 4. 端到端测试

```bash
# 1. 上传测试文件
curl -u admin:admin -F "file=@test.docx" http://localhost:8080/api/upload

# 2. 检查预览按钮是否出现
# 访问 http://localhost:8080 并查看 Office 文件

# 3. 点击预览按钮
# 应打开 http://localhost:8081/preview?file=/test.docx

# 4. 验证文档渲染
# OnlyOffice 应成功加载并显示文档
```

---

## 故障排查

### FileBrowser 预览按钮未显示

**可能原因:**
1. Custom JavaScript 未加载
2. FileBrowser branding 未启用
3. 文件扩展名不在支持列表中

**排查步骤:**
```bash
# 检查 branding 配置
docker exec node-claude filebrowser config export --database /tmp/filebrowser.db | grep branding

# 检查 custom.js 是否存在
docker exec node-claude cat /opt/filebrowser-branding/custom.js

# 浏览器控制台检查错误
# F12 → Console → 查看 JavaScript 错误
```

### OnlyOffice 403 错误

**可能原因:**
1. secure_link 未正确禁用
2. 卷挂载缺失
3. 文件权限错误

**排查步骤:**
```bash
# 检查 Nginx 配置
docker exec onlyoffice cat /etc/nginx/includes/ds-docservice.conf | grep -A5 "cache/files"

# 检查卷挂载
docker inspect onlyoffice | grep -A10 "Mounts"

# 检查缓存目录权限
docker exec onlyoffice ls -la /var/lib/onlyoffice/documentserver/App_Data/cache/
```

### Office Bridge 无法获取文件

**可能原因:**
1. FileBrowser JWT 认证失败
2. 文件路径错误
3. 网络连接问题

**排查步骤:**
```bash
# 查看 Office Bridge 日志
docker exec node-claude tail -f /tmp/office-bridge.log

# 测试 FileBrowser API
curl -u admin:admin http://localhost:8080/api/login

# 测试文件代理
curl http://localhost:8081/file/test.docx -v
```

---

## 性能优化建议

### 1. OnlyOffice 资源配置

```yaml
# onlyoffice-deployment.yaml
resources:
  requests:
    memory: "2Gi"   # 根据并发用户数调整
    cpu: "1000m"
  limits:
    memory: "4Gi"   # 防止 OOM
    cpu: "2000m"
```

### 2. FileBrowser 缓存

```bash
# 启用 Redis 缓存 (可选)
filebrowser config set --database /tmp/filebrowser.db --cache.enabled=true
```

### 3. Office Bridge 连接池

```javascript
// office-bridge.js 可添加连接池优化
const fetchWithRetry = async (url, options, retries = 3) => {
  for (let i = 0; i < retries; i++) {
    try {
      return await fetch(url, options);
    } catch (error) {
      if (i === retries - 1) throw error;
      await new Promise(r => setTimeout(r, 1000 * (i + 1)));
    }
  }
};
```

---

## 安全考虑

### 1. FileBrowser 认证

- 默认凭据应在生产环境中更改
- 建议启用 HTTPS
- 可集成 LDAP/OAuth

### 2. Office Bridge 安全

- 当前为开放访问，建议添加认证
- 可添加 IP 白名单限制
- 应启用 HTTPS

### 3. OnlyOffice 安全

- JWT_ENABLED=false 仅用于内部网络
- 生产环境应启用 JWT
- secure_link 禁用仅用于简化集成

### 改进建议

```javascript
// office-bridge.js 添加简单认证
app.use((req, res, next) => {
  const token = req.headers['x-auth-token'];
  if (!token || token !== process.env.BRIDGE_AUTH_TOKEN) {
    return res.status(401).send('Unauthorized');
  }
  next();
});
```

---

## 未来扩展

### 1. 多租户支持

- 为每个用户创建独立的 workspace
- 基于用户隔离文件访问
- 实现配额管理

### 2. 协作编辑

- 启用 OnlyOffice JWT 认证
- 实现多用户同时编辑
- 添加版本控制

### 3. 文件转换

- 添加 PDF 转换支持
- 批量文档转换
- 预览缓存

### 4. 监控和日志

- 集成 Prometheus 监控
- ELK 日志聚合
- 性能指标收集

---

## 技术栈总结

- **FileBrowser**: Go 开发的 Web 文件管理器
- **OnlyOffice**: C++/JavaScript 开发的文档服务器
- **Office Bridge**: Node.js Express.js 中间层
- **Docker**: 容器化部署
- **Kubernetes**: 生产环境编排
- **Nginx**: OnlyOffice 内部反向代理

---

## 相关文档链接

- [FileBrowser Documentation](https://filebrowser.org/configuration)
- [OnlyOffice Document Server](https://helpcenter.onlyoffice.com/installation/docs-developer-edition-docker.aspx)
- [WOPI Protocol](https://docs.microsoft.com/en-us/microsoft-365/cloud-storage-partner-program/)

---

## 版本历史

- **v1.0** (2025-11-18): 初始集成版本
  - FileBrowser + OnlyOffice 集成
  - JavaScript 注入预览按钮
  - 修复 403 错误
  - 完整 Kubernetes 部署支持
