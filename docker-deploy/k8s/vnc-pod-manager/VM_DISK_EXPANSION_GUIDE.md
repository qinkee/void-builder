# 虚拟机磁盘扩容指南

## 概述

node-master和node-181都是运行CentOS 7的虚拟机，使用LVM管理磁盘。扩容分为两个阶段：
1. **虚拟化平台扩展虚拟磁盘**（在宿主机上操作）
2. **虚拟机内部扩展文件系统**（在虚拟机内操作）

---

## 当前磁盘状态

```
node-master: 50GB，已使用41.8GB (84%)
node-181:    50GB，已使用37GB (74%)
node-182:    50GB，已使用19GB (38%) ✓ 健康

目标: 扩容至100GB
```

---

## 方案一：使用自动化脚本（推荐）

### 步骤1: 在虚拟化平台扩展虚拟磁盘

根据你的虚拟化平台选择：

#### VMware ESXi/vSphere
```bash
1. 登录vSphere Web界面
2. 选择虚拟机 node-master
3. 关闭虚拟机（或确保支持热扩展）
4. 右键 → 编辑设置
5. 选择"硬盘1" → 修改大小为 100GB
6. 点击"确定"
7. 启动虚拟机（如果关闭了）

# 对node-181重复相同步骤
```

#### Proxmox VE
```bash
# 通过Web界面
1. 选择VM → Hardware
2. 选择硬盘 → Disk Action → Resize
3. 增加 +50GB
4. 点击 Resize disk

# 或通过命令行（在Proxmox宿主机）
qm resize <node-master-vmid> scsi0 +50G
qm resize <node-181-vmid> scsi0 +50G
```

#### KVM/libvirt
```bash
# 在KVM宿主机上
# 1. 查看虚拟机磁盘
virsh domblklist node-master

# 2. 关闭虚拟机
virsh shutdown node-master

# 3. 扩展磁盘镜像
qemu-img resize /var/lib/libvirt/images/node-master.qcow2 100G

# 4. 启动虚拟机
virsh start node-master

# 对node-181重复
```

### 步骤2: 在虚拟机内部运行自动化脚本

将`expand-vm-disk.sh`脚本上传到虚拟机并执行：

```bash
# 方法1: 直接在虚拟机上运行（推荐）
# 1. SSH登录到node-master
ssh root@192.168.10.180

# 2. 创建脚本
cat > /tmp/expand-vm-disk.sh << 'EOF'
# ... (将expand-vm-disk.sh的内容粘贴到这里) ...
EOF

# 3. 设置执行权限
chmod +x /tmp/expand-vm-disk.sh

# 4. 运行脚本
/tmp/expand-vm-disk.sh

# 方法2: 从本地上传脚本
scp expand-vm-disk.sh root@192.168.10.180:/tmp/
ssh root@192.168.10.180 'bash /tmp/expand-vm-disk.sh'
```

**对node-181重复相同步骤**：
```bash
scp expand-vm-disk.sh root@192.168.10.181:/tmp/
ssh root@192.168.10.181 'bash /tmp/expand-vm-disk.sh'
```

---

## 方案二：手动逐步操作

如果不使用自动化脚本，可以手动执行以下步骤：

### 1. 扫描新磁盘空间

```bash
# SSH登录虚拟机
ssh root@192.168.10.180

# 重新扫描SCSI总线
echo "- - -" > /sys/class/scsi_host/host0/scan
echo "- - -" > /sys/class/scsi_host/host1/scan
echo "- - -" > /sys/class/scsi_host/host2/scan

# 重新读取分区表
partprobe /dev/sda  # 或 /dev/vda，根据实际情况
```

### 2. 扩展分区

```bash
# 查看当前分区
lsblk
fdisk -l

# 使用growpart扩展分区（推荐）
# 如果没有安装，先安装
yum install -y cloud-utils-growpart

# 扩展最后一个分区（通常是sda2或sda3）
growpart /dev/sda 2  # 或 growpart /dev/sda 3
```

### 3. 扩展物理卷（PV）

```bash
# 查看当前物理卷
pvdisplay

# 扩展物理卷
pvresize /dev/sda2  # 根据实际分区调整

# 验证
pvdisplay
```

### 4. 扩展逻辑卷（LV）

```bash
# 查看卷组
vgdisplay

# 查看逻辑卷
lvdisplay

# 扩展逻辑卷（使用所有可用空间）
lvextend -l +100%FREE /dev/centos/root

# 或指定大小
# lvextend -L +50G /dev/centos/root

# 验证
lvdisplay
```

### 5. 扩展文件系统

```bash
# 检查文件系统类型
df -T /

# 如果是XFS（CentOS 7默认）
xfs_growfs /dev/mapper/centos-root

# 如果是EXT4/EXT3
# resize2fs /dev/mapper/centos-root
```

### 6. 验证结果

```bash
# 查看磁盘使用情况
df -h /

# 应该看到从50G扩展到接近100G
# Filesystem               Size  Used Avail Use% Mounted on
# /dev/mapper/centos-root   99G   42G   58G  42%  /
```

---

## 验证扩容成功

### 在虚拟机内验证

