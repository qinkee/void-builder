# VNC Pod Manager API 测试指南

## 概述

本指南提供了 VNC Pod Manager API 的完整测试参考，包括文件操作和 OnlyOffice 集成接口的测试方法。

## 快速开始

### 使用测试脚本

项目提供了一个现成的测试脚本 `API_TEST_REFERENCE.sh`，可以快速验证所有接口：

```bash
./API_TEST_REFERENCE.sh
```

### 自定义测试

如果需要测试自己的 pod 和认证信息，修改以下变量：

```bash
API="https://api.vnc.service.thinkgs.cn/api/v1"
AUTH="Authorization: Bearer YOUR_TOKEN_HERE"
POD_NAME="vnc-YOUR_USER_ID"
```

## API 端点说明

### 1. 文件列表 - GET /pods/{pod_name}/files

列出 Pod 内指定目录的文件。

**请求示例：**
```bash
curl "${API}/pods/vnc-166/files?path=/home/void" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "path": "/home/void",
  "files": [
    {
      "name": "test-file.txt",
      "type": "file",
      "size": 33,
      "mtime": "2025-11-18T14:30:00"
    }
  ],
  "count": 1
}
```

**支持的路径：**
- `/home/void` - Void 用户主目录
- `/home/nodeuser` - Node 用户目录（兼容）
- `/tmp` - 临时目录

### 2. 文件上传 - POST /pods/{pod_name}/files/upload

上传文件到 Pod 内指定位置。

**请求示例：**
```bash
curl -X POST "${API}/pods/vnc-166/files/upload" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "file=@/path/to/local/file.txt" \
  -F "dest_path=/home/void/file.txt"
```

**参数说明：**
- `file`: 要上传的文件（multipart/form-data）
- `dest_path`: 目标路径，可以是：
  - 完整文件路径：`/home/void/myfile.txt`
  - 目录路径（以 / 结尾）：`/home/void/` （使用原文件名）

**响应示例：**
```json
{
  "status": "success",
  "message": "File uploaded successfully",
  "path": "/home/void/test-file.txt",
  "size": 33
}
```

### 3. 文件下载 - GET /pods/{pod_name}/files/download

从 Pod 下载文件。

**请求示例：**
```bash
curl "${API}/pods/vnc-166/files/download?file_path=/home/void/test-file.txt" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -o downloaded-file.txt
```

**响应：**
- 返回文件的二进制内容
- Content-Type 根据文件类型自动设置
- Content-Disposition 设置为 attachment

### 4. 文件信息 - GET /pods/{pod_name}/files/info

获取文件详细信息。

**请求示例：**
```bash
curl "${API}/pods/vnc-166/files/info?file_path=/home/void/test-file.txt" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "name": "test-file.txt",
  "path": "/home/void/test-file.txt",
  "type": "file",
  "size": 33,
  "mtime": "2025-11-18T14:30:00",
  "permissions": "rw-r--r--"
}
```

### 5. 创建目录 - POST /pods/{pod_name}/files/mkdir

在 Pod 内创建目录。

**请求示例：**
```bash
curl -X POST "${API}/pods/vnc-166/files/mkdir?dir_path=/home/void/mydir" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "status": "success",
  "message": "Directory created successfully",
  "path": "/home/void/mydir"
}
```

### 6. 删除文件 - DELETE /pods/{pod_name}/files

删除文件或目录。

**请求示例：**
```bash
# 删除文件
curl -X DELETE "${API}/pods/vnc-166/files?file_path=/home/void/test-file.txt" \
  -H "Authorization: Bearer YOUR_TOKEN"

# 递归删除目录
curl -X DELETE "${API}/pods/vnc-166/files?file_path=/home/void/mydir&recursive=true" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "status": "success",
  "message": "File deleted successfully",
  "path": "/home/void/test-file.txt"
}
```

### 7. 移动/重命名文件 - PATCH /pods/{pod_name}/files/move

移动或重命名文件。

**请求示例：**
```bash
curl -X PATCH "${API}/pods/vnc-166/files/move?source=/home/void/old.txt&destination=/home/void/new.txt" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "status": "success",
  "message": "File moved successfully",
  "source": "/home/void/old.txt",
  "destination": "/home/void/new.txt"
}
```

### 8. 复制文件 - POST /pods/{pod_name}/files/copy

复制文件到新位置。

**请求示例：**
```bash
curl -X POST "${API}/pods/vnc-166/files/copy?source=/home/void/original.txt&destination=/home/void/copy.txt" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**响应示例：**
```json
{
  "status": "success",
  "message": "File copied successfully",
  "source": "/home/void/original.txt",
  "destination": "/home/void/copy.txt"
}
```

### 9. OnlyOffice 预览配置 - GET /office/preview-config

获取 OnlyOffice 文档预览/编辑配置。

**请求示例：**
```bash
curl "${API}/office/preview-config?pod_name=vnc-166&file_path=/home/void/document.docx&readonly=false" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**参数说明：**
- `pod_name`: Pod 名称
- `file_path`: 文档路径
- `readonly`: 是否只读模式（默认 false）

