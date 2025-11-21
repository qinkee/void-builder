# FileBrowser API 文档

## 基础信息
- **Base URL**: `http://localhost:8080`
- **认证方式**: JWT Token (通过 `X-Auth` Header)

## 认证 API

### 1. 登录
```http
POST /api/login
Content-Type: application/json

{
  "username": "admin",
  "password": "admin"
}
```

**响应**:
```
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyIjp7ImlkIjoxLCJsb2NhbGUiOiJlbiI...
```

返回的是 JWT token 字符串（无引号）

### 2. 续期 Token
```http
POST /api/renew
X-Auth: <token>
```

## 文件资源 API

### 1. 列出目录内容
```http
GET /api/resources/{path}
X-Auth: <token>
```

**示例**:
```bash
# 根目录
GET /api/resources/

# 子目录
GET /api/resources/documents/
```

**响应格式**:
```json
{
  "items": [
    {
      "name": "demo.docx",
      "size": 123456,
      "isDir": false,
      "url": "/api/raw/demo.docx",
      "modified": "2025-11-18T10:00:00Z",
      "mode": 33188,
      "path": "/demo.docx",
      "extension": ".docx",
      "type": "blob"
    }
  ],
  "numDirs": 0,
  "numFiles": 1,
  "path": "/",
  "name": "",
  "size": 0,
  "isDir": true,
  "modified": "2025-11-18T10:00:00Z"
}
```

### 2. 获取文件信息
```http
GET /api/resources/{filepath}
X-Auth: <token>
```

**示例**:
```bash
GET /api/resources/demo.docx
```

### 3. 下载文件（Raw）
```http
GET /api/raw/{filepath}
X-Auth: <token>
```

**示例**:
```bash
GET /api/raw/demo.docx
```

### 4. 上传文件
```http
POST /api/resources/{path}
X-Auth: <token>
Content-Type: multipart/form-data

file=<binary data>
```

### 5. 创建目录
```http
POST /api/resources/{path}
X-Auth: <token>
Content-Type: application/json

{
  "action": "mkdir"
}
```

### 6. 删除文件/目录
```http
DELETE /api/resources/{path}
X-Auth: <token>
```

### 7. 重命名/移动
```http
PATCH /api/resources/{path}
X-Auth: <token>
Content-Type: application/json

{
  "action": "rename",
  "destination": "/new-name.docx"
}
```

或者
```http
PATCH /api/resources/{path}
X-Auth: <token>
Content-Type: application/json

{
  "action": "move",
  "destination": "/folder/file.docx"
}
```

### 8. 复制文件
```http
POST /api/resources/{path}
X-Auth: <token>
Content-Type: application/json

{
  "action": "copy",
  "destination": "/folder/file-copy.docx"
}
```

## 用户管理 API

### 1. 获取当前用户信息
```http
GET /api/users/{id}
X-Auth: <token>
```

### 2. 更新用户信息
```http
PUT /api/users/{id}
X-Auth: <token>
Content-Type: application/json

{
  "username": "admin",
  "password": "newpassword",
  ...
}
```

## 分享 API

### 1. 创建分享链接
```http
POST /api/share/{path}
X-Auth: <token>
Content-Type: application/json

{
  "expires": "2025-12-31T23:59:59Z",
  "unit": "hours",
  "value": 24
}
```

### 2. 获取分享信息
```http
GET /api/share/{hash}
```

### 3. 删除分享
```http
DELETE /api/share/{hash}
X-Auth: <token>
```

## 搜索 API

### 搜索文件
```http
GET /api/search?query={keyword}&path={path}
X-Auth: <token>
```

## Branding/自定义 API

### 1. 获取自定义 CSS
```http
GET /api/branding/css/{filename}
```

### 2. 获取自定义 JS
```http
GET /api/branding/js/{filename}
```

### 3. 获取自定义图片
```http
GET /api/branding/img/{filename}
```

