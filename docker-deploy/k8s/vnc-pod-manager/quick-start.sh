#!/bin/bash

# Quick Start Guide for Node Development Image

cat << 'EOF'
╔═══════════════════════════════════════════════════════════════╗
║                Node Development Image - Quick Start           ║
╚═══════════════════════════════════════════════════════════════╝

此脚本提供了快速使用 Node 开发镜像的常用命令。

1️⃣  构建镜像
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 快速构建
./build-node-image.sh

# 强制重新构建（不使用缓存）
./build-node-image.sh --no-cache

2️⃣  测试镜像
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
./test-node-image.sh

3️⃣  本地运行
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 交互式运行
docker run -it --rm 192.168.10.252:31832/dev/node-claude:latest

# 挂载当前目录
docker run -it --rm \
  -v $(pwd):/home/nodeuser/workspace \
  192.168.10.252:31832/dev/node-claude:latest

# 使用自定义环境变量
docker run -it --rm \
  -e ANTHROPIC_AUTH_TOKEN=your-token \
  192.168.10.252:31832/dev/node-claude:latest

4️⃣  Kubernetes 部署
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 创建 Secret（可选，如果需要覆盖默认 token）
kubectl create secret generic anthropic-secret \
  --from-literal=token=your-actual-token

# 部署 Pod
kubectl apply -f node-dev-pod.yaml

# 查看 Pod 状态
kubectl get pods -l app=node-dev

# 进入容器
kubectl exec -it node-dev-pod -- /bin/bash

# 查看日志
kubectl logs node-dev-pod

# 删除 Pod
kubectl delete pod node-dev-pod

5️⃣  在容器中使用工具
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 进入容器后：

# 使用 Claude Code
claude-code
claude-code "分析项目结构"
claude-code --help

# 使用 Happy CLI
happy
happy --version

# 使用 Node.js
node --version
npm --version

# 查看环境变量
env | grep -E 'ANTHROPIC|HAPPY'

6️⃣  常见任务
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 运行 Node.js 脚本
docker run --rm -v $(pwd):/home/nodeuser/workspace \
  192.168.10.252:31832/dev/node-claude:latest \
  node script.js

# 安装 npm 包
docker run --rm -v $(pwd):/home/nodeuser/workspace \
  192.168.10.252:31832/dev/node-claude:latest \
  npm install

# 运行测试
docker run --rm -v $(pwd):/home/nodeuser/workspace \
  192.168.10.252:31832/dev/node-claude:latest \
  npm test

7️⃣  镜像信息
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
镜像地址: 192.168.10.252:31832/dev/node-claude:latest
基础镜像: node:22-bullseye-slim
架构:     linux/amd64
用户:     nodeuser
工作目录: /home/nodeuser/workspace

预装工具:
  ✓ Node.js 22.x LTS
  ✓ npm (latest)
  ✓ Claude Code CLI
  ✓ Happy CLI
  ✓ im-platform-mcp
  ✓ Git, curl, wget, vim

8️⃣  故障排查
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 检查镜像是否存在
docker images | grep node-claude

# 查看镜像详细信息
docker inspect 192.168.10.252:31832/dev/node-claude:latest

# 检查镜像架构
docker inspect 192.168.10.252:31832/dev/node-claude:latest \
  --format='{{.Architecture}}'

# 查看镜像层
docker history 192.168.10.252:31832/dev/node-claude:latest

# 运行容器并查看所有环境变量
docker run --rm 192.168.10.252:31832/dev/node-claude:latest env

9️⃣  相关文档
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- NODE_IMAGE_README.md  : 完整使用文档
- Dockerfile.node       : Dockerfile 定义
- build-node-image.sh   : 构建脚本
- test-node-image.sh    : 测试脚本
- node-dev-pod.yaml     : Kubernetes 部署示例

🔟  环境变量说明
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
镜像中预配置了以下环境变量（可通过 -e 参数覆盖）：

ANTHROPIC_BASE_URL          : API 基础 URL
ANTHROPIC_AUTH_TOKEN        : API 认证 token
ANTHROPIC_MODEL             : 主模型名称
ANTHROPIC_SMALL_FAST_MODEL  : 快速模型名称
HAPPY_SERVER_URL            : Happy 服务器 URL
HAPPY_WEBAPP_URL            : Happy Web 应用 URL

⚠️  安全提示：生产环境中建议使用 Kubernetes Secrets 管理敏感信息

╔═══════════════════════════════════════════════════════════════╗
║                    需要帮助？                                 ║
╠═══════════════════════════════════════════════════════════════╣
║  📖 查看完整文档: cat NODE_IMAGE_README.md                   ║
║  🧪 运行测试:     ./test-node-image.sh                       ║
║  🔨 重新构建:     ./build-node-image.sh --no-cache           ║
╚═══════════════════════════════════════════════════════════════╝

EOF
