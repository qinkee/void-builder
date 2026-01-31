# VNC 容器会话自动管理实施总结

## 问题
VNC 容器中启动过多 Happy CLI 会话导致内存不足，每个会话都会 spawn 一个进程。

## 解决方案
实现了一个后台会话管理器，自动监控和清理会话：
- 优先终止1小时无活动的空闲会话
- 如果没有空闲会话，终止最老的会话
- 永远不拒绝新会话创建
- 默认最大会话数：5个

## 实施内容

### 1. 会话管理脚本 (`session-manager.sh`)
**位置：** `/session-manager.sh`

**功能：**
- 每30秒检查一次会话数量
- 通过 `ps` 统计 happy 进程数（排除 daemon）
- 通过检查 `~/.claude/*.jsonl` 文件的修改时间判断空闲状态
- 超过限制时自动终止会话（优先空闲会话）
- 所有操作记录到 `/var/log/session-manager.log`

**配置参数：**
- `MAX_SESSIONS`: 最大会话数（默认5）
- `IDLE_TIMEOUT_HOURS`: 空闲超时小时数（默认1）

### 2. 容器启动集成 (`init-happy.sh`)
**修改：** 在 daemon 监控循环之前启动会话管理器

```bash
# Start session manager in background
if [ -f /usr/local/bin/session-manager.sh ]; then
    echo "✓ Starting session manager (max: ${MAX_SESSIONS:-5}, idle timeout: ${IDLE_TIMEOUT_HOURS:-1}h)"
    /usr/local/bin/session-manager.sh &
fi
```

### 3. Kubernetes 配置

#### ConfigMap (`k8s/configmap.yaml`)
添加了会话管理配置：
```yaml
# Session Management
MAX_SESSIONS: "5"
IDLE_TIMEOUT_HOURS: "1"
```

#### Pod 环境变量 (`app/core/k8s_client.py`)
在 `create_vnc_pod` 函数中添加了从 ConfigMap 读取的环境变量：
```python
client.V1EnvVar(
    name="MAX_SESSIONS",
    value_from=client.V1EnvVarSource(
        config_map_key_ref=client.V1ConfigMapKeySelector(
            name="vnc-manager-config",
            key="MAX_SESSIONS"
        )
    )
),
client.V1EnvVar(
    name="IDLE_TIMEOUT_HOURS",
    value_from=client.V1EnvVarSource(
        config_map_key_ref=client.V1ConfigMapKeySelector(
            name="vnc-manager-config",
            key="IDLE_TIMEOUT_HOURS"
        )
    )
)
```

## 部署步骤

### 1. 更新 ConfigMap
```bash
kubectl apply -f k8s/configmap.yaml
```

### 2. 重新构建 VNC 镜像
需要将 `session-manager.sh` 复制到镜像中的 `/usr/local/bin/` 目录：

在 VNC Dockerfile 中添加：
```dockerfile
COPY session-manager.sh /usr/local/bin/session-manager.sh
RUN chmod +x /usr/local/bin/session-manager.sh
```

然后重新构建镜像：
```bash
# 根据 README.md 中的说明
docker build -t vnc-void-desktop:latest -f ../../Dockerfile ../..
docker push 192.168.10.252:31832/vnc/happy-claude:latest
```

### 3. 重启现有 Pod
```bash
# 重启所有 VNC Pod 以应用新配置
kubectl delete pods -n vnc-pods --all
```

或者通过 API 重启单个 Pod：
```bash
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-{user_id}/restart \
  -H "Authorization: Bearer your-token"
```

## 验证

### 1. 检查会话管理器是否运行
```bash
kubectl exec -n vnc-pods vnc-{user_id} -- ps aux | grep session-manager
```

### 2. 查看会话管理日志
```bash
kubectl exec -n vnc-pods vnc-{user_id} -- tail -f /var/log/session-manager.log
```

### 3. 测试会话限制
在容器中启动多个会话，观察是否自动清理：
```bash
# 启动6个会话（超过限制）
for i in {1..6}; do
  kubectl exec -n vnc-pods vnc-{user_id} -- bash -c "happy &"
done

# 等待30秒后检查
sleep 30
kubectl exec -n vnc-pods vnc-{user_id} -- ps aux | grep happy | grep -v daemon
```

## 调整配置

如需调整会话限制，修改 ConfigMap：
```bash
kubectl edit configmap vnc-manager-config -n vnc-system
```

修改后重启 Pod 生效：
```bash
kubectl delete pod vnc-{user_id} -n vnc-pods
```

## 监控

查看会话管理器日志：
```bash
# 实时监控
kubectl exec -n vnc-pods vnc-{user_id} -- tail -f /var/log/session-manager.log

# 查看最近的操作
kubectl exec -n vnc-pods vnc-{user_id} -- tail -50 /var/log/session-manager.log
```

日志示例：
```
[2026-01-30 13:50:00] Session manager started (max: 5, idle timeout: 1h)
[2026-01-30 14:20:00] Session limit exceeded (6 > 5)
[2026-01-30 14:20:00] Found idle session (PID: 12345, idle > 1h)
[2026-01-30 14:20:00] Terminating session (PID: 12345)
```

## 注意事项

1. **镜像更新必需**：`session-manager.sh` 需要打包到 VNC 镜像中
2. **现有 Pod 需重启**：配置更改后需要重启 Pod 才能生效
3. **日志位置**：会话管理日志在 `/var/log/session-manager.log`
4. **优雅终止**：使用 SIGTERM (kill -15) 优先，失败后才使用 SIGKILL (kill -9)
5. **空闲判断**：基于 `~/.claude/*.jsonl` 文件的修改时间，如果会话目录不存在则按进程启动时间判断

## 故障排查

### 会话管理器未启动
```bash
# 检查脚本是否存在
kubectl exec -n vnc-pods vnc-{user_id} -- ls -la /usr/local/bin/session-manager.sh

# 手动启动测试
kubectl exec -n vnc-pods vnc-{user_id} -- /usr/local/bin/session-manager.sh
```

### 会话未被清理
```bash
# 检查环境变量
kubectl exec -n vnc-pods vnc-{user_id} -- env | grep -E "MAX_SESSIONS|IDLE_TIMEOUT"

# 检查会话数量
kubectl exec -n vnc-pods vnc-{user_id} -- ps aux | grep happy | grep -v daemon | wc -l

# 查看日志
kubectl exec -n vnc-pods vnc-{user_id} -- cat /var/log/session-manager.log
```