## 使用示例

### JavaScript/Fetch 示例

```javascript
// 1. 登录获取 token
async function login() {
  const response = await fetch('http://localhost:8080/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      username: 'admin',
      password: 'admin'
    })
  });

  const token = await response.text();
  return token.replace(/"/g, ''); // 移除引号
}

// 2. 获取文件列表
async function listFiles(token, path = '/') {
  const response = await fetch(`http://localhost:8080/api/resources${path}`, {
    headers: { 'X-Auth': token }
  });

  return await response.json();
}

// 3. 下载文件
async function downloadFile(token, filepath) {
  const response = await fetch(`http://localhost:8080/api/raw${filepath}`, {
    headers: { 'X-Auth': token }
  });

  return await response.blob();
}

// 4. 上传文件
async function uploadFile(token, path, file) {
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch(`http://localhost:8080/api/resources${path}`, {
    method: 'POST',
    headers: { 'X-Auth': token },
    body: formData
  });

  return await response.json();
}

// 使用示例
(async () => {
  const token = await login();
  const files = await listFiles(token);
  console.log('Files:', files);
})();
```

### cURL 示例

```bash
# 1. 获取 token
TOKEN=$(curl -s -X POST http://localhost:8080/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' | tr -d '"')

# 2. 列出文件
curl -s http://localhost:8080/api/resources/ \
  -H "X-Auth: $TOKEN" | jq

# 3. 下载文件
curl -s http://localhost:8080/api/raw/demo.docx \
  -H "X-Auth: $TOKEN" \
  -o demo.docx

# 4. 上传文件
curl -X POST http://localhost:8080/api/resources/ \
  -H "X-Auth: $TOKEN" \
  -F "file=@test.txt"

# 5. 创建目录
curl -X POST http://localhost:8080/api/resources/newfolder \
  -H "X-Auth: $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action":"mkdir"}'

# 6. 删除文件
curl -X DELETE http://localhost:8080/api/resources/test.txt \
  -H "X-Auth: $TOKEN"
```

## 集成预览按钮的方案

### 方案 1: 使用 Office Bridge 代理并注入 JavaScript

在 Office Bridge 中添加一个代理端点，拦截 FileBrowser 的 HTML 响应并注入自定义 JavaScript：

```javascript
// 在 office-bridge.js 中添加
app.get('/', async (req, res) => {
  try {
    // 代理 FileBrowser 首页
    const fbResponse = await fetch('http://localhost:8080/');
    let html = await fbResponse.text();

    // 注入自定义 JavaScript
    const script = `
      <script>
        (function() {
          // 预览按钮注入逻辑
          const OFFICE_BRIDGE_URL = "http://localhost:8081";
          // ... (之前的代码)
        })();
      </script>
    `;

    html = html.replace('</head>', `${script}</head>`);
    res.send(html);
  } catch (error) {
    res.status(500).send('Proxy error');
  }
});
```

### 方案 2: 扩展 FileBrowser API

创建一个自定义 API 端点返回增强的文件列表：

```javascript
// Office Bridge 中添加
app.get('/api/files-with-preview', async (req, res) => {
  const token = await getFileBrowserToken();
  const response = await fetch('http://localhost:8080/api/resources/', {
    headers: { 'X-Auth': token }
  });

  const data = await response.json();

  // 为 Office 文件添加预览 URL
  data.items = data.items.map(item => {
    if (isOfficeFile(item.name)) {
      item.previewUrl = `/preview?file=${encodeURIComponent(item.path)}`;
    }
    return item;
  });

  res.json(data);
});
```

### 方案 3: 浏览器扩展（当前推荐）

使用 Tampermonkey 或直接在 Console 注入 JavaScript，最灵活且易于调试。

## 相关链接

- [FileBrowser GitHub](https://github.com/filebrowser/filebrowser)
- [FileBrowser 文档](https://filebrowser.org/)
