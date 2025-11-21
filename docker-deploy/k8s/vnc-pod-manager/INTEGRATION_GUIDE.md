# FileBrowser + OnlyOffice 集成指南

## 概述

本指南介绍如何将 FileBrowser 与 OnlyOffice 集成，实现 Office 文档的在线预览功能。

## 架构

```
┌─────────────┐      ┌──────────────┐      ┌──────────────┐
│             │      │              │      │              │
│ FileBrowser │─────▶│Office Bridge │─────▶│  OnlyOffice  │
│   :8080     │ JWT  │    :8081     │      │    :9980     │
│             │      │              │      │              │
└─────────────┘      └──────────────┘      └──────────────┘
       │                    │                      │
       └────────────────────┴──────────────────────┘
              Docker Network: office-network
```

### 组件说明

1. **FileBrowser (端口 8080)**
   - 文件管理界面
   - JWT 认证系统
   - 自定义 JavaScript 注入 (Branding API)

2. **Office Bridge (端口 8081)**
   - Express.js 中间件服务
   - FileBrowser JWT 认证代理
   - OnlyOffice 文件访问桥接
   - 文档预览页面生成

3. **OnlyOffice Document Server (端口 9980)**
   - Office 文档渲染引擎
   - 支持 .docx, .xlsx, .pptx 等格式
   - WOPI 协议支持

## 快速部署

### 一键启动

```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-test/k8s/vnc-pod-manager
chmod +x deploy-filebrowser-onlyoffice.sh
./deploy-filebrowser-onlyoffice.sh
```

部署脚本会自动完成：
1. 清理旧容器
2. 创建 Docker 网络
3. 启动并配置 OnlyOffice
4. 启动 Node-Claude 容器
5. **自动配置 FileBrowser 预览按钮**
6. 创建测试文件

### 访问地址

- FileBrowser: http://localhost:8080
  - 用户名: `admin`
  - 密码: `admin`
- Office Bridge: http://localhost:8081
- OnlyOffice: http://localhost:9980

## 预览按钮集成

### 自动注入 (已实现)

部署脚本会自动在 FileBrowser 中注入预览按钮 JavaScript：

**实现原理：**
1. 创建 `/opt/filebrowser-branding/custom.js`
2. 创建 `/opt/filebrowser-branding/header.html`
3. 配置 FileBrowser 使用 branding 目录
4. JavaScript 自动检测 Office 文件并添加绿色 "👁️ 预览" 按钮

**支持的文件格式：**
- Word: `.docx`, `.doc`, `.odt`
- Excel: `.xlsx`, `.xls`, `.ods`
- PowerPoint: `.pptx`, `.ppt`, `.odp`

### JavaScript 工作流程

```javascript
// 1. 页面加载时初始化
document.addEventListener("DOMContentLoaded", init);

// 2. 使用 MutationObserver 监听 DOM 变化
const observer = new MutationObserver(() => addPreviewButtons());

// 3. 查找所有文件项
const fileItems = document.querySelectorAll('[data-dir="false"]');

// 4. 为 Office 文件添加预览按钮
fileItems.forEach(item => {
  if (isOfficeFile(filename)) {
    // 创建绿色预览按钮
    const btn = document.createElement("button");
    btn.innerHTML = "👁️ 预览";
    btn.onclick = () => {
      // 在新窗口打开 Office Bridge 预览页面
      window.open(`${OFFICE_BRIDGE_URL}/preview?file=${encodeURIComponent(fullPath)}`, "_blank");
    };
  }
});
```

### 手动测试 (浏览器 Console)

如果预览按钮没有自动出现，可以在浏览器控制台手动注入：

1. 打开 FileBrowser: http://localhost:8080
2. 按 F12 打开开发者工具
3. 切换到 Console 标签
4. 粘贴并执行以下代码：

```javascript
(function() {
  console.log("✓ 手动注入预览按钮脚本");

  const OFFICE_BRIDGE_URL = "http://localhost:8081";
  const OFFICE_EXTENSIONS = [".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".ods", ".odp"];

  function isOfficeFile(filename) {
    return OFFICE_EXTENSIONS.some(ext => filename.toLowerCase().endsWith(ext));
  }

  function addPreviewButtons() {
    const fileItems = document.querySelectorAll('[data-dir="false"]');
    console.log(`找到 ${fileItems.length} 个文件`);

    fileItems.forEach(item => {
      if (item.querySelector(".office-preview-btn")) return;

      const nameEl = item.querySelector("p");
      if (!nameEl) return;

      const filename = nameEl.textContent.trim();
      if (!isOfficeFile(filename)) return;

      console.log("✓ 为文件添加预览按钮:", filename);

      const currentPath = window.location.hash.replace("#", "") || "/";
      const fullPath = currentPath === "/" ? `/${filename}` : `${currentPath}/${filename}`;

      const btn = document.createElement("button");
      btn.className = "office-preview-btn";
      btn.innerHTML = "👁️ 预览";
      btn.style.cssText = `
        background: #28a745;
        color: white;
        border: none;
        padding: 4px 12px;
        border-radius: 4px;
        cursor: pointer;
        font-size: 12px;
        margin-left: 10px;
      `;
      btn.onclick = (e) => {
        e.stopPropagation();
        e.preventDefault();
        console.log("打开预览:", fullPath);
        window.open(`${OFFICE_BRIDGE_URL}/preview?file=${encodeURIComponent(fullPath)}`, "_blank");
      };

      const actionsDiv = item.querySelector("div");
      if (actionsDiv) {
        actionsDiv.style.display = "flex";
        actionsDiv.style.alignItems = "center";
        actionsDiv.appendChild(btn);
      }
    });
  }

  const observer = new MutationObserver(() => addPreviewButtons());

  function init() {
    console.log("初始化预览按钮...");
    addPreviewButtons();
    const mainContent = document.querySelector("#listing") || document.querySelector("main") || document.body;
    if (mainContent) {
      observer.observe(mainContent, { childList: true, subtree: true });
      console.log("✓ Observer 已附加到主内容区");
    }
  }

  init();
})();
```

