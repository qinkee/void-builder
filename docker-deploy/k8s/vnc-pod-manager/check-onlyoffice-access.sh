#!/bin/bash
# OnlyOffice 访问配置脚本

echo "=== OnlyOffice 网络配置检查 ==="

# 检查 NodePort 服务
echo "1. 检查 NodePort 服务状态..."
kubectl get svc -n vnc-system onlyoffice-nodeport

# 检查 Pod 状态
echo -e "\n2. 检查 OnlyOffice Pod 状态..."
kubectl get pods -n vnc-system -l app=onlyoffice

# 测试内部访问
echo -e "\n3. 测试集群内部访问..."
kubectl run test-curl --image=curlimages/curl --rm -i --restart=Never -n vnc-system -- \
  curl -I http://onlyoffice.vnc-system.svc.cluster.local:9980/healthcheck

# 提供解决方案
echo -e "\n=== 解决方案 ==="
echo "方案 1: 开放防火墙端口 30980"
echo "  - 在云服务器安全组中添加 TCP 30980 入站规则"
echo ""
echo "方案 2: 部署 Ingress（如果有 Ingress Controller）"
echo "  kubectl apply -f k8s/onlyoffice-ingress.yaml"
echo "  然后修改 ConfigMap 中的 ONLYOFFICE_PUBLIC_URL"
echo ""
echo "方案 3: 使用 kubectl port-forward 测试（仅开发）"
echo "  kubectl port-forward -n vnc-system svc/onlyoffice 9980:9980"
echo "  然后在 ConfigMap 中设置 ONLYOFFICE_PUBLIC_URL=http://localhost:9980"
