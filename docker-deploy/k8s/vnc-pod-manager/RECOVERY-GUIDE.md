# 集群快速恢复指南

## 🚨 紧急恢复流程

### 场景1: Master节点故障
```bash
# 1. 在新Master节点上安装基础组件
curl -s https://packages.cloud.google.com/apt/doc/apt-key.gpg | apt-key add -
echo "deb https://apt.kubernetes.io/ kubernetes-xenial main" > /etc/apt/sources.list.d/kubernetes.list
apt update && apt install -y kubeadm kubelet kubectl

# 2. 恢复etcd配置
tar -xzf cluster-config-backup-*.tar.gz
cp -r */etcd-config/etc/kubernetes/pki/etcd/ /etc/kubernetes/pki/

# 3. 初始化集群
kubeadm init --pod-network-cidr=10.244.0.0/16

# 4. 恢复配置
kubectl apply -f */k8s-configs/
```

### 场景2: 完全重建集群
```bash
# 1. 解压备份
tar -xzf cluster-config-backup-*.tar.gz
cd cluster-config-backup-*/

# 2. 执行重建脚本
./rebuild-cluster.sh

# 3. 重新部署应用
cd deployment-scripts/vnc-pod-manager/
./deploy.sh all
```

### 场景3: 配置丢失恢复
```bash
# 恢复特定组件配置
kubectl apply -f k8s-configs/vnc-system.yaml
kubectl apply -f k8s-configs/storage.yaml
kubectl apply -f k8s-configs/network.yaml
```

## 📋 备份文件说明

| 文件/目录 | 内容 | 用途 |
|-----------|------|------|
| `k8s-configs/` | K8s资源配置 | 恢复集群状态 |
| `node-configs/` | 节点系统配置 | 重建节点 |
| `deployment-scripts/` | 部署脚本 | 重新部署应用 |
| `etcd-config/` | etcd配置文件 | 恢复集群数据 |
| `rebuild-cluster.sh` | 自动恢复脚本 | 一键重建 |

## ⚡ 快速命令

```bash
# 查看备份内容
tar -tzf cluster-config-backup-*.tar.gz | head -20

# 提取特定文件
tar -xzf cluster-config-backup-*.tar.gz */k8s-configs/vnc-system.yaml

# 验证配置
kubectl apply --dry-run=client -f k8s-configs/

# 检查集群状态
kubectl get nodes,pods --all-namespaces
```

## 🔧 故障排查

### 常见问题
1. **证书过期**: 重新生成集群证书
2. **网络插件**: 重新安装CNI插件
3. **存储问题**: 检查NFS服务器连接
4. **DNS解析**: 重启CoreDNS

### 验证步骤
```bash
# 1. 检查节点状态
kubectl get nodes

# 2. 检查系统Pod
kubectl get pods -n kube-system

# 3. 检查VNC系统
kubectl get pods -n vnc-system

# 4. 测试服务
curl http://api.vnc.service.thinkgs.cn/health
```
