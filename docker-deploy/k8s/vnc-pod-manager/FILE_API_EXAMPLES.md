# Pod 文件操作 API 调用示例

## 基础信息

- **Base URL**: `https://api.vnc.service.thinkgs.cn`
- **认证方式**: Bearer Token (通过 `Authorization` Header)
- **Content-Type**: `application/json` (除上传文件外)

## 认证

所有接口都需要在请求头中携带认证 Token：

```http
Authorization: Bearer <your-token>
```

---

## 1. 列出目录文件

### 接口信息
- **Method**: `GET`
- **Path**: `/api/v1/pods/{pod_name}/files`
- **Query Parameters**:
  - `path` (可选): 目录路径，默认 `/root/workspace`

### cURL 示例

```bash
curl -X GET "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files?path=/root/workspace" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function listFiles(podName, path = '/root/workspace') {
  const response = await fetch(
    `https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files?path=${encodeURIComponent(path)}`,
    {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${yourToken}`,
        'Content-Type': 'application/json'
      }
    }
  );
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
const files = await listFiles('vnc-166', '/root/workspace');
console.log(files);
```

### 响应示例

```json
{
  "path": "/root/workspace",
  "files": [
    {
      "name": "example.txt",
      "path": "/root/workspace/example.txt",
      "type": "file",
      "size": 1024,
      "modified": "2025-11-22T08:00:00Z",
      "permissions": "rw-r--r--"
    },
    {
      "name": "projects",
      "path": "/root/workspace/projects",
      "type": "directory",
      "size": 4096,
      "modified": "2025-11-22T08:00:00Z",
      "permissions": "drwxr-xr-x"
    }
  ],
  "count": 2
}
```

---

## 2. 获取文件信息

### 接口信息
- **Method**: `GET`
- **Path**: `/api/v1/pods/{pod_name}/files/info`
- **Query Parameters**:
  - `file_path` (必需): 文件路径

### cURL 示例

```bash
curl -X GET "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/info?file_path=/root/workspace/example.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function getFileInfo(podName, filePath) {
  const response = await fetch(
    `https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/info?file_path=${encodeURIComponent(filePath)}`,
    {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${yourToken}`,
        'Content-Type': 'application/json'
      }
    }
  );
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
const fileInfo = await getFileInfo('vnc-166', '/root/workspace/example.txt');
console.log(fileInfo);
```

### 响应示例

```json
{
  "name": "example.txt",
  "path": "/root/workspace/example.txt",
  "type": "file",
  "size": 1024,
  "modified": "2025-11-22T08:00:00Z",
  "permissions": "rw-r--r--"
}
```

---

## 3. 下载文件

### 接口信息
- **Method**: `GET`
- **Path**: `/api/v1/pods/{pod_name}/files/download`
- **Query Parameters**:
  - `file_path` (必需): 文件路径

### cURL 示例

```bash
curl -X GET "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/download?file_path=/root/workspace/example.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -o example.txt
```

### JavaScript/Fetch 示例

```javascript
async function downloadFile(podName, filePath, downloadFileName) {
  const response = await fetch(
    `https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/download?file_path=${encodeURIComponent(filePath)}`,
    {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${yourToken}`
      }
    }
  );
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  // 获取文件 blob
  const blob = await response.blob();
  
  // 创建下载链接
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = downloadFileName || filePath.split('/').pop();
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}

// 使用示例
await downloadFile('vnc-166', '/root/workspace/example.txt', 'example.txt');
```

---

## 4. 上传文件

### 接口信息
- **Method**: `POST`
- **Path**: `/api/v1/pods/{pod_name}/files/upload`
- **Content-Type**: `multipart/form-data`
- **Form Data**:
  - `file` (必需): 文件对象
  - `dest_path` (必需): 目标路径（目录或完整文件路径）

### cURL 示例

```bash
curl -X POST "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/upload" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -F "file=@/path/to/local/file.txt" \
  -F "dest_path=/root/workspace/file.txt"
