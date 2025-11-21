#!/bin/bash

# FileBrowser 快速测试脚本
# 用于验证 node-claude 镜像中的 FileBrowser 功能

set -e

COLOR_GREEN='\033[0;32m'
COLOR_YELLOW='\033[1;33m'
COLOR_RED='\033[0;31m'
COLOR_BLUE='\033[0;34m'
COLOR_RESET='\033[0m'

echo -e "${COLOR_BLUE}========================================${COLOR_RESET}"
echo -e "${COLOR_BLUE}  FileBrowser 功能测试${COLOR_RESET}"
echo -e "${COLOR_BLUE}========================================${COLOR_RESET}"
echo ""

# 检测运行环境
if command -v kubectl &> /dev/null; then
    ENV_TYPE="kubernetes"
    echo -e "${COLOR_GREEN}✓ 检测到 Kubernetes 环境${COLOR_RESET}"
elif command -v docker &> /dev/null; then
    ENV_TYPE="docker"
    echo -e "${COLOR_GREEN}✓ 检测到 Docker 环境${COLOR_RESET}"
else
    echo -e "${COLOR_RED}✗ 未检测到 Docker 或 Kubernetes 环境${COLOR_RESET}"
    exit 1
fi

echo ""

# Kubernetes 测试
if [ "$ENV_TYPE" = "kubernetes" ]; then
    echo -e "${COLOR_YELLOW}[1/4] 部署测试 Pod...${COLOR_RESET}"

    # 清理旧的资源
    kubectl delete pod node-dev-test --ignore-not-found=true
    kubectl delete service node-dev-test-svc --ignore-not-found=true

    # 创建测试 Pod
    cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: node-dev-test
  labels:
    app: node-dev-test
spec:
  containers:
  - name: node-dev
    image: 192.168.10.252:31832/dev/node-claude:latest
    imagePullPolicy: Always
    stdin: true
    tty: true
    ports:
    - containerPort: 8080
      name: filebrowser
    env:
    - name: FILEBROWSER_PORT
      value: "8080"
    - name: FILEBROWSER_USER
      value: "admin"
    - name: FILEBROWSER_PASSWORD
      value: "admin"
---
apiVersion: v1
kind: Service
metadata:
  name: node-dev-test-svc
spec:
  type: NodePort
  selector:
    app: node-dev-test
  ports:
  - port: 8080
    targetPort: 8080
    nodePort: 30888
    name: filebrowser
EOF

    echo -e "${COLOR_YELLOW}[2/4] 等待 Pod 就绪...${COLOR_RESET}"
    kubectl wait --for=condition=Ready pod/node-dev-test --timeout=120s

    echo -e "${COLOR_YELLOW}[3/4] 检查 FileBrowser 进程...${COLOR_RESET}"
    sleep 5

    if kubectl exec node-dev-test -- pgrep -x filebrowser > /dev/null; then
        echo -e "${COLOR_GREEN}✓ FileBrowser 进程正在运行${COLOR_RESET}"
    else
        echo -e "${COLOR_RED}✗ FileBrowser 进程未运行${COLOR_RESET}"
        echo "查看日志:"
        kubectl exec node-dev-test -- cat /tmp/filebrowser.log || true
        exit 1
    fi

    echo -e "${COLOR_YELLOW}[4/4] 测试 Web 访问...${COLOR_RESET}"

    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
    NODEPORT=30888

    echo ""
    echo -e "${COLOR_GREEN}========================================${COLOR_RESET}"
    echo -e "${COLOR_GREEN}  测试成功！${COLOR_RESET}"
    echo -e "${COLOR_GREEN}========================================${COLOR_RESET}"
    echo ""
    echo -e "访问信息:"
    echo -e "  ${COLOR_BLUE}URL:${COLOR_RESET} http://${NODE_IP}:${NODEPORT}"
    echo -e "  ${COLOR_BLUE}用户名:${COLOR_RESET} admin"
    echo -e "  ${COLOR_BLUE}密码:${COLOR_RESET} admin"
    echo ""
    echo -e "或通过 port-forward 访问:"
    echo -e "  ${COLOR_YELLOW}kubectl port-forward pod/node-dev-test 8080:8080${COLOR_RESET}"
    echo -e "  然后访问: ${COLOR_BLUE}http://localhost:8080${COLOR_RESET}"
    echo ""
    echo -e "查看日志:"
    echo -e "  ${COLOR_YELLOW}kubectl exec node-dev-test -- tail -f /tmp/filebrowser.log${COLOR_RESET}"
    echo ""
    echo -e "清理资源:"
    echo -e "  ${COLOR_YELLOW}kubectl delete pod node-dev-test${COLOR_RESET}"
    echo -e "  ${COLOR_YELLOW}kubectl delete service node-dev-test-svc${COLOR_RESET}"
    echo ""

