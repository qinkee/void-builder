# VNC Pod Manager 容灾恢复方案

## 🚨 当前风险评估

### 高风险点
- **Master节点故障**: 整个集群不可用
- **NFS服务器故障**: 所有用户数据丢失
- **网络分区**: 节点间通信中断
- **存储满载**: 磁盘空间耗尽

## 🛡️ 容灾策略

### 1. 立即实施 (紧急)

#### A. 数据备份脚本
```bash
#!/bin/bash
# backup-critical-data.sh

BACKUP_DIR="/backup/$(date +%Y%m%d_%H%M%S)"
NFS_SERVER="192.168.10.183"
NFS_PATH="/home/nfs_share"

# 1. 备份etcd数据
kubectl get nodes -o jsonpath='{.items[?(@.metadata.labels.node-role\.kubernetes\.io/control-plane)].status.addresses[?(@.type=="InternalIP")].address}' | xargs -I {} ssh root@{} "
  ETCDCTL_API=3 etcdctl snapshot save /tmp/etcd-backup-$(date +%Y%m%d_%H%M%S).db \
    --endpoints=https://127.0.0.1:2379 \
    --cacert=/etc/kubernetes/pki/etcd/ca.crt \
    --cert=/etc/kubernetes/pki/etcd/server.crt \
    --key=/etc/kubernetes/pki/etcd/server.key
"

# 2. 备份Kubernetes配置
kubectl get all --all-namespaces -o yaml > ${BACKUP_DIR}/k8s-resources.yaml
kubectl get pv,pvc --all-namespaces -o yaml > ${BACKUP_DIR}/storage-resources.yaml

# 3. 备份用户数据 (从NFS)
rsync -avz root@${NFS_SERVER}:${NFS_PATH}/ ${BACKUP_DIR}/user-data/

# 4. 备份应用配置
kubectl get configmap,secret --all-namespaces -o yaml > ${BACKUP_DIR}/configs.yaml

echo "备份完成: ${BACKUP_DIR}"
```

#### B. 健康监控脚本
```bash
#!/bin/bash
# health-monitor.sh

# 检查关键服务
check_services() {
    echo "=== 集群健康检查 $(date) ==="
    
    # 检查节点状态
    echo "节点状态:"
    kubectl get nodes
    
    # 检查关键Pod
    echo "关键服务状态:"
    kubectl get pods -n vnc-system
    kubectl get pods -n kube-system | grep -E "(coredns|kube-proxy)"
    
    # 检查存储
    echo "存储状态:"
    df -h | grep nfs
    kubectl get pv | grep -v Available
    
    # 检查网络
    echo "网络连通性:"
    kubectl run test-dns --image=busybox --rm -it --restart=Never -- nslookup kubernetes.default.svc.cluster.local || echo "DNS异常"
}

# 每5分钟检查一次
while true; do
    check_services
    sleep 300
done
```

### 2. 中期改进 (1-2周)

#### A. 高可用Master节点
```yaml
# ha-master-setup.yaml
# 添加额外的Master节点实现HA

# 在node-181和node-182上部署Master组件
apiVersion: kubeadm.k8s.io/v1beta3
kind: ClusterConfiguration
controlPlaneEndpoint: "192.168.10.180:6443"  # 使用负载均衡器
etcd:
  external:
    endpoints:
    - https://192.168.10.180:2379
    - https://192.168.10.181:2379  # 新增etcd节点
    - https://192.168.10.182:2379  # 新增etcd节点
```

#### B. 存储冗余
```yaml
# storage-redundancy.yaml
apiVersion: v1
kind: StorageClass
metadata:
  name: redundant-nfs
provisioner: nfs.csi.k8s.io
parameters:
  server: 192.168.10.183
  share: /home/nfs_share
  # 添加备份NFS服务器
reclaimPolicy: Retain
volumeBindingMode: Immediate
---
# 配置NFS备份同步
# rsync -avz /home/nfs_share/ backup-server:/backup/nfs/
```

#### C. 服务反亲和性
```yaml
# anti-affinity-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vnc-manager-api
spec:
  replicas: 3
  template:
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
          - labelSelector:
              matchLabels:
                app: vnc-manager-api
            topologyKey: kubernetes.io/hostname
```

### 3. 长期规划 (1个月)

#### A. 多区域部署
```yaml
# multi-zone-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vnc-manager-api
spec:
  template:
    spec:
      affinity:
        nodeAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
          - weight: 100
            preference:
              matchExpressions:
              - key: topology.kubernetes.io/zone
                operator: In
                values: ["zone-a", "zone-b", "zone-c"]
```

#### B. 自动化备份
```yaml
# backup-cronjob.yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: daily-backup
spec:
  schedule: "0 2 * * *"  # 每天凌晨2点
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: backup
            image: backup-tool:latest
            command:
            - /bin/bash
            - -c
            - |
              # 执行备份脚本
              /scripts/backup-critical-data.sh
              # 上传到云存储
              aws s3 sync /backup/ s3://vnc-cluster-backup/
```

## 🚨 故障恢复流程

### Master节点故障
1. **检测**: 监控脚本发现API Server不可达
2. **评估**: 确认etcd数据完整性
3. **恢复**: 
   ```bash
   # 在备用节点恢复Master
   kubeadm init --config=master-recovery.yaml
   # 恢复etcd数据
   etcdctl snapshot restore /backup/etcd-backup.db
   ```

### NFS存储故障
1. **立即**: 切换到备用NFS服务器
2. **数据恢复**: 从最近备份恢复用户数据
3. **服务重启**: 重新挂载存储并重启Pod

### 网络分区
1. **隔离**: 确定受影响的节点
2. **迁移**: 将关键服务迁移到健康节点
3. **修复**: 恢复网络连接后重新平衡

### 完全集群故障
1. **重建**: 使用备份的配置重建集群
2. **数据恢复**: 恢复etcd和用户数据
3. **服务验证**: 逐步恢复和验证服务

## 📊 监控指标

### 关键指标
- 节点CPU/内存使用率 > 80%
- 磁盘使用率 > 85%
- Pod重启次数 > 5次/小时
- API响应时间 > 2秒
- etcd延迟 > 100ms

### 告警规则
```yaml
# prometheus-alerts.yaml
groups:
- name: cluster-health
  rules:
  - alert: NodeDown
    expr: up{job="kubernetes-nodes"} == 0
    for: 1m
    labels:
      severity: critical
    annotations:
      summary: "节点 {{ $labels.instance }} 离线"
      
  - alert: HighDiskUsage
    expr: (node_filesystem_size_bytes - node_filesystem_free_bytes) / node_filesystem_size_bytes > 0.85
    for: 5m
    labels:
      severity: warning
    annotations:
      summary: "磁盘使用率过高: {{ $value }}%"
```

## 🔧 实施优先级

### P0 (立即执行)
- [ ] 部署备份脚本
- [ ] 设置健康监控
- [ ] 配置告警通知

### P1 (本周内)
- [ ] 实施服务反亲和性
- [ ] 配置NFS备份同步
- [ ] 建立故障恢复文档

### P2 (本月内)
- [ ] 部署HA Master
- [ ] 实施自动化备份
- [ ] 多区域规划

## 📞 紧急联系

- **集群管理员**: [联系方式]
- **存储管理员**: [联系方式]  
- **网络管理员**: [联系方式]
- **备份恢复**: [联系方式]
