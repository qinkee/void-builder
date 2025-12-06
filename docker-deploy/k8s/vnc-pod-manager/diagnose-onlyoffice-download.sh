#!/bin/bash
# OnlyOffice 故障诊断脚本
# 在 K8s 主节点上执行

echo "=== OnlyOffice 下载失败诊断 ==="
echo ""

# 1. 获取 OnlyOffice Pod 名称
ONLYOFFICE_POD=$(kubectl get pods -n vnc-system -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}')
echo "1. OnlyOffice Pod: $ONLYOFFICE_POD"
echo ""

# 2. 查看 OnlyOffice 最近的日志
echo "2. OnlyOffice Server 最近的日志（错误和下载相关）:"
kubectl logs -n vnc-system $ONLYOFFICE_POD --tail=100 | grep -i -E "(error|fail|download|http|warn)" | tail -20
echo ""

# 3. 测试从 OnlyOffice Pod 访问 API Service
echo "3. 从 OnlyOffice Pod 内部测试 API Service 连通性:"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- curl -s -I http://vnc-manager-api-service.vnc-system.svc.cluster.local/api/v1/health 2>&1 | head -10
echo ""

# 4. 测试 DNS 解析
echo "4. 从 OnlyOffice Pod 测试 DNS 解析:"
kubectl exec -n vnc-system $ONLYOFFICE_POD -- nslookup vnc-manager-api-service.vnc-system.svc.cluster.local 2>&1
echo ""

# 5. 查看 API Pod 日志（office 相关）
echo "5. API Server 最近的日志（OnlyOffice 相关）:"
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=100 | grep -i -E "(office|download|token)" | tail -20
echo ""

# 6. 获取 Service 详情
echo "6. vnc-manager-api-service 详情:"
kubectl get svc vnc-manager-api-service -n vnc-system -o wide
echo ""

# 7. 获取 API Pod 详情
echo "7. API Pods 状态:"
kubectl get pods -n vnc-system -l app=vnc-manager-api
echo ""

# 8. 测试 OnlyOffice NodePort
echo "8. 测试 OnlyOffice NodePort 访问:"
curl -s -I http://192.168.10.181:30980/ | head -5
echo ""

echo "=== 诊断完成 ==="
echo ""
echo "如果看到错误，请提供上述输出结果"
