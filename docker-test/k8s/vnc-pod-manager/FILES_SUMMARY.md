# Node 开发镜像文件清单

本文档列出了为构建和使用 Node 开发镜像而创建的所有文件。

## 📦 新增文件清单

### 1. 核心文件

#### `Dockerfile.node` (3.4K)
- **用途**: Node 开发环境的 Docker 镜像定义
- **基础镜像**: `node:22-bullseye-slim`
- **特性**:
  - 预装 Node.js 22 LTS
  - 预装 Claude Code CLI
  - 预装 Happy CLI
  - 预装 im-platform-mcp
  - 预配置环境变量（Anthropic API, Happy）
  - 非 root 用户 (nodeuser)
  - 工作目录: `/home/nodeuser/workspace`

### 2. 构建和测试脚本

#### `build-node-image.sh` (3.6K) 🔨
- **用途**: 自动化构建 Node 开发镜像
- **功能**:
  - 自动登录到私有 Docker 仓库
  - 构建 linux/amd64 架构镜像
  - 推送到 Nexus 仓库
  - 支持 `--no-cache` 强制重建
  - 验证镜像架构
  - 显示预装工具版本
- **使用**: `./build-node-image.sh [--no-cache]`

#### `test-node-image.sh` (4.2K) 🧪
- **用途**: 自动化测试 Node 开发镜像
- **测试项**:
  - Node.js 和 npm 安装
  - Claude Code CLI 安装
  - Happy CLI 安装
  - im-platform-mcp 安装
  - 环境变量配置
  - 工作目录权限
  - README 文件存在
- **使用**: `./test-node-image.sh`

### 3. Kubernetes 配置

#### `node-dev-pod.yaml` (3.6K) ☸️
- **用途**: Kubernetes 部署配置示例
- **包含**:
  - Pod 定义（基础开发环境）
  - Secret 创建示例
  - Service 定义
  - PersistentVolumeClaim 示例
  - Deployment 定义（多副本）
- **特性**:
  - 资源限制配置
  - 健康检查配置
  - 环境变量管理
  - 卷挂载配置

### 4. 文档

#### `NODE_IMAGE_README.md` (5.4K) 📖
- **用途**: Node 开发镜像完整使用文档
- **章节**:
  - 特性介绍
  - 构建指南
  - 使用方式（Docker & K8s）
  - 容器内工作流程
  - 与 VNC Desktop 镜像对比
  - 安全注意事项
  - 故障排查
  - 更新镜像

#### `IMAGE_COMPARISON.md` (11.7K) 📊
- **用途**: Node 开发镜像 vs VNC Desktop 镜像详细对比
- **内容**:
  - 功能对比表
  - 资源需求对比
  - 性能对比
  - 成本对比
  - 使用场景建议
  - 混合使用场景
  - 迁移指南

#### `quick-start.sh` (3.8K) 🚀
- **用途**: 快速开始指南（可执行）
- **显示**:
  - 构建命令
  - 测试命令
  - 本地运行命令
  - Kubernetes 部署命令
  - 常见任务示例
  - 故障排查命令
  - 环境变量说明

## 📁 文件组织结构

```
docker-test/k8s/vnc-pod-manager/
├── Dockerfile.node           # Node 开发环境 Dockerfile
├── build-node-image.sh       # 构建脚本 ⭐
├── test-node-image.sh        # 测试脚本 ⭐
├── node-dev-pod.yaml         # K8s 部署配置
├── NODE_IMAGE_README.md      # 完整使用文档 📖
├── IMAGE_COMPARISON.md       # 镜像对比文档 📊
├── quick-start.sh            # 快速开始指南 🚀
└── FILES_SUMMARY.md          # 本文件

# 原有文件（未修改）
├── Dockerfile                # VNC Desktop Dockerfile
├── build-vnc-image.sh        # VNC 镜像构建脚本
└── ...                       # 其他原有文件
```

## 🎯 快速使用流程

### 第一次使用

