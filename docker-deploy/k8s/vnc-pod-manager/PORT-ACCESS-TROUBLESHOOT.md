# 端口访问问题排查 - vnc-1

## 问题

访问 `https://3000-1.vnc.shadanai.com/` 无法连接

## 排查结果

### ✅ 已修复的问题

1. **Service 缺失** - 已创建 `vnc-service-1`
2. **Ingress 缺失** - 已创建 `vnc-ingress-1`
3. **网络路由** - Ingress 工作正常（返回 403）

### ❌ 当前问题

**Pod 内没有服务在 3000 端口监听**

检查结果：
- Pod 内有 vite 进程运行（默认端口 5173）
- 没有进程监听 3000 端口
- 从集群内访问 3000 端口超时

## 解决方案

### 方法 1: 启动服务在 3000 端口

在 VNC 桌面的终端中运行：

```bash
# Python HTTP 服务器
python3 -m http.server 3000 --bind 0.0.0.0

# 或者 Node.js 服务
cd /path/to/your/app
PORT=3000 npm start

# 或者修改 vite 配置使用 3000 端口
vite --port 3000 --host 0.0.0.0
```

**重要**: 必须监听 `0.0.0.0`，不能只监听 `localhost` 或 `127.0.0.1`

### 方法 2: 使用 vite 的实际端口

如果 vite 在 5173 端口运行，需要：

1. 添加 5173 端口到 Service：
```bash
kubectl patch svc vnc-service-1 -n vnc-pods --type='json' -p='[
  {"op": "add", "path": "/spec/ports/-", "value": {
    "name": "user-port-5173",
    "port": 5173,
    "targetPort": 5173,
    "protocol": "TCP"
  }}
]'
```

2. 添加 5173 端口到 Ingress：
```bash
kubectl patch ingress vnc-ingress-1 -n vnc-pods --type='json' -p='[
  {"op": "add", "path": "/spec/rules/-", "value": {
    "host": "5173-1.vnc.shadanai.com",
    "http": {
      "paths": [{
        "path": "/",
        "pathType": "Prefix",
        "backend": {
          "service": {
            "name": "vnc-service-1",
            "port": {"number": 5173}
          }
        }
      }]
    }
  }}
]'
```

3. 访问: `https://5173-1.vnc.shadanai.com/`

## 验证

### 检查端口监听

在 VNC 终端中：

```bash
# 检查 3000 端口
netstat -tlnp | grep 3000

# 或使用 ss
ss -tlnp | grep 3000

# 或使用 lsof
lsof -i :3000
```

**预期**: 应该看到进程在监听 `0.0.0.0:3000` 或 `:::3000`

### 测试本地访问

在 VNC 终端中：

```bash
curl http://localhost:3000
```

**预期**: 应该返回内容，不是连接拒绝

### 测试外部访问

在本地浏览器：

```
https://3000-1.vnc.shadanai.com/
```

**预期**: 应该看到服务内容

## 常见错误

### 错误 1: 只监听 localhost

```bash
# ❌ 错误 - 只监听 localhost
python3 -m http.server 3000 --bind 127.0.0.1

# ✅ 正确 - 监听所有接口
python3 -m http.server 3000 --bind 0.0.0.0
```

### 错误 2: 端口被占用

```bash
# 检查端口占用
lsof -i :3000

# 杀死占用进程
kill <PID>
```

### 错误 3: 防火墙阻止

```bash
# 检查防火墙（通常容器内没有防火墙）
iptables -L -n
```

## 已创建的资源

### Service: vnc-service-1

包含端口：
- 5901 (VNC)
- 6080 (noVNC)
- 22 (SSH)
- 18789 (Moltbot)
- 3000 (用户服务)
- 8080 (用户服务)
- 8888 (用户服务)

### Ingress: vnc-ingress-1

包含规则：
- `3000-1.vnc.shadanai.com` → Service:3000

## 下一步

1. **在 VNC 中启动服务**在 3000 端口
2. **验证服务监听** `0.0.0.0:3000`
3. **测试访问** `https://3000-1.vnc.shadanai.com/`

## 添加更多端口

如需暴露其他端口，使用以下命令：

```bash
# 添加端口到 Service
kubectl patch svc vnc-service-1 -n vnc-pods --type='json' -p='[
  {"op": "add", "path": "/spec/ports/-", "value": {
    "name": "user-port-<PORT>",
    "port": <PORT>,
    "targetPort": <PORT>,
    "protocol": "TCP"
  }}
]'

# 添加端口到 Ingress
kubectl patch ingress vnc-ingress-1 -n vnc-pods --type='json' -p='[
  {"op": "add", "path": "/spec/rules/-", "value": {
    "host": "<PORT>-1.vnc.shadanai.com",
    "http": {
      "paths": [{
        "path": "/",
        "pathType": "Prefix",
        "backend": {
          "service": {
            "name": "vnc-service-1",
            "port": {"number": <PORT>}
          }
        }
      }]
    }
  }}
]'
```

---

**状态**: Service 和 Ingress 已创建  
**待完成**: 在 VNC 中启动服务在 3000 端口
