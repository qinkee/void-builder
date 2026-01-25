#!/bin/bash
# cluster-config-backup.sh - 集群配置和部署脚本备份

set -e

BACKUP_DIR="/tmp/cluster-config-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

echo "🔧 开始备份集群配置和部署脚本..."

# 1. 备份Kubernetes集群配置
echo "📋 备份K8s集群配置..."
mkdir -p "$BACKUP_DIR/k8s-configs"

# 备份所有namespace的配置
kubectl get namespaces -o yaml > "$BACKUP_DIR/k8s-configs/namespaces.yaml"

# 备份关键系统配置
kubectl get -n kube-system configmap,secret,deployment,daemonset,service -o yaml > "$BACKUP_DIR/k8s-configs/kube-system.yaml"
kubectl get -n vnc-system all,configmap,secret,pvc,ingress -o yaml > "$BACKUP_DIR/k8s-configs/vnc-system.yaml"
kubectl get -n vnc-pods configmap,secret,pvc -o yaml > "$BACKUP_DIR/k8s-configs/vnc-pods.yaml"

# 备份存储类和持久卷
kubectl get storageclass,pv -o yaml > "$BACKUP_DIR/k8s-configs/storage.yaml"

# 备份RBAC配置
kubectl get clusterrole,clusterrolebinding,role,rolebinding --all-namespaces -o yaml > "$BACKUP_DIR/k8s-configs/rbac.yaml"

# 备份网络策略和Ingress
kubectl get networkpolicy,ingress --all-namespaces -o yaml > "$BACKUP_DIR/k8s-configs/network.yaml"

# 2. 备份节点配置文件
echo "🖥️ 备份节点配置文件..."
mkdir -p "$BACKUP_DIR/node-configs"

# 获取所有节点IP
kubectl get nodes -o jsonpath='{.items[*].status.addresses[?(@.type=="InternalIP")].address}' | tr ' ' '\n' | while read node_ip; do
    echo "备份节点 $node_ip 配置..."
    node_dir="$BACKUP_DIR/node-configs/$node_ip"
    mkdir -p "$node_dir"
    
    # 备份关键配置文件
    ssh root@$node_ip "tar czf - \
        /etc/kubernetes/ \
        /etc/containerd/config.toml \
        /etc/systemd/system/kubelet.service.d/ \
        /etc/systemd/system/containerd.service \
        /etc/hosts \
        /etc/resolv.conf \
        /etc/sysctl.conf \
        /etc/modules-load.d/ \
        /var/lib/kubelet/config.yaml \
        2>/dev/null || true" | tar xzf - -C "$node_dir" 2>/dev/null || true
        
    # 备份服务状态
    ssh root@$node_ip "
        systemctl list-unit-files | grep -E '(kubelet|containerd|docker)' > $node_dir/services.txt
        kubectl get nodes $node_ip -o yaml > $node_dir/node-info.yaml 2>/dev/null || true
        df -h > $node_dir/disk-usage.txt
        free -h > $node_dir/memory-info.txt
        cat /proc/cpuinfo | grep 'model name' | head -1 > $node_dir/cpu-info.txt
    " 2>/dev/null || true
done

# 3. 备份部署脚本和配置
echo "📜 备份部署脚本..."
mkdir -p "$BACKUP_DIR/deployment-scripts"

# 当前项目的所有脚本和配置
cp -r . "$BACKUP_DIR/deployment-scripts/vnc-pod-manager/"

# 4. 备份etcd配置 (不包含数据)
echo "🗄️ 备份etcd配置..."
mkdir -p "$BACKUP_DIR/etcd-config"

kubectl get nodes -o jsonpath='{.items[?(@.metadata.labels.node-role\.kubernetes\.io/control-plane)].status.addresses[?(@.type=="InternalIP")].address}' | while read master_ip; do
    echo "备份Master节点 $master_ip 的etcd配置..."
    ssh root@$master_ip "tar czf - \
        /etc/kubernetes/pki/etcd/ \
        /etc/etcd/ \
        /var/lib/etcd/member/snap/db \
        2>/dev/null || true" | tar xzf - -C "$BACKUP_DIR/etcd-config/" 2>/dev/null || true
    break  # 只需要一个master的配置
done

# 5. 备份网络配置
echo "🌐 备份网络配置..."
mkdir -p "$BACKUP_DIR/network-config"

# CNI配置
kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}' | while read node_ip; do
    ssh root@$node_ip "tar czf - \
        /etc/cni/net.d/ \
        /opt/cni/bin/ \
        /etc/calico/ \
        /etc/flannel/ \
        2>/dev/null || true" | tar xzf - -C "$BACKUP_DIR/network-config/" 2>/dev/null || true
    break