# Docker 测试
elif [ "$ENV_TYPE" = "docker" ]; then
    echo -e "${COLOR_YELLOW}[1/4] 启动测试容器...${COLOR_RESET}"

    # 清理旧容器
    docker rm -f node-dev-test 2>/dev/null || true

    # 启动容器
    CONTAINER_ID=$(docker run -d \
        --name node-dev-test \
        -p 8080:8080 \
        -e FILEBROWSER_PORT=8080 \
        -e FILEBROWSER_USER=admin \
        -e FILEBROWSER_PASSWORD=admin \
        192.168.10.252:31832/dev/node-claude:latest)

    echo -e "${COLOR_GREEN}✓ 容器已启动: ${CONTAINER_ID:0:12}${COLOR_RESET}"

    echo -e "${COLOR_YELLOW}[2/4] 等待容器就绪...${COLOR_RESET}"
    sleep 5

    echo -e "${COLOR_YELLOW}[3/4] 检查 FileBrowser 进程...${COLOR_RESET}"

    if docker exec node-dev-test pgrep -x filebrowser > /dev/null; then
        echo -e "${COLOR_GREEN}✓ FileBrowser 进程正在运行${COLOR_RESET}"
    else
        echo -e "${COLOR_RED}✗ FileBrowser 进程未运行${COLOR_RESET}"
        echo "查看日志:"
        docker exec node-dev-test cat /tmp/filebrowser.log || true
        exit 1
    fi

    echo -e "${COLOR_YELLOW}[4/4] 测试 HTTP 连接...${COLOR_RESET}"

    # 等待服务启动
    for i in {1..10}; do
        if curl -s http://localhost:8080 > /dev/null; then
            echo -e "${COLOR_GREEN}✓ HTTP 服务响应正常${COLOR_RESET}"
            break
        fi
        if [ $i -eq 10 ]; then
            echo -e "${COLOR_RED}✗ HTTP 服务无响应${COLOR_RESET}"
            exit 1
        fi
        sleep 1
    done

    echo ""
    echo -e "${COLOR_GREEN}========================================${COLOR_RESET}"
    echo -e "${COLOR_GREEN}  测试成功！${COLOR_RESET}"
    echo -e "${COLOR_GREEN}========================================${COLOR_RESET}"
    echo ""
    echo -e "访问信息:"
    echo -e "  ${COLOR_BLUE}URL:${COLOR_RESET} http://localhost:8080"
    echo -e "  ${COLOR_BLUE}用户名:${COLOR_RESET} admin"
    echo -e "  ${COLOR_BLUE}密码:${COLOR_RESET} admin"
    echo ""
    echo -e "进入容器:"
    echo -e "  ${COLOR_YELLOW}docker exec -it node-dev-test bash${COLOR_RESET}"
    echo ""
    echo -e "查看日志:"
    echo -e "  ${COLOR_YELLOW}docker exec node-dev-test tail -f /tmp/filebrowser.log${COLOR_RESET}"
    echo ""
    echo -e "停止容器:"
    echo -e "  ${COLOR_YELLOW}docker stop node-dev-test${COLOR_RESET}"
    echo ""
    echo -e "删除容器:"
    echo -e "  ${COLOR_YELLOW}docker rm node-dev-test${COLOR_RESET}"
    echo ""
fi

# API 测试示例
echo -e "${COLOR_BLUE}========================================${COLOR_RESET}"
echo -e "${COLOR_BLUE}  API 测试示例${COLOR_RESET}"
echo -e "${COLOR_BLUE}========================================${COLOR_RESET}"
echo ""
echo "测试登录 API:"
if [ "$ENV_TYPE" = "docker" ]; then
    API_URL="http://localhost:8080"
else
    API_URL="http://${NODE_IP}:${NODEPORT}"
fi

echo -e "${COLOR_YELLOW}curl -X POST ${API_URL}/api/login \\${COLOR_RESET}"
echo -e "${COLOR_YELLOW}  -H \"Content-Type: application/json\" \\${COLOR_RESET}"
echo -e "${COLOR_YELLOW}  -d '{\"username\":\"admin\",\"password\":\"admin\"}'${COLOR_RESET}"
echo ""

echo "获取到 token 后，可以使用以下命令操作文件:"
echo -e "${COLOR_YELLOW}TOKEN=\$(curl -s -X POST ${API_URL}/api/login -H \"Content-Type: application/json\" -d '{\"username\":\"admin\",\"password\":\"admin\"}' | jq -r '.token')${COLOR_RESET}"
echo -e "${COLOR_YELLOW}curl -H \"X-Auth: \$TOKEN\" ${API_URL}/api/resources/${COLOR_RESET}"
echo ""
