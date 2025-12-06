#!/bin/bash
# 更新 CoreDNS 配置以支持 OnlyOffice 内部访问

echo "=== 更新 CoreDNS 配置 ==="
echo "此脚本需要在 K8s 主节点上以 root 权限执行"
echo ""

# 应用新的 CoreDNS 配置
echo "1. 应用新的 CoreDNS 配置..."
kubectl apply -f /path/to/coredns-configmap-updated.yaml

# 重启 CoreDNS Pod 使配置生效
echo "2. 重启 CoreDNS Pod..."
kubectl rollout restart deployment coredns -n kube-system

# 等待 CoreDNS 就绪
echo "3. 等待 CoreDNS 就绪..."
kubectl rollout status deployment coredns -n kube-system --timeout=60s

# 测试 DNS 解析
echo "4. 测试 DNS 解析..."
echo "   从 OnlyOffice Pod 测试:"
kubectl exec -n vnc-system -it $(kubectl get pod -n vnc-system -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}') -- nslookup api.vnc.service.thinkgs.cn

echo ""
echo "✅ CoreDNS 配置已更新"
echo ""
echo "现在 api.vnc.service.thinkgs.cn 在集群内部将解析到 Ingress Controller (10.233.105.35)"