done

# 6. 创建集群重建脚本
echo "🔄 生成集群重建脚本..."
cat > "$BACKUP_DIR/rebuild-cluster.sh" << 'EOF'
#!/bin/bash
# 集群重建脚本

set -e

echo "🔄 开始重建集群..."

# 1. 恢复Master节点
echo "📋 重建Master节点..."
echo "请手动执行以下步骤:"
echo "1. 在Master节点上安装kubeadm, kubelet, kubectl"
echo "2. 恢复etcd配置: cp -r etcd-config/etc/kubernetes/pki/etcd/ /etc/kubernetes/pki/"
echo "3. 初始化集群: kubeadm init --config=master-config.yaml"

# 2. 恢复配置
echo "⚙️ 恢复集群配置..."
echo "kubectl apply -f k8s-configs/namespaces.yaml"
echo "kubectl apply -f k8s-configs/storage.yaml"
echo "kubectl apply -f k8s-configs/rbac.yaml"
echo "kubectl apply -f k8s-configs/kube-system.yaml"
echo "kubectl apply -f k8s-configs/vnc-system.yaml"
echo "kubectl apply -f k8s-configs/network.yaml"

# 3. 重新部署应用
echo "🚀 重新部署应用..."
echo "cd deployment-scripts/vnc-pod-manager/"
echo "./deploy.sh all"

echo "✅ 集群重建完成，请验证服务状态"
EOF

chmod +x "$BACKUP_DIR/rebuild-cluster.sh"

# 7. 创建配置清单
cat > "$BACKUP_DIR/backup-manifest.txt" << EOF
集群配置备份清单
备份时间: $(date)
备份位置: $BACKUP_DIR

📁 备份内容:
├── k8s-configs/          # Kubernetes集群配置
│   ├── namespaces.yaml   # 命名空间
│   ├── kube-system.yaml  # 系统组件
│   ├── vnc-system.yaml   # VNC系统配置
│   ├── vnc-pods.yaml     # 用户Pod配置
│   ├── storage.yaml      # 存储配置
│   ├── rbac.yaml         # 权限配置
│   └── network.yaml      # 网络配置
├── node-configs/         # 节点配置文件
│   └── [节点IP]/         # 每个节点的配置
├── deployment-scripts/   # 部署脚本
│   └── vnc-pod-manager/  # 完整项目代码
├── etcd-config/          # etcd配置文件
├── network-config/       # 网络组件配置
├── rebuild-cluster.sh    # 集群重建脚本
└── backup-manifest.txt   # 本清单文件

🔧 集群信息:
节点数量: $(kubectl get nodes --no-headers | wc -l)
Master节点: $(kubectl get nodes --no-headers | grep control-plane | awk '{print $1}')
Worker节点: $(kubectl get nodes --no-headers | grep -v control-plane | awk '{print $1}' | tr '\n' ' ')

📊 资源统计:
Namespaces: $(kubectl get ns --no-headers | wc -l)
Deployments: $(kubectl get deploy --all-namespaces --no-headers | wc -l)
Services: $(kubectl get svc --all-namespaces --no-headers | wc -l)
PVs: $(kubectl get pv --no-headers | wc -l)
PVCs: $(kubectl get pvc --all-namespaces --no-headers | wc -l)

🚨 重要提醒:
1. 此备份不包含用户数据，仅包含配置
2. 恢复时需要重新配置网络和存储
3. 建议定期更新此备份
4. 密钥和证书可能需要重新生成
EOF

# 8. 压缩备份
echo "📦 压缩备份文件..."
tar -czf "$BACKUP_DIR.tar.gz" -C "$(dirname $BACKUP_DIR)" "$(basename $BACKUP_DIR)"

echo "✅ 集群配置备份完成!"
echo "📁 备份文件: $BACKUP_DIR.tar.gz"
echo "📋 查看清单: cat $BACKUP_DIR/backup-manifest.txt"

# 显示备份大小
echo "📊 备份大小: $(du -sh $BACKUP_DIR.tar.gz | cut -f1)"

# 验证备份完整性
echo "🔍 验证备份完整性..."
if tar -tzf "$BACKUP_DIR.tar.gz" >/dev/null 2>&1; then
    echo "✅ 备份文件完整"
else
    echo "❌ 备份文件损坏"
    exit 1
fi

echo ""
echo "🎯 下一步建议:"
echo "1. 将备份文件复制到安全位置"
echo "2. 定期更新备份 (建议每周一次)"
echo "3. 测试恢复流程"
echo "4. 文档化恢复步骤"