## Office Bridge API

### 预览端点

```http
GET /preview?file={filepath}
```

**参数：**
- `file` - FileBrowser 中的文件路径 (例如: `/demo.docx`)

**流程：**
1. 接收预览请求
2. 从 FileBrowser 获取 JWT token
3. 使用 token 下载文件到临时目录
4. 调用 OnlyOffice API 创建编辑会话
5. 返回带有 OnlyOffice 编辑器的 HTML 页面

### 健康检查

```http
GET /health
```

返回: `{"status": "ok"}`

## 故障排除

### 问题 1: 预览按钮未出现

**检查步骤：**
```bash
# 1. 检查 branding 目录是否存在
docker exec node-claude ls -la /opt/filebrowser-branding/

# 2. 检查 FileBrowser 配置
docker exec node-claude cat /tmp/filebrowser.db 2>&1 | strings | grep branding

# 3. 检查 FileBrowser 日志
docker exec node-claude cat /tmp/filebrowser.log

# 4. 测试 branding API
curl http://localhost:8080/api/branding/js/custom.js
```

**解决方案：**
- 如果目录不存在，重新运行部署脚本
- 如果 branding API 返回 HTML 而非 JavaScript，使用浏览器控制台手动注入
- 检查浏览器开发者工具 Console 是否有 JavaScript 错误

### 问题 2: 预览时出现 403 Forbidden

**原因：** OnlyOffice secure_link 验证失败

**检查：**
```bash
# 检查 OnlyOffice nginx 配置
docker exec onlyoffice cat /etc/nginx/includes/ds-docservice.conf | grep -A5 "cache/files"
```

**解决方案：**
```bash
# 重新配置 OnlyOffice (部署脚本已包含)
docker exec onlyoffice bash -c 'cat > /etc/nginx/includes/ds-docservice.conf << EOF
# ... 禁用 secure_link 的配置 ...
EOF
nginx -s reload'
```

### 问题 3: 无法连接到 Office Bridge

**检查：**
```bash
# 1. 检查 Office Bridge 是否运行
curl http://localhost:8081/health

# 2. 检查容器日志
docker logs node-claude 2>&1 | grep "Office Bridge"

# 3. 检查网络连接
docker exec node-claude ping -c 3 onlyoffice
```

### 问题 4: FileBrowser Branding API 不工作

**已知问题：** FileBrowser v2.27.0 的 branding API 可能无法正确提供自定义 JavaScript

**替代方案：**

1. **浏览器扩展 (推荐用于开发):**
   - 安装 Tampermonkey
   - 创建新脚本用于 `http://localhost:8080/*`
   - 粘贴 custom.js 内容

2. **代理注入 (推荐用于生产):**
   - 在 Office Bridge 中添加代理端点
   - 拦截 FileBrowser HTML 并注入脚本

3. **控制台注入 (临时测试):**
   - 使用上述浏览器控制台代码

## 高级配置

### 环境变量

Node-Claude 容器支持以下环境变量：

```bash
docker run -d --name node-claude \
  -e ONLYOFFICE_URL=http://onlyoffice:80 \           # OnlyOffice 内部地址
  -e ONLYOFFICE_PUBLIC_URL=http://localhost:9980 \   # OnlyOffice 公开地址
  -e OFFICE_BRIDGE_INTERNAL_URL=http://node-claude:8081 \  # Office Bridge 内部地址
  192.168.10.252:31832/dev/node-claude:latest
```

### 自定义端口

修改 `deploy-filebrowser-onlyoffice.sh`:

```bash
# FileBrowser 端口
-p 8080:8080  →  -p 3000:8080

# Office Bridge 端口
-p 8081:8081  →  -p 3001:8081

# OnlyOffice 端口
-p 9980:80    →  -p 3002:80
```

同时需要更新 `custom.js` 中的 `OFFICE_BRIDGE_PORT`。

### 持久化存储

```bash
# 创建持久化卷
docker volume create filebrowser-data
docker volume create onlyoffice-data

# 修改 docker run 命令
-v filebrowser-data:/home/nodeuser/workspace
-v onlyoffice-data:/var/lib/onlyoffice/documentserver/App_Data
```

## 安全建议

### 生产环境配置

1. **修改默认密码:**
   ```bash
   docker exec node-claude filebrowser users update admin \
     --password YOUR_SECURE_PASSWORD \
     --database /tmp/filebrowser.db
   ```

2. **启用 HTTPS:**
   - 使用 Nginx 反向代理
   - 配置 SSL 证书 (Let's Encrypt)

3. **限制网络访问:**
   ```bash
   # 仅允许内部网络访问
   docker run --network office-network \
     --ip 172.18.0.10 \
     ...
   ```

4. **启用 OnlyOffice JWT:**
   ```bash
   docker run -e JWT_ENABLED=true \
     -e JWT_SECRET=your-secret-key \
     ...
   ```

## 参考文档

- [FileBrowser API 文档](./FILEBROWSER_API.md)
- [OnlyOffice API 文档](https://api.onlyoffice.com/editors/basic)
- [部署脚本](./deploy-filebrowser-onlyoffice.sh)
- [快速启动指南](./QUICK_START.md)

## 许可证

本项目基于 MIT 许可证开源。
