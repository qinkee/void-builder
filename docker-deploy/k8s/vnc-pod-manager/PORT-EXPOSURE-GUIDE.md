# VNC Pod 端口暴露使用指南

## 概述

VNC Pod Manager 支持将用户在 VNC 容器内启动的服务通过 HTTPS 暴露到公网，方便用户开发和测试 Web 应用。

## 访问方式

### 端口子域名格式

```
https://{PORT}-{user_id}.vnc.shadanai.com
```

**示例**:
- 用户 `user123` 在端口 `3000` 启动服务
- 访问地址: `https://3000-user123.vnc.shadanai.com`

## 支持的端口范围

- **完整范围**: 3000-9000
- **预配置端口**: 3000-3010, 5000, 5001, 8000, 8080, 8888, 9000

预配置端口有独立的 Ingress 规则，可以立即使用。其他端口可能需要联系管理员添加规则。

## 快速开始

### 步骤 1: 创建 VNC Pod

```bash
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" \
  -H "Content-Type: application/json"
```

### 步骤 2: 访问 VNC 桌面

打开浏览器访问:
```
https://vnc.service.thinkgs.cn/user/user123/novnc/vnc.html
```

### 步骤 3: 在 VNC 中启动服务

在 VNC 桌面的终端中运行:

```bash
# Python HTTP 服务器
python3 -m http.server 3000

# Node.js 应用
cd /path/to/app && npm start  # 假设监听 3000 端口

# Flask 应用
flask run --host=0.0.0.0 --port=8080

# 任意服务，确保监听 0.0.0.0
```

**重要**: 服务必须监听 `0.0.0.0`，不能只监听 `localhost` 或 `127.0.0.1`

### 步骤 4: 访问你的服务

打开浏览器访问:
```
https://3000-user123.vnc.shadanai.com
```

## 使用示例

### 示例 1: Python Web 服务

```bash
# 在 VNC 终端中
cd ~/workspace
echo "<h1>Hello World</h1>" > index.html
python3 -m http.server 3000
```

访问: `https://3000-user123.vnc.shadanai.com`

### 示例 2: Node.js Express 应用

```bash
# 在 VNC 终端中
cd ~/workspace
npm init -y
npm install express

# 创建 app.js
cat > app.js <<'EOF'
const express = require('express');
const app = express();

app.get('/', (req, res) => {
  res.send('<h1>Hello from Express!</h1>');
});

app.listen(8080, '0.0.0.0', () => {
  console.log('Server running on port 8080');
});
EOF

# 启动服务
node app.js
```

访问: `https://8080-user123.vnc.shadanai.com`

### 示例 3: Flask API

```bash
# 在 VNC 终端中
cd ~/workspace
pip install flask

# 创建 app.py
cat > app.py <<'EOF'
from flask import Flask, jsonify

app = Flask(__name__)

@app.route('/')
def hello():
    return jsonify({"message": "Hello from Flask!"})

@app.route('/api/data')
def data():
    return jsonify({"data": [1, 2, 3, 4, 5]})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
EOF

# 启动服务
python app.py
```

访问: `https://5000-user123.vnc.shadanai.com`

### 示例 4: 多端口同时运行

```bash
# 终端 1: 前端服务
cd ~/workspace/frontend
python3 -m http.server 3000 &

# 终端 2: 后端 API
cd ~/workspace/backend
flask run --host=0.0.0.0 --port=8080 &

# 终端 3: 数据库管理界面
cd ~/workspace/admin
python3 -m http.server 8888 &
```

访问:
- 前端: `https://3000-user123.vnc.shadanai.com`
- 后端: `https://8080-user123.vnc.shadanai.com`
- 管理: `https://8888-user123.vnc.shadanai.com`

## 常见问题

### Q: 为什么访问返回 502 Bad Gateway？

**可能原因**:
1. 服务未启动或已停止
2. 服务监听的是 `localhost` 而不是 `0.0.0.0`
3. 端口号不匹配

