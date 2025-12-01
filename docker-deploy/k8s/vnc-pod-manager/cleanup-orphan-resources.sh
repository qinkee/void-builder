#!/bin/bash
# VNC Pod Manager - 孤儿资源清理脚本
# 用途: 清理没有对应Pod的Service和处于异常状态的Pod

set -e

export KUBECONFIG=~/.kube/config-k8s-remote

echo "=========================================="
echo "VNC Pod Manager - 孤儿资源清理"
echo "开始时间: $(date)"
echo "=========================================="

echo ""
echo "=== 1. 检查并清理孤儿Service ==="
orphan_count=0

# 获取所有vnc-service
kubectl get svc -n vnc-pods -o json 2>/dev/null | \
  jq -r '.items[].metadata.name' | \
  grep '^vnc-service-' | \
  while read svc; do
    user_id=$(echo "$svc" | sed 's/vnc-service-//')

    # 检查对应的pod是否存在
    if ! kubectl get pod -n vnc-pods "vnc-$user_id" &>/dev/null; then
        echo "发现孤儿service: $svc (对应Pod vnc-$user_id 不存在)"
        kubectl delete svc -n vnc-pods "$svc"
        ((orphan_count++))
    fi
done

echo "清理了 $orphan_count 个孤儿Service"

echo ""
echo "=== 2. 清理Terminating状态的Pods ==="
terminating_pods=$(kubectl get pods -n vnc-pods --field-selector=status.phase=Terminating -o name 2>/dev/null | wc -l)
if [ "$terminating_pods" -gt 0 ]; then
    echo "发现 $terminating_pods 个Terminating状态的Pod，强制删除..."
    kubectl delete pods -n vnc-pods --field-selector=status.phase=Terminating --force --grace-period=0 2>/dev/null || true
else
    echo "没有Terminating状态的Pod"
fi

echo ""
echo "=== 3. 清理Failed状态的Pods (vnc-system) ==="
failed_pods=$(kubectl get pods -n vnc-system --field-selector=status.phase=Failed -o name 2>/dev/null | wc -l)
if [ "$failed_pods" -gt 0 ]; then
    echo "发现 $failed_pods 个Failed状态的Pod，强制删除..."
    kubectl delete pods -n vnc-system --field-selector=status.phase=Failed --force --grace-period=0 2>/dev/null || true
else
    echo "没有Failed状态的Pod"
fi

echo ""
echo "=== 4. 清理Evicted状态的Pods ==="
evicted_vnc_pods=$(kubectl get pods -n vnc-pods -o json 2>/dev/null | jq -r '.items[] | select(.status.reason=="Evicted") | .metadata.name' | wc -l)
evicted_system_pods=$(kubectl get pods -n vnc-system -o json 2>/dev/null | jq -r '.items[] | select(.status.reason=="Evicted") | .metadata.name' | wc -l)

if [ "$evicted_vnc_pods" -gt 0 ]; then
    echo "发现 $evicted_vnc_pods 个Evicted状态的Pod (vnc-pods)，删除..."
    kubectl get pods -n vnc-pods -o json | \
      jq -r '.items[] | select(.status.reason=="Evicted") | .metadata.name' | \
      xargs -r kubectl delete pod -n vnc-pods --force --grace-period=0
fi

if [ "$evicted_system_pods" -gt 0 ]; then
    echo "发现 $evicted_system_pods 个Evicted状态的Pod (vnc-system)，删除..."
    kubectl get pods -n vnc-system -o json | \
      jq -r '.items[] | select(.status.reason=="Evicted") | .metadata.name' | \
      xargs -r kubectl delete pod -n vnc-system --force --grace-period=0
fi

if [ "$evicted_vnc_pods" -eq 0 ] && [ "$evicted_system_pods" -eq 0 ]; then
    echo "没有Evicted状态的Pod"
fi

echo ""
echo "=== 5. 清理孤儿PVC (可选，默认不执行) ==="
echo "如需清理孤儿PVC，请手动执行以下命令:"
echo "kubectl get pvc -n vnc-pods -o json | jq -r '.items[] | select(.status.phase==\"Bound\" and (.spec.volumeName | test(\"^pvc-\"))) | .metadata.name'"

echo ""
echo "=== 清理总结 ==="
echo "当前资源状态:"
echo ""
echo "vnc-pods namespace:"
kubectl get pods,svc -n vnc-pods
echo ""
echo "vnc-system namespace:"
kubectl get pods -n vnc-system | grep -E "NAME|vnc-manager-api|redis"

echo ""
echo "=========================================="
echo "清理完成时间: $(date)"
echo "=========================================="
