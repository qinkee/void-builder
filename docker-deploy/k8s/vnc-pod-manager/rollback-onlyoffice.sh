#!/bin/bash
set -e

# OnlyOffice 回退脚本

KUBECONFIG=/Users/david/.kube/config-k8s-remote
NAMESPACE="vnc-system"
DEPLOYMENT="onlyoffice"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

if [ -z "$1" ]; then
    echo -e "${RED}错误: 请提供备份目录路径${NC}"
    echo "用法: $0 <backup-directory>"
    echo ""
    echo "可用的备份:"
    ls -lth ./backups/ 2>/dev/null | head -10
    exit 1
fi

BACKUP_DIR="$1"

if [ ! -d "$BACKUP_DIR" ]; then
    echo -e "${RED}错误: 备份目录不存在: $BACKUP_DIR${NC}"
    exit 1
fi

echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}OnlyOffice 回退脚本${NC}"
echo -e "${GREEN}======================================${NC}"

# 读取原始镜像
if [ -f "$BACKUP_DIR/current-image.txt" ]; then
    ORIGINAL_IMAGE=$(cat "$BACKUP_DIR/current-image.txt")
    echo -e "${YELLOW}原始镜像: $ORIGINAL_IMAGE${NC}"
else
    echo -e "${RED}错误: 找不到原始镜像信息${NC}"
    exit 1
fi

# 确认回退
echo -e "\n${YELLOW}当前镜像:${NC}"
KUBECONFIG=$KUBECONFIG kubectl get deployment $DEPLOYMENT -n $NAMESPACE -o jsonpath='{.spec.template.spec.containers[0].image}'
echo ""

# 确认回退
if [ "$2" != "--yes" ] && [ "$2" != "-y" ]; then
    echo -e "\n${RED}确认要回退到: $ORIGINAL_IMAGE ?${NC}"
    echo -e "${YELLOW}按 Enter 继续，Ctrl+C 取消...${NC}"
    read
else
    echo -e "\n${YELLOW}自动确认模式，开始回退...${NC}"
fi

# 1. 记录当前失败状态
echo -e "\n${YELLOW}[1/4] 记录当前状态...${NC}"
KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o wide > "$BACKUP_DIR/pods-failed.txt"
KUBECONFIG=$KUBECONFIG kubectl describe deployment $DEPLOYMENT -n $NAMESPACE > "$BACKUP_DIR/deployment-failed.txt"

# 2. 执行回退
echo -e "\n${YELLOW}[2/4] 执行回退...${NC}"
if [ -f "$BACKUP_DIR/deployment-backup.yaml" ]; then
    # 使用备份的完整配置回退
    KUBECONFIG=$KUBECONFIG kubectl apply -f "$BACKUP_DIR/deployment-backup.yaml"
else
    # 仅回退镜像
    KUBECONFIG=$KUBECONFIG kubectl set image deployment/$DEPLOYMENT \
        onlyoffice=$ORIGINAL_IMAGE \
        -n $NAMESPACE
fi

# 3. 等待回退完成
echo -e "\n${YELLOW}[3/4] 等待回退完成...${NC}"
if KUBECONFIG=$KUBECONFIG kubectl rollout status deployment/$DEPLOYMENT -n $NAMESPACE --timeout=10m; then
    echo -e "${GREEN}✓ 回退成功完成！${NC}"
else
    echo -e "${RED}✗ 回退失败！请手动检查集群状态${NC}"
    exit 1
fi

# 4. 验证回退后状态
echo -e "\n${YELLOW}[4/4] 验证回退后状态...${NC}"
sleep 10

KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o wide

# 检查健康检查
POD_NAME=$(KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}')
if [ ! -z "$POD_NAME" ]; then
    echo -e "\n${YELLOW}检查 healthcheck 端点...${NC}"
    if KUBECONFIG=$KUBECONFIG kubectl exec -n $NAMESPACE $POD_NAME -- curl -f http://localhost/healthcheck &>/dev/null; then
        echo -e "${GREEN}✓ 健康检查通过！${NC}"
    else
        echo -e "${RED}✗ 健康检查失败！请手动检查${NC}"
    fi
fi

echo -e "\n${GREEN}======================================${NC}"
echo -e "${GREEN}回退完成！${NC}"
echo -e "${GREEN}======================================${NC}"
echo -e "${YELLOW}当前镜像:${NC}"
KUBECONFIG=$KUBECONFIG kubectl get deployment $DEPLOYMENT -n $NAMESPACE -o jsonpath='{.spec.template.spec.containers[0].image}'
echo ""
