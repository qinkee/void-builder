# Node Development Image with Claude Code & Happy CLI

这是一个基于 Node.js 的轻量级开发镜像，预装了 Claude Code 和 Happy CLI。

## 特性

- **基础镜像**: Node.js 22 LTS (Debian Bullseye Slim)
- **预装工具**:
  - Node.js 22.x (LTS)
  - npm (最新版本)
  - Claude Code CLI
  - Happy CLI
  - im-platform-mcp
  - Git, curl, wget, vim 等基础工具

- **预配置环境变量**:
  - `ANTHROPIC_BASE_URL`: https://api.moonshot.cn/anthropic
  - `ANTHROPIC_AUTH_TOKEN`: (默认配置)
  - `ANTHROPIC_MODEL`: kimi-k2-turbo-preview
  - `ANTHROPIC_SMALL_FAST_MODEL`: kimi-k2-thinking
  - `HAPPY_SERVER_URL`: https://happy.shadanai.com
  - `HAPPY_WEBAPP_URL`: https://happy.shadanai.com

## 构建镜像

### 快速构建（使用缓存）
```bash
./build-node-image.sh
```

### 强制重新构建（不使用缓存）
```bash
./build-node-image.sh --no-cache
```

构建完成后，镜像将自动推送到私有仓库：
- **镜像地址**: `192.168.10.252:31832/dev/node-claude:latest`

## 使用方式

### 1. 本地运行（交互式）
```bash
docker run -it --rm 192.168.10.252:31832/dev/node-claude:latest
```

### 2. 挂载本地代码目录
```bash
docker run -it --rm \
  -v $(pwd):/home/nodeuser/workspace \
  192.168.10.252:31832/dev/node-claude:latest
```

### 3. 覆盖环境变量
```bash
docker run -it --rm \
  -e ANTHROPIC_AUTH_TOKEN=your-custom-token \
  -e ANTHROPIC_MODEL=your-model \
  192.168.10.252:31832/dev/node-claude:latest
```

### 4. 运行特定命令
```bash
# 检查 Node 版本
docker run --rm 192.168.10.252:31832/dev/node-claude:latest node --version

# 运行 Claude Code
docker run -it --rm 192.168.10.252:31832/dev/node-claude:latest claude-code

# 运行 Happy CLI
docker run -it --rm 192.168.10.252:31832/dev/node-claude:latest happy
```

## 在 Kubernetes 中使用

### 创建 Pod
```yaml
apiVersion: v1
kind: Pod
metadata:
  name: node-dev-pod
spec:
  containers:
  - name: node-dev
    image: 192.168.10.252:31832/dev/node-claude:latest
    command: ["/bin/bash"]
    args: ["-c", "sleep infinity"]
    env:
    - name: ANTHROPIC_AUTH_TOKEN
      valueFrom:
        secretKeyRef:
          name: anthropic-secret
          key: token
    volumeMounts:
    - name: workspace
      mountPath: /home/nodeuser/workspace
  volumes:
  - name: workspace
    emptyDir: {}
```

### 执行命令
```bash
# 进入容器
kubectl exec -it node-dev-pod -- /bin/bash

# 直接运行命令
kubectl exec node-dev-pod -- claude-code --version
kubectl exec node-dev-pod -- happy --version
```

## 容器内工作流程

### 1. Claude Code
```bash
# 交互式使用
claude-code

# 执行特定任务
claude-code "分析当前项目结构"

# 查看帮助
claude-code --help
```

### 2. Happy CLI
```bash
# 启动 Happy
happy

# 查看版本
happy --version

# 查看帮助
happy --help
```

### 3. im-platform-mcp
```bash
# 检查安装
npm list -g im-platform-mcp

# 使用 im-platform-mcp
# (根据实际用途添加命令)
```

## 目录结构

```
/home/nodeuser/
├── workspace/          # 工作目录（建议挂载外部卷）
├── .bashrc            # 包含环境变量配置
└── README.md          # 容器使用说明
```

## 与 VNC Desktop 镜像的区别

| 特性 | Node 开发镜像 | VNC Desktop 镜像 |
|------|--------------|------------------|
| 基础镜像 | node:22-bullseye-slim | ubuntu:22.04 |
| 镜像大小 | ~400MB | ~2.5GB |
| 桌面环境 | ❌ | ✅ XFCE4 |
| VNC 访问 | ❌ | ✅ |
| SSH 访问 | ❌ | ✅ |
| Void 编辑器 | ❌ | ✅ |
| Claude Code | ✅ | ✅ |
| Happy CLI | ✅ | ✅ |
| 使用场景 | CLI 开发/CI/CD | 图形界面开发 |

## 镜像信息

- **仓库**: `192.168.10.252:31832/dev/node-claude`
- **标签**: `latest`
- **架构**: `linux/amd64`
- **用户**: `nodeuser` (非 root)
- **工作目录**: `/home/nodeuser/workspace`

## 安全注意事项

⚠️ **警告**: 默认环境变量中包含 API token，这仅适用于开发/测试环境。

在生产环境中，请：
1. 使用 Kubernetes Secrets 管理敏感信息
2. 通过环境变量覆盖默认配置
3. 不要在镜像中硬编码敏感信息

### 使用 Secrets 的示例

```yaml
# 1. 创建 Secret
kubectl create secret generic anthropic-secret \
  --from-literal=token=your-real-token

# 2. 在 Pod 中引用
apiVersion: v1
kind: Pod
metadata:
  name: secure-node-dev
spec:
  containers:
  - name: node-dev
    image: 192.168.10.252:31832/dev/node-claude:latest
    env:
    - name: ANTHROPIC_AUTH_TOKEN
      valueFrom:
        secretKeyRef:
          name: anthropic-secret
          key: token
```

## 故障排查

### 检查镜像是否正确构建
```bash
docker images | grep node-claude
```

### 检查已安装的工具
```bash
docker run --rm 192.168.10.252:31832/dev/node-claude:latest bash -c "
  node --version && \
  npm --version && \
  claude-code --version && \
  happy --version
"
```

### 检查环境变量
```bash
docker run --rm 192.168.10.252:31832/dev/node-claude:latest env | grep -E 'ANTHROPIC|HAPPY'
```

## 更新镜像

当需要更新预装工具或修改配置时：

1. 修改 `Dockerfile.node`
2. 运行构建脚本：
   ```bash
   ./build-node-image.sh --no-cache
   ```
3. 更新 Kubernetes 中的 Pod：
   ```bash
   kubectl delete pod node-dev-pod
   kubectl apply -f pod.yaml
   ```

## 相关文件

- `Dockerfile.node` - Dockerfile 定义
- `build-node-image.sh` - 构建脚本
- `build-vnc-image.sh` - VNC Desktop 镜像构建脚本（原有）
