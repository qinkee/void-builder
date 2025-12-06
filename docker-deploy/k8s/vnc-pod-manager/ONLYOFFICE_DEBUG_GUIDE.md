# OnlyOffice 调试指南

## 问题诊断步骤

### 步骤 1: 查看主窗口的 Console 日志

1. **打开 happy 应用**
   ```bash
   cd /Users/david/ThinkgsProjects/shadan/happy
   yarn web
   ```

2. **打开浏览器开发者工具**
   - 按 `F12` 或 `Cmd+Option+I` (Mac)
   - 切换到 **Console** 标签

3. **清除旧日志**
   - 点击 🚫 图标清除 console

4. **双击 Office 文件**
   - 在文件树中双击任意 .docx、.xlsx 或 .pptx 文件

5. **查看日志输出**

   主窗口应该输出以下信息：
   ```
   [OnlyOffice] Opening file: /path/to/file.docx
   [OnlyOffice] Pod name: vnc-166
   [OnlyOffice] Fetching config from: https://api.vnc.service.thinkgs.cn/api/v1/office/preview-config?...
   [OnlyOffice] Received config: {...}
   [OnlyOffice] OnlyOffice URL: http://192.168.10.181:30980
   [OnlyOffice] API JS URL: http://192.168.10.181:30980/web-apps/apps/api/documents/api.js
   [OnlyOffice] Editor config: {...}
   ```

   **关键检查点：**
   - ✅ `Received config` 是否包含完整配置？
   - ✅ `OnlyOffice URL` 是否是 `http://192.168.10.181:30980`？
   - ✅ `Editor config.document.url` 是什么？应该类似：
     ```
     http://vnc-manager-api-service/api/v1/office/download?token=xxx
     ```

### 步骤 2: 查看新窗口的日志（重要！）

虽然新窗口 URL 是 `about:blank`，但仍然可以查看其 console：

1. **新窗口打开后，立即在新窗口中按 F12**
2. **切换到 Console 标签**
3. **查看日志**

   新窗口应该输出：
   ```
   [OnlyOffice Editor] Config: {...}
   [OnlyOffice Editor] API JS URL: http://192.168.10.181:30980/web-apps/apps/api/documents/api.js
   [OnlyOffice Editor] Document URL: http://vnc-manager-api-service/api/v1/office/download?token=xxx
   [OnlyOffice Editor] Loading API script...
   [OnlyOffice Editor] Script tag appended to head
   [OnlyOffice Editor] API loaded successfully
   [OnlyOffice Editor] DocsAPI available: true
   [OnlyOffice Editor] Initializing editor with config: {...}
   [OnlyOffice Editor] Editor initialized: {...}
   ```

   **或者可能看到错误：**
   ```
   [OnlyOffice Editor] Failed to load API from: http://192.168.10.181:30980/...
   ```
   或
   ```
   [OnlyOffice Editor] Initialization error: ...
   ```

### 步骤 3: 检查 Network 请求

在新窗口的开发者工具中：

1. **切换到 Network 标签**
2. **刷新页面**（虽然URL是about:blank，但可以刷新）
3. **查看失败的请求**

   关键请求：
   - ✅ `api.js` - OnlyOffice API 脚本
   - ✅ `/office/download?token=xxx` - 文件下载请求

   **检查每个失败的请求：**
   - 状态码是什么？（404, 500, CORS error?）
   - Response 内容是什么？
   - Request Headers 包含什么？

---

## 常见问题诊断

### 问题 1: `document.url` 是集群内部地址

**症状：**
```
Document URL: http://vnc-manager-api-service/api/v1/office/download?token=xxx
```

**原因：** 后端返回了集群内部地址，浏览器无法访问

**解决：** 后端需要返回可访问的公网地址

### 问题 2: API JS 文件无法加载

**症状：**
```
[OnlyOffice Editor] Failed to load API from: http://192.168.10.181:30980/...
```

**可能原因：**
- NodePort 端口 30980 未开放
- OnlyOffice Service 未启动
- 网络防火墙阻止

**验证：**
```bash
# 从你的电脑测试
curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js
```

### 问题 3: 文件下载失败

**症状：**
OnlyOffice 编辑器加载成功，但显示"下载失败"或空白文档

**原因：** OnlyOffice Server 无法访问文件下载URL

**检查：**
1. 查看 `document.url` 的值
2. 如果是 `http://vnc-manager-api-service/...`，这是正确的（集群内部地址）
3. 但需要确保 OnlyOffice Pod 能访问这个地址

---

## 请提供的信息

测试后，请提供以下信息：

### 1. 主窗口 Console 输出
特别是这些关键信息：
```
[OnlyOffice] Received config: {...}
```

### 2. 新窗口 Console 输出
所有 `[OnlyOffice Editor]` 开头的日志

### 3. Network 请求详情
失败的请求：
- URL
- 状态码
- Response 内容

### 4. 后端配置确认
```bash
export KUBECONFIG=~/.kube/config-k8s-remote && \
kubectl get configmap vnc-manager-config -n vnc-system -o jsonpath='{.data.API_BASE_URL}' && echo && \
kubectl get configmap vnc-manager-config -n vnc-system -o jsonpath='{.data.ONLYOFFICE_PUBLIC_URL}'
```

---

## 快速测试命令

```bash
# 1. 测试 OnlyOffice NodePort
curl -I http://192.168.10.181:30980/

# 2. 测试 API JS 文件
curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js

# 3. 测试 API Service（从集群内）
export KUBECONFIG=~/.kube/config-k8s-remote && \
kubectl run test-api --image=curlimages/curl --rm -i --restart=Never -n vnc-system -- \
  curl -I http://vnc-manager-api-service/api/v1/office/download?token=test 2>&1 || true
```
