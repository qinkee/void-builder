# VNC Pod 端口暴露 - 快速参考

## 访问格式

```
https://{PORT}-{user_id}.vnc.shadanai.com
```

## 支持端口

**范围**: 3000-9000  
**预配置**: 3000-3010, 5000, 5001, 8000, 8080, 8888, 9000

## 快速开始

### 1. 启动服务（在 VNC 中）

```bash
# Python
python3 -m http.server 3000

# Node.js
node app.js  # 确保监听 0.0.0.0:3000

# Flask
flask run --host=0.0.0.0 --port=8080
```

### 2. 访问服务

```
https://3000-user123.vnc.shadanai.com
https://8080-user123.vnc.shadanai.com
```

## 重要提示

✅ **必须监听 0.0.0.0**，不能只监听 localhost  
✅ **使用预配置端口**可立即访问  
✅ **支持 WebSocket** 连接  
✅ **自动 HTTPS** 加密

## 故障排查

### 502 Bad Gateway

```bash
# 检查服务是否运行
ps aux | grep python

# 检查端口监听
netstat -tlnp | grep 3000

# 确保监听 0.0.0.0
python3 -m http.server 3000 --bind 0.0.0.0
```

## 部署命令

```bash
# 部署新功能
./deploy-port-exposure.sh

# 测试连通性
kubectl apply -f test-subdomain-ingress.yaml
curl https://test.vnc.shadanai.com
```

## 文档

- 详细指南: `PORT-EXPOSURE-GUIDE.md`
- 实施总结: `PORT-EXPOSURE-IMPLEMENTATION.md`
- 项目文档: `README.md`
