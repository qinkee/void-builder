# NPM 配置说明

## 测试结果

✅ **集群内部测试通过**: Ingress 工作正常，返回 HTTP 200

## Ingress Controller 信息

- **类型**: NodePort
- **节点 IP**: 192.168.10.181
- **HTTP 端口**: 31290
- **HTTPS 端口**: 30843

## NPM 配置步骤

### 1. 登录 Nginx Proxy Manager

访问你的 NPM 管理界面

### 2. 添加/修改代理主机

**Domain Names**: `*.vnc.shadanai.com`

**Details 标签页**:
```
Scheme: http
Forward Hostname/IP: 192.168.10.181
Forward Port: 31290
Cache Assets: OFF
Block Common Exploits: ON
Websockets Support: ON
```

**SSL 标签页**:
```
SSL Certificate: 选择你的 *.vnc.shadanai.com 证书
Force SSL: ON
HTTP/2 Support: ON
HSTS Enabled: ON
```

**Advanced 标签页**:
```nginx
proxy_read_timeout 3600s;
proxy_send_timeout 3600s;
proxy_connect_timeout 3600s;
```

### 3. 保存并测试

保存配置后，访问:
```
https://test.vnc.shadanai.com
```

**预期结果**: 看到 Nginx 欢迎页面 "Welcome to nginx!"

## 故障排查

### 如果返回 502

1. **检查 NPM 到节点的网络连通性**:
   ```bash
   # 在 NPM 服务器上执行
   telnet 192.168.10.181 31290
   curl -H "Host: test.vnc.shadanai.com" http://192.168.10.181:31290
   ```

2. **检查防火墙**:
   ```bash
   # 在 K8s 节点上执行
   firewall-cmd --list-ports
   # 如果 31290 未开放，添加规则
   firewall-cmd --add-port=31290/tcp --permanent
   firewall-cmd --reload
   ```

3. **检查 NPM 日志**:
   ```bash
   docker logs <npm-container-id> --tail 100
   ```

### 如果返回 404

说明 NPM 连接到集群成功，但 Ingress 规则不匹配。检查:
- Host 头是否正确
- Ingress 规则是否生效

## 下一步

配置完成并测试通过后，执行:

```bash
cd /Users/david/ThinkgsProjects/shadan/void-builder/docker-deploy/k8s/vnc-pod-manager
./deploy-port-exposure.sh
```

这将部署端口暴露功能到生产环境。

## 清理测试资源

测试完成后，可以删除测试资源:

```bash
kubectl delete -f test-subdomain-ingress.yaml
```