```bash
# SSH到node-master
ssh root@192.168.10.180

# 查看磁盘大小
df -h / | grep centos-root
# 期望输出: 接近100G

# 查看LVM信息
lvdisplay /dev/centos/root | grep "LV Size"
# 期望输出: 接近100G

# SSH到node-181重复检查
ssh root@192.168.10.181
df -h / | grep centos-root
```

### 在Kubernetes集群验证

```bash
# 在本地运行
export KUBECONFIG=~/.kube/config-k8s-remote

# 检查节点状态（应该没有DiskPressure）
kubectl get nodes
kubectl describe node node-master | grep -A 5 Conditions
kubectl describe node node-181 | grep -A 5 Conditions

# 应该看不到 DiskPressure: True

# 检查节点磁盘使用率
kubectl run disk-check --image=alpine:3.18 --restart=Never --rm -i -n vnc-system \
  --overrides='{
    "spec": {
      "nodeSelector": {"kubernetes.io/hostname": "node-master"},
      "hostNetwork": true,
      "containers": [{
        "name": "disk-check",
        "image": "alpine:3.18",
        "command": ["/bin/sh", "-c", "chroot /host df -h / | grep centos-root"],
        "securityContext": {"privileged": true},
        "volumeMounts": [{"name": "host", "mountPath": "/host"}]
      }],
      "volumes": [{"name": "host", "hostPath": {"path": "/"}}]
    }
  }'
```

---

## 常见问题

### Q1: 扩容需要重启虚拟机吗？
**A**: 取决于虚拟化平台：
- **VMware ESXi**: 支持热扩展（不需要重启）
- **Proxmox**: 支持热扩展（不需要重启）
- **KVM**: 部分支持，建议重启以确保识别

### Q2: 扩容会影响Kubernetes集群吗？
**A**:
- 如果支持热扩展：**不会影响**，pod继续运行
- 如果需要重启VM：会短暂影响该节点上的pod，Kubernetes会自动重新调度

### Q3: 扩容失败了怎么办？
**A**:
1. 检查虚拟化平台是否成功扩展虚拟磁盘
2. 运行 `lsblk` 查看新空间是否被识别
3. 检查 `/var/log/messages` 查看错误日志
4. 如果LVM扩展失败，可以回滚：
   ```bash
   # LVM操作是安全的，不会丢失数据
   # 最多重新运行扩展命令即可
   ```

### Q4: 可以在线扩容吗？
**A**:
- **文件系统**: XFS和EXT4都支持在线扩容，不需要卸载
- **物理磁盘**: 取决于虚拟化平台，大多数支持热扩展
- **建议**: 在业务低峰期执行，更安全

### Q5: 扩容后Kubernetes还显示DiskPressure?
**A**:
```bash
# Kubernetes每隔一段时间检查一次，等待5-10分钟
# 或手动触发重新检查
kubectl get nodes -w

# 强制更新节点状态
kubectl cordon node-master
kubectl uncordon node-master
```

---

## 扩容时间预估

| 步骤 | 预计时间 | 说明 |
|------|----------|------|
| 虚拟化平台扩展磁盘 | 1-5分钟 | 取决于平台和是否需要重启 |
| VM内部扫描识别 | 30秒 | 重新扫描SCSI总线 |
| 扩展分区 | 30秒 | growpart命令 |
| 扩展PV/LV | 1分钟 | LVM操作 |
| 扩展文件系统 | 2-5分钟 | 取决于数据量 |
| **总计** | **10-15分钟/节点** | 包括验证时间 |

---

## 扩容后的监控

### 设置告警阈值

扩容完成后，建议设置新的告警阈值：

```bash
# 磁盘使用率告警
# 之前: 85% 触发DiskPressure
# 建议: 75% 发出警告，85% 采取行动
```

### 定期检查

```bash
# 每周检查磁盘使用情况
kubectl run disk-check --schedule="0 2 * * 0" ...

# 或在crontab中添加
0 2 * * 0 df -h / | mail -s "Disk Usage Report" admin@example.com
```

---

## 回滚方案

**注意**: 磁盘扩容操作通常**不可逆**，但不会丢失数据。

如果扩容后遇到问题：
1. 扩容本身不会影响原有数据
2. LVM操作可以暂停，不影响现有系统
3. 最坏情况：重新创建虚拟机，恢复数据备份

**建议**: 扩容前做快照备份：
```bash
# VMware: 在vSphere中创建快照
# Proxmox: qm snapshot <vmid> pre-resize
# KVM: virsh snapshot-create-as node-master pre-resize
```

---

## 总结

### 推荐方案（最简单）

```bash
1. 在虚拟化平台扩展虚拟磁盘到100GB
2. 将expand-vm-disk.sh上传到虚拟机
3. 运行脚本自动完成扩容
4. 验证结果
```

### 扩容后预期效果

```
node-master: 50GB (84%) → 100GB (42%) ✓
node-181:    50GB (74%) → 100GB (37%) ✓

预期磁盘使用率: 35-45%
告警阈值: 75%
安全余量: 充足
```

---

**文档版本**: v1.0
**创建日期**: 2024-11-30
**适用系统**: CentOS 7 + LVM
**测试状态**: 待测试