```bash
# 1. 查看快速开始指南
./quick-start.sh

# 2. 构建镜像
./build-node-image.sh

# 3. 测试镜像
./test-node-image.sh

# 4. 本地运行测试
docker run -it --rm 192.168.10.252:31832/dev/node-claude:latest

# 5. 部署到 K8s
kubectl apply -f node-dev-pod.yaml

# 6. 进入容器
kubectl exec -it node-dev-pod -- /bin/bash
```

### 日常使用

```bash
# 更新镜像
./build-node-image.sh --no-cache

# 测试镜像
./test-node-image.sh

# 部署/更新
kubectl apply -f node-dev-pod.yaml
```

## 📝 使用说明

### 构建镜像

```bash
# 普通构建
./build-node-image.sh

# 强制重建（不使用缓存）
./build-node-image.sh --no-cache
```

**输出信息**:
- ✅ 登录状态
- 📦 构建进度
- 🚀 推送状态
- 🔍 架构验证
- 📊 工具版本信息

### 测试镜像

```bash
./test-node-image.sh
```

**测试内容**:
- 10 项自动化测试
- 详细版本信息
- 环境变量检查
- 测试通过/失败统计

### 部署到 Kubernetes

```bash
# 创建 Secret（可选）
kubectl create secret generic anthropic-secret \
  --from-literal=token=your-token

# 部署 Pod
kubectl apply -f node-dev-pod.yaml

# 查看状态
kubectl get pods -l app=node-dev

# 进入容器
kubectl exec -it node-dev-pod -- /bin/bash
```

## 🔧 自定义配置

### 修改镜像配置

编辑 `Dockerfile.node`:
```dockerfile
# 修改环境变量
ENV ANTHROPIC_AUTH_TOKEN=your-token

# 添加额外的 npm 包
RUN npm install -g your-package

# 修改用户名
RUN useradd -m -s /bin/bash myuser
```

### 修改构建脚本

编辑 `build-node-image.sh`:
```bash
# 修改镜像名称
IMAGE_NAME="dev/my-custom-node"

# 修改镜像标签
IMAGE_TAG="v1.0.0"

# 修改仓库地址
DOCKER_REGISTRY="my-registry.com:5000"
```

### 修改 K8s 配置

编辑 `node-dev-pod.yaml`:
```yaml
# 修改资源限制
resources:
  limits:
    memory: "4Gi"
    cpu: "2000m"

# 添加环境变量
env:
- name: MY_CUSTOM_VAR
  value: "my-value"

# 修改存储
volumeMounts:
- name: my-storage
  mountPath: /data
```

## 📊 镜像信息

| 属性 | 值 |
|------|-----|
| **镜像名称** | `dev/node-claude` |
| **标签** | `latest` |
| **仓库地址** | `192.168.10.252:31832` |
| **完整地址** | `192.168.10.252:31832/dev/node-claude:latest` |
| **基础镜像** | `node:22-bullseye-slim` |
| **架构** | `linux/amd64` |
| **大小** | ~400MB |
| **用户** | `nodeuser` (UID: 1000) |
| **工作目录** | `/home/nodeuser/workspace` |

## 🛠️ 预装工具

| 工具 | 版本 | 安装位置 |
|------|------|---------|
| **Node.js** | 22.x LTS | `/usr/local/bin/node` |
| **npm** | Latest | `/usr/local/bin/npm` |
| **Claude Code** | Latest | `/usr/local/bin/claude-code` |
| **Happy CLI** | Latest | `/usr/local/bin/happy` |
| **im-platform-mcp** | Latest | Global npm package |
| **Git** | 2.x | `/usr/bin/git` |
| **curl** | Latest | `/usr/bin/curl` |
| **wget** | Latest | `/usr/bin/wget` |
| **vim** | Latest | `/usr/bin/vim` |
| **jq** | Latest | `/usr/bin/jq` |

## 🌍 环境变量