```

### JavaScript/Fetch 示例

```javascript
async function uploadFile(podName, file, destPath) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('dest_path', destPath);
  
  const response = await fetch(
    `https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/upload`,
    {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${yourToken}`
        // 注意：不要手动设置 Content-Type，浏览器会自动设置 multipart/form-data
      },
      body: formData
    }
  );
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例（从 input[type=file] 获取文件）
const fileInput = document.querySelector('input[type="file"]');
const file = fileInput.files[0];
await uploadFile('vnc-166', file, '/root/workspace/uploaded-file.txt');
```

### 响应示例

```json
{
  "status": "success",
  "message": "File uploaded successfully",
  "path": "/root/workspace/uploaded-file.txt",
  "size": 2048
}
```

---

## 5. 创建目录

### 接口信息
- **Method**: `POST`
- **Path**: `/api/v1/pods/{pod_name}/files/mkdir`
- **Query Parameters**:
  - `dir_path` (必需): 目录路径

### cURL 示例

```bash
curl -X POST "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/mkdir?dir_path=/root/workspace/new-folder" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function createDirectory(podName, dirPath) {
  const response = await fetch(
    `https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/mkdir?dir_path=${encodeURIComponent(dirPath)}`,
    {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${yourToken}`,
        'Content-Type': 'application/json'
      }
    }
  );
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
await createDirectory('vnc-166', '/root/workspace/new-folder');
```

### 响应示例

```json
{
  "status": "success",
  "message": "Directory created successfully",
  "path": "/root/workspace/new-folder"
}
```

---

## 6. 删除文件/目录

### 接口信息
- **Method**: `DELETE`
- **Path**: `/api/v1/pods/{pod_name}/files`
- **Query Parameters**:
  - `file_path` (必需): 文件或目录路径
  - `recursive` (可选): 是否递归删除（用于目录），默认 `false`

### cURL 示例

```bash
# 删除文件
curl -X DELETE "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files?file_path=/root/workspace/example.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"

