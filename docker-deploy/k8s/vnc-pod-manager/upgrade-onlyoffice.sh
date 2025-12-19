#!/bin/bash
set -e

# OnlyOffice 升级脚本：9.1.0 -> 9.2.1
# 包含完整的回退方案

KUBECONFIG=/Users/david/.kube/config-k8s-remote
NAMESPACE="vnc-system"
DEPLOYMENT="onlyoffice"
BACKUP_DIR="./backups/onlyoffice-$(date +%Y%m%d-%H%M%S)"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}OnlyOffice 升级脚本: 9.1.0 -> 9.2.1${NC}"
echo -e "${GREEN}======================================${NC}"

# 1. 创建备份目录
echo -e "\n${YELLOW}[1/6] 创建备份目录...${NC}"
mkdir -p "$BACKUP_DIR"

# 2. 备份当前部署配置
echo -e "${YELLOW}[2/6] 备份当前部署配置...${NC}"
KUBECONFIG=$KUBECONFIG kubectl get deployment $DEPLOYMENT -n $NAMESPACE -o yaml > "$BACKUP_DIR/deployment-backup.yaml"
KUBECONFIG=$KUBECONFIG kubectl get configmap onlyoffice-config -n $NAMESPACE -o yaml > "$BACKUP_DIR/configmap-backup.yaml"
KUBECONFIG=$KUBECONFIG kubectl get secret onlyoffice-secret -n $NAMESPACE -o yaml > "$BACKUP_DIR/secret-backup.yaml"

# 保存当前镜像信息
CURRENT_IMAGE=$(KUBECONFIG=$KUBECONFIG kubectl get deployment $DEPLOYMENT -n $NAMESPACE -o jsonpath='{.spec.template.spec.containers[0].image}')
echo "$CURRENT_IMAGE" > "$BACKUP_DIR/current-image.txt"
echo -e "${GREEN}✓ 当前镜像: $CURRENT_IMAGE${NC}"
echo -e "${GREEN}✓ 备份已保存到: $BACKUP_DIR${NC}"

# 3. 记录当前 Pod 状态
echo -e "\n${YELLOW}[3/6] 记录当前 Pod 状态...${NC}"
KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o wide > "$BACKUP_DIR/pods-before.txt"

# 4. 执行升级
echo -e "\n${YELLOW}[4/6] 开始升级到 9.2.1...${NC}"
echo -e "${YELLOW}使用镜像: onlyoffice/documentserver:9.2.1${NC}"

# 更新镜像
KUBECONFIG=$KUBECONFIG kubectl set image deployment/$DEPLOYMENT \
    onlyoffice=onlyoffice/documentserver:9.2.1 \
    -n $NAMESPACE

# 5. 等待 Rollout 完成
echo -e "\n${YELLOW}[5/6] 等待部署完成...${NC}"
if KUBECONFIG=$KUBECONFIG kubectl rollout status deployment/$DEPLOYMENT -n $NAMESPACE --timeout=10m; then
    echo -e "${GREEN}✓ 部署成功完成！${NC}"
else
    echo -e "${RED}✗ 部署失败！${NC}"
    echo -e "${YELLOW}建议执行回退脚本: ./rollback-onlyoffice.sh $BACKUP_DIR${NC}"
    exit 1
fi

# 6. 验证服务状态
echo -e "\n${YELLOW}[6/6] 验证服务状态...${NC}"
sleep 10

# 检查 Pod 状态
KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o wide

# 检查健康检查
POD_NAME=$(KUBECONFIG=$KUBECONFIG kubectl get pods -n $NAMESPACE -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}')
if [ ! -z "$POD_NAME" ]; then
    echo -e "\n${YELLOW}检查 healthcheck 端点...${NC}"
    if KUBECONFIG=$KUBECONFIG kubectl exec -n $NAMESPACE $POD_NAME -- curl -f http://localhost/healthcheck &>/dev/null; then
        echo -e "${GREEN}✓ 健康检查通过！${NC}"
    else
        echo -e "${RED}✗ 健康检查失败！${NC}"
        echo -e "${YELLOW}建议执行回退脚本: ./rollback-onlyoffice.sh $BACKUP_DIR${NC}"
    fi

    # 获取新版本信息
    echo -e "\n${YELLOW}获取版本信息...${NC}"
    NEW_IMAGE=$(KUBECONFIG=$KUBECONFIG kubectl get deployment $DEPLOYMENT -n $NAMESPACE -o jsonpath='{.spec.template.spec.containers[0].image}')
    echo -e "${GREEN}✓ 新镜像: $NEW_IMAGE${NC}"
fi

echo -e "\n${GREEN}======================================${NC}"
echo -e "${GREEN}升级完成！${NC}"
echo -e "${GREEN}======================================${NC}"
echo -e "${YELLOW}备份位置: $BACKUP_DIR${NC}"
echo -e "${YELLOW}如需回退，执行: ./rollback-onlyoffice.sh $BACKUP_DIR${NC}"
echo -e "\n${YELLOW}建议测试以下功能:${NC}"
echo "1. 访问 OnlyOffice 编辑器界面"
echo "2. 打开测试文档 (docx, xlsx, pptx)"
echo "3. 编辑并保存文档"
echo "4. 检查协作功能"
