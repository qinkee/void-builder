#!/bin/bash
# 快速网络连通性测试
# 在 K8s 主节点执行

echo "=== 测试 OnlyOffice → API Service 连通性 ==="
echo ""

# 方法 1: 从 OnlyOffice Pod 直接测试
echo "1. 从 OnlyOffice Pod 测试 API Service..."
ONLYOFFICE_POD=$(kubectl get pod -n vnc-system -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}')
echo "   OnlyOffice Pod: $ONLYOFFICE_POD"
echo ""

echo "   测试 DNS 解析:"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- nslookup vnc-manager-api-service.vnc-system.svc.cluster.local 2>&1 || echo "DNS 解析失败"
echo ""

echo "   测试 HTTP 连接 (短名称):"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- curl -I -m 5 http://vnc-manager-api-service:80/api/v1/health 2>&1 | head -5 || echo "连接失败"
echo ""

echo "   测试 HTTP 连接 (完整 DNS 名称):"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- curl -I -m 5 http://vnc-manager-api-service.vnc-system.svc.cluster.local:80/api/v1/health 2>&1 | head -5 || echo "连接失败"
echo ""

echo "   测试 office download 端点:"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- curl -I -m 5 http://vnc-manager-api-service.vnc-system.svc.cluster.local:80/api/v1/office/download?token=test 2>&1 | head -10 || echo "连接失败"
echo ""

# 方法 2: 检查 Service 端点
echo "2. 检查 API Service 端点..."
kubectl get endpoints vnc-manager-api-service -n vnc-system
echo ""

# 方法 3: 检查网络策略
echo "3. 检查是否有网络策略限制..."
kubectl get networkpolicies -n vnc-system
echo ""

echo "=== 测试完成 ==="