**解决方法**:
```bash
# 检查服务是否运行
ps aux | grep python
ps aux | grep node

# 检查端口监听
netstat -tlnp | grep 3000

# 确保服务监听 0.0.0.0
# 错误: python3 -m http.server 3000 --bind 127.0.0.1
# 正确: python3 -m http.server 3000 --bind 0.0.0.0
```

### Q: 如何使用其他端口（非预配置端口）？

预配置端口（3000-3010, 5000, 5001, 8000, 8080, 8888, 9000）可以立即使用。

如果需要使用其他端口（如 6666），请联系管理员添加 Ingress 规则，或使用预配置端口。

### Q: 如何查看服务日志？

```bash
# 在 VNC 终端中查看服务输出
# 如果服务在后台运行，查看日志文件
tail -f ~/workspace/app.log

# 或者在前台运行服务，直接查看输出
python3 -m http.server 3000
```

### Q: 支持 WebSocket 吗？

是的，支持 WebSocket 连接。Ingress 已配置 WebSocket 支持。

示例:
```javascript
// 在你的前端代码中
const ws = new WebSocket('wss://8080-user123.vnc.shadanai.com/ws');
ws.onopen = () => console.log('Connected');
```

### Q: 如何停止服务？

```bash
# 如果服务在前台运行，按 Ctrl+C

# 如果服务在后台运行
# 查找进程
ps aux | grep python

# 停止进程
kill <PID>

# 或者停止所有 Python HTTP 服务器
pkill -f "python3 -m http.server"
```

## 安全注意事项

1. **不要暴露敏感信息**: 确保你的服务不会泄露敏感数据
2. **使用环境变量**: 不要在代码中硬编码密码和密钥
3. **限制访问**: 如果需要，在应用层实现身份验证
4. **HTTPS 加密**: 所有流量都通过 HTTPS 加密传输

## 性能优化

1. **使用生产服务器**: 
   - Python: 使用 gunicorn 而不是开发服务器
   - Node.js: 使用 PM2 管理进程

2. **资源限制**: 
   - 注意 Pod 的 CPU 和内存限制
   - 避免运行资源密集型任务

3. **日志管理**:
   - 定期清理日志文件
   - 使用日志轮转

## API 响应示例

创建 Pod 后，API 会返回端口访问信息：

```json
{
  "status": "created",
  "pod_name": "vnc-user123",
  "access_info": {
    "vnc": {
      "novnc_url": "https://vnc.service.thinkgs.cn/user/user123/novnc/vnc.html"
    },
    "port_subdomain_access": {
      "pattern": "https://{PORT}-user123.vnc.shadanai.com",
      "supported_ports": "3000-9000",
      "common_ports_with_rules": "3000-3010, 5000, 5001, 8000, 8080, 8888, 9000",
      "examples": {
        "3000": "https://3000-user123.vnc.shadanai.com",
        "8080": "https://8080-user123.vnc.shadanai.com",
        "8888": "https://8888-user123.vnc.shadanai.com"
      },
      "instructions": [
        "1. Start your service in VNC on any port (e.g., 3000)",
        "2. Access it via: https://{PORT}-user123.vnc.shadanai.com",
        "3. Example: python3 -m http.server 3000",
        "4. Then visit: https://3000-user123.vnc.shadanai.com"
      ]
    }
  }
}
```

## 故障排查

### 检查 Ingress 规则

```bash
# 查看用户的 Ingress
kubectl get ingress -n vnc-pods | grep user123

# 查看详细信息
kubectl describe ingress vnc-ingress-user123 -n vnc-pods
```

### 检查 Service

```bash
# 查看 Service
kubectl get svc -n vnc-pods | grep user123

# 检查端口是否暴露
kubectl get svc vnc-service-user123 -n vnc-pods -o yaml | grep "port:"
```

### 测试内部连通性

```bash
# 在 VNC 终端中测试
curl http://localhost:3000

# 从集群内测试
kubectl run test-curl --rm -it --image=curlimages/curl -- \
  curl http://vnc-service-user123.vnc-pods:3000
```

## 联系支持

如果遇到问题，请提供以下信息：
- 用户 ID
- 端口号
- 错误信息
- 服务启动命令

联系方式: [提交 Issue](https://github.com/your-repo/issues)
