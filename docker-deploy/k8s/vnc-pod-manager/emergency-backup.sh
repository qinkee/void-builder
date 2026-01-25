#!/bin/bash
# emergency-backup.sh - 紧急备份脚本

set -e

BACKUP_ROOT="/tmp/emergency-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_ROOT"

echo "🚨 开始紧急备份到: $BACKUP_ROOT"

# 1. 备份etcd (最关键)
echo "📦 备份etcd数据..."
kubectl get nodes -o jsonpath='{.items[?(@.metadata.labels.node-role\.kubernetes\.io/control-plane)].status.addresses[?(@.type=="InternalIP")].address}' | while read master_ip; do
    echo "从 $master_ip 备份etcd..."
    ssh root@$master_ip "
        ETCDCTL_API=3 etcdctl snapshot save /tmp/etcd-emergency-backup.db \
            --endpoints=https://127.0.0.1:2379 \
            --cacert=/etc/kubernetes/pki/etcd/ca.crt \
            --cert=/etc/kubernetes/pki/etcd/server.crt \
            --key=/etc/kubernetes/pki/etcd/server.key
    " && scp root@$master_ip:/tmp/etcd-emergency-backup.db "$BACKUP_ROOT/"
    break  # 只需要一个etcd备份
done

# 2. 备份关键配置
echo "⚙️ 备份Kubernetes配置..."
kubectl get all --all-namespaces -o yaml > "$BACKUP_ROOT/all-resources.yaml"
kubectl get pv,pvc,sc --all-namespaces -o yaml > "$BACKUP_ROOT/storage.yaml"
kubectl get configmap,secret --all-namespaces -o yaml > "$BACKUP_ROOT/configs.yaml"

# 3. 备份VNC系统配置
echo "🖥️ 备份VNC系统配置..."
kubectl get -n vnc-system deployment,service,ingress,configmap,secret -o yaml > "$BACKUP_ROOT/vnc-system.yaml"

# 4. 备份用户数据列表
echo "👥 备份用户数据索引..."
kubectl get pods -n vnc-pods -o yaml > "$BACKUP_ROOT/user-pods.yaml"
kubectl get pvc -n vnc-pods -o yaml > "$BACKUP_ROOT/user-storage.yaml"

# 5. 创建恢复脚本
cat > "$BACKUP_ROOT/restore.sh" << 'EOF'
#!/bin/bash
# 紧急恢复脚本

echo "🔄 开始紧急恢复..."

# 1. 恢复etcd (如果需要)
if [ -f "etcd-emergency-backup.db" ]; then
    echo "恢复etcd数据..."
    # 需要在master节点执行
    # ETCDCTL_API=3 etcdctl snapshot restore etcd-emergency-backup.db
fi

# 2. 恢复资源
echo "恢复Kubernetes资源..."
kubectl apply -f all-resources.yaml
kubectl apply -f storage.yaml
kubectl apply -f configs.yaml
kubectl apply -f vnc-system.yaml
kubectl apply -f user-pods.yaml
kubectl apply -f user-storage.yaml

echo "✅ 恢复完成，请检查服务状态"
EOF

chmod +x "$BACKUP_ROOT/restore.sh"

# 6. 压缩备份
echo "📦 压缩备份文件..."
tar -czf "$BACKUP_ROOT.tar.gz" -C "$(dirname $BACKUP_ROOT)" "$(basename $BACKUP_ROOT)"

echo "✅ 紧急备份完成!"
echo "📁 备份位置: $BACKUP_ROOT.tar.gz"
echo "📋 备份内容:"
echo "   - etcd数据库快照"
echo "   - 所有Kubernetes资源配置"
echo "   - VNC系统完整配置"
echo "   - 用户Pod和存储配置"
echo "   - 自动恢复脚本"

# 7. 上传到安全位置 (如果配置了)
if [ -n "$BACKUP_REMOTE_PATH" ]; then
    echo "📤 上传备份到远程位置..."
    scp "$BACKUP_ROOT.tar.gz" "$BACKUP_REMOTE_PATH/"
fi

echo "🔍 快速健康检查:"
kubectl get nodes
kubectl get pods -n vnc-system
kubectl get pv | head -5
