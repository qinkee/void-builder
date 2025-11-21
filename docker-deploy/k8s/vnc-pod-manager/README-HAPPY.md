# Happy CLI Docker Container

自动化、持久化的 Happy CLI 容器，支持环境变量配置和会话恢复。

## 快速开始

### 1. 获取认证凭据

**方式 A: 从现有 Happy 安装提取**

```bash
./extract-credentials.sh
```

**方式 B: 新建认证**

```bash
# 在本机运行
happy auth login

# 然后提取凭据
./extract-credentials.sh
```

### 2. 配置环境变量

编辑 `docker-compose.yml`，取消注释并填入凭据：

```yaml
environment:
  HAPPY_AUTH_TOKEN: "your-token-here"
  HAPPY_AUTH_PUBLIC_KEY: "your-public-key-base64"
  HAPPY_AUTH_MACHINE_KEY: "your-machine-key-base64"
```

### 3. 启动容器

```bash
# 使用 docker-compose
docker-compose up -d

# 或使用 docker run
docker run -d \
  -e HAPPY_AUTH_TOKEN="xxx" \
  -e HAPPY_AUTH_PUBLIC_KEY="xxx" \
  -e HAPPY_AUTH_MACHINE_KEY="xxx" \
  -v happy-data:/root/.happy \
  --name happy-node \
  192.168.10.252:31832/dev/node-claude:latest
```

### 4. 测试

```bash
# 查看日志
docker logs happy-node

# 检查 daemon 状态
docker exec happy-node happy daemon status

# 列出 daemon 活动会话
docker exec happy-node happy daemon list

# 进入容器交互式使用
docker exec -it happy-node happy

# 列出所有历史会话（用于恢复）
docker exec happy-node list-sessions.sh

# 恢复上一次会话
docker exec -it happy-node happy --resume

# 恢复特定会话
docker exec -it happy-node happy --resume <session-id>
```

## Kubernetes 部署

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: happy-credentials
type: Opaque
stringData:
  HAPPY_AUTH_TOKEN: "your-token"
  HAPPY_AUTH_PUBLIC_KEY: "your-public-key"
  HAPPY_AUTH_MACHINE_KEY: "your-machine-key"
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: happy-data
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: claude-sessions
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 5Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: happy-node
spec:
  replicas: 1
  selector:
    matchLabels:
      app: happy-node
  template:
    metadata:
      labels:
        app: happy-node
    spec:
      containers:
      - name: happy
        image: 192.168.10.252:31832/dev/node-claude:latest
        envFrom:
        - secretRef:
            name: happy-credentials
        volumeMounts:
        - name: happy-data
          mountPath: /root/.happy
        - name: claude-sessions
          mountPath: /root/.claude
      volumes:
      - name: happy-data
        persistentVolumeClaim:
          claimName: happy-data
      - name: claude-sessions
        persistentVolumeClaim:
          claimName: claude-sessions
```

## 持久化说明

- **凭据**: 存储在 `/root/.happy/access.key`
- **设置**: 存储在 `/root/.happy/settings.json`
- **日志**: 存储在 `/root/.happy/logs/`
- **会话历史**: 存储在 `/root/.claude/projects/` (用于 --resume)
- **卷**: 必须挂载 `/root/.happy` 和 `/root/.claude` 以保持身份和会话历史

## 会话恢复

Happy CLI 支持恢复中断的会话：

```bash
# 列出所有可用会话
docker exec happy-node list-sessions.sh

# 恢复最后一个会话
docker exec -it happy-node happy --resume

# 恢复特定会话 ID
docker exec -it happy-node happy --resume abc123-def456-...

# 自动恢复（推荐）
docker exec -it happy-node auto-resume.sh resume

# 容器重启后会话自动保持
docker restart happy-node
docker exec -it happy-node auto-resume.sh resume  # 自动恢复上次会话
```

### 会话持久化机制

1. **会话历史文件**: 存储在 `/root/.claude/projects/*.jsonl`
   - ✅ 通过 volume 持久化
   - ✅ 容器重启不会丢失
   - ✅ 包含完整对话历史

2. **自动恢复**: 使用 `auto-resume.sh`
   - 自动记录最后一个会话 ID
   - 容器重启后可直接恢复
   - 从上次中断的地方继续

3. **注意事项**:
   - Daemon 重启会终止活动会话
   - 但历史记录完全保留
   - 使用 `--resume` 可无缝继续对话

## 环境变量

必需：
- `HAPPY_AUTH_TOKEN` - 认证令牌
- `HAPPY_AUTH_PUBLIC_KEY` - 公钥 (base64)
- `HAPPY_AUTH_MACHINE_KEY` - 机器密钥 (base64)

可选：
- `HAPPY_MACHINE_ID` - 机器 ID
- `HAPPY_SERVER_URL` - Happy 服务器地址
- `HAPPY_HOME_DIR` - Happy 数据目录 (默认: /root/.happy)