**响应示例：**
```json
{
  "documentType": "word",
  "document": {
    "title": "document.docx",
    "url": "https://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-166/files/download?file_path=/home/void/document.docx",
    "fileType": "docx",
    "key": "vnc-166_document.docx_1234567890",
    "permissions": {
      "edit": true,
      "download": true,
      "print": true
    }
  },
  "editorConfig": {
    "mode": "edit",
    "callbackUrl": "https://api.vnc.service.thinkgs.cn/api/v1/office/callback?pod_name=vnc-166&file_path=/home/void/document.docx",
    "user": {
      "id": "166",
      "name": "User 166"
    }
  },
  "token": "eyJ0eXAiOiJKV1QiLCJhbGc..."
}
```

## 认证机制

所有接口都需要在 Header 中提供 Bearer Token：

```
Authorization: Bearer sk-YOUR_TOKEN_HERE
```

Token 格式：`sk-` 开头的字符串

Pod 名称必须以 `-{user_id}` 结尾，系统会自动验证用户只能访问自己的 Pod。

## 安全限制

### 允许访问的路径
- `/home/void/*` - Void 用户目录
- `/home/nodeuser/*` - Node 用户目录
- `/tmp/*` - 临时目录

### 禁止访问的路径
- `/etc/` - 系统配置
- `/proc/` - 进程信息
- `/sys/` - 系统信息
- `/root/` - Root 目录
- `/var/run/` - 运行时数据
- `/boot/` - 启动文件
- 包含 `..` 的路径（目录遍历攻击）

### 禁止上传的文件类型
- `.sh`, `.bash`, `.zsh` - Shell 脚本
- `.py`, `.pyc` - Python 脚本
- `.so`, `.dll` - 动态链接库

### 文件大小限制
- 最大上传文件大小：100 MB

## 错误处理

### 常见错误码

- `400` - 请求参数错误
- `401` - 未授权（Token 无效或过期）
- `403` - 禁止访问（路径不在允许范围内或文件类型不允许）
- `404` - 文件或 Pod 不存在
- `413` - 文件太大
- `500` - 服务器内部错误

### 错误响应示例

```json
{
  "detail": "Access denied: path outside allowed directories"
}
```

## 完整测试流程

参考 `API_TEST_REFERENCE.sh` 脚本，完整测试流程包括：

1. 列出初始目录（验证基本功能）
2. 上传测试文件
3. 验证文件已上传
4. 下载文件并验证内容
5. 获取 OnlyOffice 预览配置
6. 清理测试文件

## 集成建议

### Python 集成示例

```python
import requests

API_BASE = "https://api.vnc.service.thinkgs.cn/api/v1"
TOKEN = "sk-YOUR_TOKEN_HERE"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

# 上传文件
with open("local_file.txt", "rb") as f:
    files = {"file": f}
    data = {"dest_path": "/home/void/uploaded.txt"}
    response = requests.post(
        f"{API_BASE}/pods/vnc-166/files/upload",
        headers=HEADERS,
        files=files,
        data=data
    )
    print(response.json())

# 下载文件
response = requests.get(
    f"{API_BASE}/pods/vnc-166/files/download",
    headers=HEADERS,
    params={"file_path": "/home/void/uploaded.txt"}
)
with open("downloaded.txt", "wb") as f:
    f.write(response.content)
```

### JavaScript 集成示例

```javascript
const API_BASE = "https://api.vnc.service.thinkgs.cn/api/v1";
const TOKEN = "sk-YOUR_TOKEN_HERE";
const headers = { "Authorization": `Bearer ${TOKEN}` };

// 上传文件
const formData = new FormData();
formData.append("file", fileInput.files[0]);
formData.append("dest_path", "/home/void/uploaded.txt");

fetch(`${API_BASE}/pods/vnc-166/files/upload`, {
  method: "POST",
  headers: headers,
  body: formData
})
  .then(res => res.json())
  .then(data => console.log(data));

// 下载文件
fetch(`${API_BASE}/pods/vnc-166/files/download?file_path=/home/void/uploaded.txt`, {
  headers: headers
})
  .then(res => res.blob())
  .then(blob => {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "downloaded.txt";
    a.click();
  });
```

## 故障排查

### 问题：返回 403 错误
- 检查路径是否在允许范围内
- 确认文件类型是否被禁止
- 验证 Token 是否有效

### 问题：文件上传失败
- 检查文件大小是否超过 100 MB
- 确认 `dest_path` 使用 Form 参数而非 Query 参数
- 验证目标目录是否存在

### 问题：Pod 不存在
- 确认 Pod 名称格式：`vnc-{user_id}`
- 检查 Pod 是否处于 Running 状态
- 验证 Pod 所在的命名空间（通常为 `vnc-pods`）

## 技术栈

- **FastAPI**: Web 框架
- **Kubernetes Stream API**: 文件操作
- **OnlyOffice Document Server**: 文档预览/编辑
- **JWT**: OnlyOffice 认证
- **Redis**: Token 管理和缓存

## 更新日志

### 2025-11-18
- 实现文件操作基础接口（列表、上传、下载、删除、移动、复制）
- 集成 OnlyOffice Document Server
- 添加文件安全验证机制
- 修复 `_exec_command` 流数据处理 bug
- 修复文件上传参数类型问题（Query → Form）
- 更新允许路径配置以支持 `/home/void`

## 联系方式

如有问题或建议，请联系开发团队。