# 删除目录（递归）
curl -X DELETE "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files?file_path=/root/workspace/old-folder&recursive=true" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function deleteFile(podName, filePath, recursive = false) {
  const url = new URL(`https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files`);
  url.searchParams.append('file_path', filePath);
  if (recursive) {
    url.searchParams.append('recursive', 'true');
  }
  
  const response = await fetch(url.toString(), {
    method: 'DELETE',
    headers: {
      'Authorization': `Bearer ${yourToken}`,
      'Content-Type': 'application/json'
    }
  });
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
// 删除文件
await deleteFile('vnc-166', '/root/workspace/example.txt');

// 删除目录（递归）
await deleteFile('vnc-166', '/root/workspace/old-folder', true);
```

### 响应示例

```json
{
  "status": "success",
  "message": "File deleted successfully",
  "path": "/root/workspace/example.txt"
}
```

---

## 7. 移动/重命名文件

### 接口信息
- **Method**: `PATCH`
- **Path**: `/api/v1/pods/{pod_name}/files/move`
- **Query Parameters**:
  - `source` (必需): 源路径
  - `destination` (必需): 目标路径

### cURL 示例

```bash
# 重命名文件
curl -X PATCH "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/move?source=/root/workspace/old-name.txt&destination=/root/workspace/new-name.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"

# 移动文件
curl -X PATCH "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/move?source=/root/workspace/file.txt&destination=/root/workspace/subfolder/file.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function moveFile(podName, source, destination) {
  const url = new URL(`https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/move`);
  url.searchParams.append('source', source);
  url.searchParams.append('destination', destination);
  
  const response = await fetch(url.toString(), {
    method: 'PATCH',
    headers: {
      'Authorization': `Bearer ${yourToken}`,
      'Content-Type': 'application/json'
    }
  });
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
// 重命名文件
await moveFile('vnc-166', '/root/workspace/old-name.txt', '/root/workspace/new-name.txt');

// 移动文件
await moveFile('vnc-166', '/root/workspace/file.txt', '/root/workspace/subfolder/file.txt');
```

### 响应示例

```json
{
  "status": "success",
  "message": "File moved successfully",
  "source": "/root/workspace/old-name.txt",
  "destination": "/root/workspace/new-name.txt"
}
```

---

## 8. 复制文件

### 接口信息
- **Method**: `POST`
- **Path**: `/api/v1/pods/{pod_name}/files/copy`
- **Query Parameters**:
  - `source` (必需): 源路径
  - `destination` (必需): 目标路径

### cURL 示例

```bash
curl -X POST "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/copy?source=/root/workspace/file.txt&destination=/root/workspace/file-copy.txt" \
  -H "Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88" \
  -H "Content-Type: application/json"
```

### JavaScript/Fetch 示例

```javascript
async function copyFile(podName, source, destination) {
  const url = new URL(`https://api.vnc.service.thinkgs.cn/api/v1/pods/${podName}/files/copy`);
  url.searchParams.append('source', source);
  url.searchParams.append('destination', destination);
  
  const response = await fetch(url.toString(), {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${yourToken}`,
      'Content-Type': 'application/json'
    }
  });
  
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  
  return await response.json();
}

// 使用示例
await copyFile('vnc-166', '/root/workspace/file.txt', '/root/workspace/file-copy.txt');
```

### 响应示例

```json
{
  "status": "success",
  "message": "File copied successfully",
  "source": "/root/workspace/file.txt",
  "destination": "/root/workspace/file-copy.txt"
}
```

---

## 错误处理

### 常见错误码

- `400 Bad Request`: 请求参数错误
- `403 Forbidden`: 无权限访问该 Pod
- `404 Not Found`: 文件或目录不存在
- `500 Internal Server Error`: 服务器内部错误

### 错误响应格式

```json
{
  "detail": "错误描述信息"
}
```

### JavaScript 错误处理示例

```javascript
async function apiCall(url, options) {
  try {
    const response = await fetch(url, options);
    
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || `HTTP error! status: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('API call failed:', error);
    throw error;
  }
}
```

---

## 完整示例：文件管理器类

```javascript
class PodFileManager {
  constructor(baseUrl, token, podName) {
    this.baseUrl = baseUrl;
    this.token = token;
    this.podName = podName;
  }
  
  getHeaders() {
    return {
      'Authorization': `Bearer ${this.token}`,
      'Content-Type': 'application/json'
    };
  }
  
  async listFiles(path = '/root/workspace') {
    const response = await fetch(
      `${this.baseUrl}/api/v1/pods/${this.podName}/files?path=${encodeURIComponent(path)}`,
      { headers: this.getHeaders() }
    );
    if (!response.ok) throw new Error(`Failed to list files: ${response.status}`);
    return await response.json();
  }
  
  async getFileInfo(filePath) {
    const response = await fetch(
      `${this.baseUrl}/api/v1/pods/${this.podName}/files/info?file_path=${encodeURIComponent(filePath)}`,
      { headers: this.getHeaders() }
    );
    if (!response.ok) throw new Error(`Failed to get file info: ${response.status}`);
    return await response.json();
  }
  
  async downloadFile(filePath) {
    const response = await fetch(
      `${this.baseUrl}/api/v1/pods/${this.podName}/files/download?file_path=${encodeURIComponent(filePath)}`,
      { headers: { 'Authorization': `Bearer ${this.token}` } }
    );
    if (!response.ok) throw new Error(`Failed to download file: ${response.status}`);
    return await response.blob();
  }
  
  async uploadFile(file, destPath) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('dest_path', destPath);
    
    const response = await fetch(
      `${this.baseUrl}/api/v1/pods/${this.podName}/files/upload`,
      {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${this.token}` },
        body: formData
      }
    );
    if (!response.ok) throw new Error(`Failed to upload file: ${response.status}`);
    return await response.json();
  }
  
  async createDirectory(dirPath) {
    const response = await fetch(
      `${this.baseUrl}/api/v1/pods/${this.podName}/files/mkdir?dir_path=${encodeURIComponent(dirPath)}`,
      { method: 'POST', headers: this.getHeaders() }
    );
    if (!response.ok) throw new Error(`Failed to create directory: ${response.status}`);
    return await response.json();
  }
  
  async deleteFile(filePath, recursive = false) {
    const url = new URL(`${this.baseUrl}/api/v1/pods/${this.podName}/files`);
    url.searchParams.append('file_path', filePath);
    if (recursive) url.searchParams.append('recursive', 'true');
    
    const response = await fetch(url.toString(), {
      method: 'DELETE',
      headers: this.getHeaders()
    });
    if (!response.ok) throw new Error(`Failed to delete file: ${response.status}`);
    return await response.json();
  }
  
  async moveFile(source, destination) {
    const url = new URL(`${this.baseUrl}/api/v1/pods/${this.podName}/files/move`);
    url.searchParams.append('source', source);
    url.searchParams.append('destination', destination);
    
    const response = await fetch(url.toString(), {
      method: 'PATCH',
      headers: this.getHeaders()
    });
    if (!response.ok) throw new Error(`Failed to move file: ${response.status}`);
    return await response.json();
  }
  
  async copyFile(source, destination) {
    const url = new URL(`${this.baseUrl}/api/v1/pods/${this.podName}/files/copy`);
    url.searchParams.append('source', source);
    url.searchParams.append('destination', destination);
    
    const response = await fetch(url.toString(), {
      method: 'POST',
      headers: this.getHeaders()
    });
    if (!response.ok) throw new Error(`Failed to copy file: ${response.status}`);
    return await response.json();
  }
}

// 使用示例
const fileManager = new PodFileManager(
  'https://api.vnc.service.thinkgs.cn',
  'sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88',
  'vnc-166'
);

// 列出文件
const files = await fileManager.listFiles('/root/workspace');

// 上传文件
const fileInput = document.querySelector('input[type="file"]');
await fileManager.uploadFile(fileInput.files[0], '/root/workspace/uploaded.txt');

// 创建目录
await fileManager.createDirectory('/root/workspace/new-folder');
```

---

## 注意事项

1. **Pod 名称格式**: Pod 名称必须以 `-{user_id}` 结尾，例如 `vnc-166`
2. **路径格式**: 所有路径都必须是绝对路径，以 `/` 开头
3. **默认工作目录**: 默认路径是 `/root/workspace`
4. **文件大小限制**: 上传文件时注意服务器的大小限制
5. **权限验证**: 所有操作都会验证 Pod 所有权，确保只能操作自己的 Pod
6. **错误处理**: 建议在前端实现完善的错误处理和用户提示





