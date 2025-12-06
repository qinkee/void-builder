#!/bin/bash
# OnlyOffice 本地测试脚本 - 使用 kubectl port-forward

set -e

echo "=== OnlyOffice 本地测试配置 ==="
echo ""
echo "此脚本会："
echo "1. 转发 OnlyOffice 服务到本地端口 9980"
echo "2. 临时修改配置使用 localhost"
echo "3. 重启 API 服务"
echo ""
echo "注意：此方案仅用于测试，生产环境请配置防火墙或 Ingress"
echo ""
read -p "按 Enter 继续..."

# 设置 kubeconfig
export KUBECONFIG=~/.kube/config-k8s-remote

echo ""
echo "步骤 1: 检查 OnlyOffice 服务状态..."
kubectl get svc -n vnc-system onlyoffice || { echo "错误：OnlyOffice 服务不存在"; exit 1; }

echo ""
echo "步骤 2: 更新 ConfigMap 使用 localhost..."
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://localhost:9980",
    "API_BASE_URL": "http://localhost:8000"
  }
}'

echo ""
echo "步骤 3: 重启 API 服务..."
kubectl rollout restart deployment vnc-manager-api -n vnc-system
kubectl rollout status deployment vnc-manager-api -n vnc-system --timeout=120s

echo ""
echo "步骤 4: 启动端口转发..."
echo ""
echo "✅ 配置完成！现在运行以下命令启动端口转发："
echo ""
echo "   kubectl port-forward -n vnc-system svc/onlyoffice 9980:9980"
echo ""
echo "然后在另一个终端启动 happy 应用测试 Office 文件预览。"
echo ""
echo "测试完成后，恢复生产配置："
echo ""
echo "   kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{"
echo '     "data": {'
echo '       "ONLYOFFICE_PUBLIC_URL": "http://vnc.service.thinkgs.cn:30980",'
echo '       "API_BASE_URL": "http://vnc-manager-api-service.vnc-system.svc.cluster.local:8000"'
echo "     }"
echo "   }'"
echo "   kubectl rollout restart deployment vnc-manager-api -n vnc-system"
echo ""