| 变量名 | 默认值 | 用途 |
|--------|--------|------|
| `ANTHROPIC_BASE_URL` | `https://api.moonshot.cn/anthropic` | Anthropic API 基础 URL |
| `ANTHROPIC_AUTH_TOKEN` | `sk-...` | Anthropic API 认证 token |
| `ANTHROPIC_MODEL` | `kimi-k2-turbo-preview` | 主模型名称 |
| `ANTHROPIC_SMALL_FAST_MODEL` | `kimi-k2-thinking` | 快速模型名称 |
| `HAPPY_SERVER_URL` | `https://happy.shadanai.com` | Happy 服务器 URL |
| `HAPPY_WEBAPP_URL` | `https://happy.shadanai.com` | Happy Web 应用 URL |
| `LANG` | `en_US.UTF-8` | 系统语言 |
| `TZ` | `Asia/Shanghai` | 时区 |

## 🔐 安全说明

### ⚠️ 重要提示

1. **默认 Token**: Dockerfile 中包含默认 token，**仅用于开发/测试**
2. **生产环境**: 必须使用 Kubernetes Secrets 管理敏感信息
3. **权限**: 容器内使用非 root 用户 (nodeuser) 运行
4. **网络**: 无默认暴露端口，减少攻击面

### ✅ 最佳实践

```bash
# 1. 创建 Secret 存储敏感信息
kubectl create secret generic anthropic-secret \
  --from-literal=token=your-real-token

# 2. 在 Pod 中引用 Secret
env:
- name: ANTHROPIC_AUTH_TOKEN
  valueFrom:
    secretKeyRef:
      name: anthropic-secret
      key: token

# 3. 定期轮换 token
kubectl delete secret anthropic-secret
kubectl create secret generic anthropic-secret \
  --from-literal=token=new-token

# 4. 使用 RBAC 限制访问
# 只允许特定 ServiceAccount 访问 Secret
```

## 📚 相关文档

- [NODE_IMAGE_README.md](./NODE_IMAGE_README.md) - 完整使用文档
- [IMAGE_COMPARISON.md](./IMAGE_COMPARISON.md) - 镜像对比
- [quick-start.sh](./quick-start.sh) - 快速开始指南
- [node-dev-pod.yaml](./node-dev-pod.yaml) - K8s 部署示例

## 🤝 与原有文件的关系

### 不影响原有功能

所有新文件都以 `node-` 或 `NODE_` 为前缀，与原有的 VNC Desktop 镜像完全独立：

| 原有文件 | 新文件 | 关系 |
|---------|--------|------|
| `Dockerfile` | `Dockerfile.node` | 独立 |
| `build-vnc-image.sh` | `build-node-image.sh` | 独立 |
| - | `test-node-image.sh` | 新增 |
| - | `node-dev-pod.yaml` | 新增 |

### 可以同时使用

```bash
# 构建 VNC Desktop 镜像
./build-vnc-image.sh

# 构建 Node 开发镜像
./build-node-image.sh

# 两个镜像可以在同一个 K8s 集群中并存使用
```

## ✨ 下一步

1. **首次使用**: 运行 `./quick-start.sh` 查看快速开始指南
2. **构建镜像**: 运行 `./build-node-image.sh`
3. **测试镜像**: 运行 `./test-node-image.sh`
4. **阅读文档**: 查看 `NODE_IMAGE_README.md` 了解详细用法
5. **部署测试**: 使用 `node-dev-pod.yaml` 部署到 K8s

## 💡 提示

- 所有脚本文件都已设置可执行权限
- 使用 `./quick-start.sh` 查看常用命令
- 使用 `./test-node-image.sh` 验证镜像是否正确构建
- 查看 `IMAGE_COMPARISON.md` 了解何时使用哪个镜像

## 📞 支持

如果遇到问题：

1. 运行 `./test-node-image.sh` 检查镜像状态
2. 查看 [NODE_IMAGE_README.md](./NODE_IMAGE_README.md) 的故障排查章节
3. 查看 [IMAGE_COMPARISON.md](./IMAGE_COMPARISON.md) 确认是否选择了正确的镜像

---

**创建日期**: 2025-01-17
**最后更新**: 2025-01-17
**版本**: 1.0.0
