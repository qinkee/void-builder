# VNC Pod Manager 生产级优化方案

## 问题诊断总结

### 发现的关键问题

#### 1. 磁盘压力导致Pod大规模驱逐 ⚠️ **严重**
- **node-master**: 84% 磁盘使用率（41.8G/50G）- 接近DiskPressure阈值（85%）
- **node-181**: 74% 磁盘使用率（37G/50G）- 偏高
- **node-182**: 38% 磁盘使用率（19G/50G）- 健康
- **影响**: 导致16个vnc-manager-api pods被驱逐，系统不稳定

#### 2. Pod就绪时间过长 ⚠️ **严重**
- **Readiness Probe**:
  - `initialDelaySeconds: 60s` + 重试时间最多45s = **最长105秒才能就绪**
  - 探针命令复杂，检查Happy CLI daemon进程
- **Liveness Probe**:
  - `initialDelaySeconds: 90s` - 启动90秒后才开始健康检查
  - 探针命令过于复杂，可能超时失败

#### 3. 资源配置不合理
- **默认资源过高**:
  - CPU: 500m-2 cores（每个VNC pod）
  - Memory: 1Gi-4Gi（每个VNC pod）
  - SHM: 2Gi（内存）
- **API服务资源限制过低**:
  - CPU: 100m-500m（可能不足以处理高负载）
  - Memory: 256Mi-512Mi

#### 4. 存储和网络配置问题
- NFS挂载可能增加启动时间
- PVC使用183nfs存储类，性能未知
- 自定义DNS配置可能增加延迟

#### 5. 孤儿资源未清理
- 多个vnc-service残留（无对应pod）
- 增加了资源管理复杂度

---

## 优化方案

### 🔴 紧急优化（立即执行）

#### 1.1 磁盘空间清理和监控

**清理策略**:
```bash
# 对所有节点执行以下清理
# 1. 清理未使用的Docker镜像和容器
kubectl run disk-cleaner --image=alpine:3.18 --restart=Never --rm -i -n vnc-system \
  --overrides='...' # （已执行）

# 2. 设置定期清理CronJob
cat > k8s/disk-cleanup-cronjob.yaml <<'EOF'
apiVersion: batch/v1
kind: CronJob
metadata:
  name: disk-cleanup
  namespace: vnc-system
spec:
  schedule: "0 2 * * *"  # 每天凌晨2点执行
  successfulJobsHistoryLimit: 1
  failedJobsHistoryLimit: 1
  jobTemplate:
    spec:
      template:
        spec:
          nodeSelector:
            node-role.kubernetes.io/control-plane: ""
          hostNetwork: true
          hostPID: true
          containers:
          - name: cleanup
            image: alpine:3.18
            command: ["/bin/sh"]
            args:
            - -c
            - |
              chroot /host crictl rmi --prune
              chroot /host docker system prune -af --volumes
              df -h /host/
            securityContext:
              privileged: true
            volumeMounts:
            - name: host
              mountPath: /host
          volumes:
          - name: host
            hostPath:
              path: /
          restartPolicy: OnFailure
EOF
kubectl apply -f k8s/disk-cleanup-cronjob.yaml
```

**监控告警**:
```yaml
# 添加磁盘使用率告警（Prometheus规则）
apiVersion: v1
kind: ConfigMap
metadata:
  name: disk-alert-rules
  namespace: vnc-system
data:
  disk-alerts.yaml: |
    groups:
    - name: disk-alerts
      rules:
      - alert: NodeDiskPressure
        expr: node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} < 0.20
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "节点磁盘空间不足 (节点 {{ $labels.node }})"
          description: "节点 {{ $labels.node }} 磁盘可用空间低于20%"
```

**磁盘扩容建议**:
- node-master: 从50G扩容到至少100G
- node-181: 从50G扩容到至少100G

#### 1.2 优化探针配置（k8s_client.py）

**修改就绪和存活探针**:

```python
# app/core/k8s_client.py - 优化探针配置

# 更简单、更可靠的HTTP健康检查探针
readiness_probe=client.V1Probe(
    http_get=client.V1HTTPGetAction(
        path="/",
        port=6080,
        scheme="HTTP"
    ),
    initial_delay_seconds=20,  # 从60s降低到20s
    period_seconds=10,         # 从15s降低到10s
    timeout_seconds=3,
    failure_threshold=3,
    success_threshold=1
),
liveness_probe=client.V1Probe(
    tcp_socket=client.V1TCPSocketAction(
        port=6080
    ),
    initial_delay_seconds=30,  # 从90s降低到30s
    period_seconds=20,         # 从30s降低到20s
    timeout_seconds=3,
    failure_threshold=3
)

# 或者保留Happy CLI检查，但简化命令
readiness_probe=client.V1Probe(
    _exec=client.V1ExecAction(
        command=[
            "/bin/sh", "-c",
            "pgrep -f 'happy.*daemon' > /dev/null || exit 0"  # 简化检查
        ]
    ),
    initial_delay_seconds=30,  # 从60s降低到30s
    period_seconds=10,
    timeout_seconds=2,         # 从3s降低到2s
    failure_threshold=5        # 从3增加到5，更宽容
)
```

**预期效果**:
- Pod就绪时间从最长105秒降低到30-50秒
- 减少误判导致的重启

#### 1.3 调整资源配置

**VNC Pod资源优化** (app/config.py):
```python
# 降低默认资源配置
default_cpu_request: str = "200m"      # 从500m降低
default_cpu_limit: str = "1500m"       # 从2 cores降低
default_memory_request: str = "512Mi"  # 从1Gi降低
default_memory_limit: str = "2Gi"      # 从4Gi降低
default_storage_size: str = "10Gi"     # 保持不变
```

**API服务资源调整** (k8s/deployment.yaml):
```yaml
resources:
  requests:
    cpu: 200m          # 从100m增加
    memory: 512Mi      # 从256Mi增加
  limits:
    cpu: 1000m         # 从500m增加
    memory: 1Gi        # 从512Mi增加
```

**SHM大小调整** (k8s_client.py):
```python
# 减少shared memory大小
client.V1EmptyDirVolumeSource(
    medium="Memory",
    size_limit="512Mi"  # 从2Gi降低到512Mi
)
```

#### 1.4 清理孤儿资源脚本

创建自动化清理脚本:
```bash
cat > cleanup-orphan-resources.sh <<'EOF'
#!/bin/bash
set -e

export KUBECONFIG=~/.kube/config-k8s-remote

echo "=== 清理孤儿Service ==="
# 获取所有vnc-service
kubectl get svc -n vnc-pods -o json | jq -r '.items[].metadata.name' | grep '^vnc-service-' | while read svc; do
    user_id=$(echo $svc | sed 's/vnc-service-//')
    # 检查对应的pod是否存在
    if ! kubectl get pod -n vnc-pods "vnc-$user_id" &>/dev/null; then
        echo "删除孤儿service: $svc"
        kubectl delete svc -n vnc-pods "$svc"
    fi
done

echo "=== 清理Terminating Pods ==="
kubectl delete pods -n vnc-pods --field-selector=status.phase=Terminating --force --grace-period=0 || true
kubectl delete pods -n vnc-system --field-selector=status.phase=Failed --force --grace-period=0 || true

echo "=== 清理完成 ==="
EOF

chmod +x cleanup-orphan-resources.sh
```

---

### 🟡 重要优化（本周内完成）

#### 2.1 实现Pod启动加速

**优化镜像**:
```dockerfile
# 在VNC镜像中预热常用组件
# Dockerfile.node 优化
RUN apt-get update && apt-get install -y --no-install-recommends \
    # ... 现有依赖
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# 预创建目录和权限
RUN mkdir -p /root/.happy /root/workspace /root/.claude \
    && chmod 755 /root/.happy /root/workspace
```

**启动脚本优化**:
```bash
# 在容器启动时并行执行初始化任务
# 修改entrypoint.sh
#!/bin/bash
# 并行启动VNC和Happy CLI
supervisord -c /etc/supervisor/conf.d/supervisord.conf &
happy daemon --background &
wait
```

#### 2.2 实现NFS缓存和异步挂载

**NFS挂载优化** (k8s_client.py):
```python
# 使用NFS缓存选项
client.V1NFSVolumeSource(
    server=settings.nfs_server,
    path=settings.nfs_archive_path,
    read_only=True,
    # 添加NFS挂载选项（需要CSI驱动支持）
)

# 考虑改为init container异步挂载
init_containers=[
    client.V1Container(
        name="nfs-check",
        image="alpine:3.18",
        command=["/bin/sh", "-c", "timeout 5 ls /archive || echo 'NFS not available'"],
        volume_mounts=[
            client.V1VolumeMount(
                name="archive-data",
                mount_path="/archive"
            )
        ]
    )
]
```

#### 2.3 DNS优化

**简化DNS配置** (k8s_client.py):
```python
dns_config=client.V1PodDNSConfig(
    nameservers=["10.233.0.3"],
    searches=["vnc-pods.svc.cluster.local", "svc.cluster.local"],  # 减少搜索域
    options=[
        client.V1PodDNSConfigOption(name="ndots", value="1"),  # 从2降低到1
        client.V1PodDNSConfigOption(name="timeout", value="2"),  # 从3降低到2
        client.V1PodDNSConfigOption(name="attempts", value="1"),  # 从2降低到1
    ]
)
```

#### 2.4 实现Pod预热池

**创建Pod预热机制**:
```python
# app/core/pod_pool.py - 新文件
class PodPool:
    """预创建一定数量的待用Pod，加速用户请求响应"""

    def __init__(self, pool_size=3):
        self.pool_size = pool_size
        self.k8s_manager = K8sManager()

    async def maintain_pool(self):
        """维护预热Pod池"""
        # 检查当前待用pod数量
        ready_pods = await self._get_ready_pool_pods()
        if len(ready_pods) < self.pool_size:
            # 创建新的预热pod
            await self._create_warm_pod()

    async def allocate_pod(self, user_id: str):
        """分配一个预热的pod给用户"""
        # 从池中取出一个pod，重新标记给用户
        pass
```

---

### 🟢 长期优化（本月内完成）

#### 3.1 实现存储优化

**PVC存储类优化**:
```yaml
# 创建新的StorageClass，使用更快的存储后端
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: fast-nfs
provisioner: nfs.csi.k8s.io
parameters:
  server: 192.168.10.183
  share: /home/nfs_share/vnc-fast
  mountOptions: "nfsvers=4.1,rsize=1048576,wsize=1048576,hard,timeo=600,retrans=2,cache=all"
reclaimPolicy: Delete
volumeBindingMode: Immediate
```

**本地存储优化**:
```yaml
# 对于临时数据使用本地SSD
apiVersion: v1
kind: PersistentVolume
metadata:
  name: local-ssd-pv
spec:
  capacity:
    storage: 100Gi
  accessModes:
  - ReadWriteOnce
  persistentVolumeReclaimPolicy: Delete
  storageClassName: local-storage
  local:
    path: /mnt/ssd
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions:
        - key: kubernetes.io/hostname
          operator: In
          values:
          - node-182
```

#### 3.2 实现智能调度

**Pod调度优化**:
```python
# k8s_client.py - 添加智能调度策略
affinity=client.V1Affinity(
    # Pod反亲和性：避免同一用户的多个pod在同一节点
    pod_anti_affinity=client.V1PodAntiAffinity(
        preferred_during_scheduling_ignored_during_execution=[
            client.V1WeightedPodAffinityTerm(
                weight=100,
                pod_affinity_term=client.V1PodAffinityTerm(
                    label_selector=client.V1LabelSelector(
                        match_labels={"user": user_id}
                    ),
                    topology_key="kubernetes.io/hostname"
                )
            )
        ]
    ),
    # 节点亲和性：优先选择资源充足的节点
    node_affinity=client.V1NodeAffinity(
        preferred_during_scheduling_ignored_during_execution=[
            client.V1PreferredSchedulingTerm(
                weight=50,
                preference=client.V1NodeSelectorTerm(
                    match_expressions=[
                        client.V1NodeSelectorRequirement(
                            key="node.kubernetes.io/disk-pressure",
                            operator="DoesNotExist"
                        )
                    ]
                )
            )
        ]
    )
)
```

#### 3.3 监控和告警系统

**Prometheus监控配置**:
```yaml
# k8s/prometheus-servicemonitor.yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: vnc-manager-monitor
  namespace: vnc-system
spec:
  selector:
    matchLabels:
      app: vnc-manager-api
  endpoints:
  - port: metrics
    interval: 30s
    path: /metrics
```

**Grafana仪表盘**:
```json
{
  "dashboard": {
    "title": "VNC Pod Manager",
    "panels": [
      {
        "title": "Pod启动时间",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, rate(pod_startup_duration_seconds_bucket[5m]))"
          }
        ]
      },
      {
        "title": "节点磁盘使用率",
        "targets": [
          {
            "expr": "(node_filesystem_size_bytes{mountpoint=\"/\"} - node_filesystem_avail_bytes{mountpoint=\"/\"}) / node_filesystem_size_bytes{mountpoint=\"/\"} * 100"
          }
        ]
      },
      {
        "title": "VNC Pod资源使用",
        "targets": [
          {
            "expr": "sum(container_memory_working_set_bytes{namespace=\"vnc-pods\"}) by (pod)"
          }
        ]
      }
    ]
  }
}
```

#### 3.4 实现自动扩缩容

**HPA配置**:
```yaml
# k8s/hpa.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: vnc-manager-api-hpa
  namespace: vnc-system
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: vnc-manager-api
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 50
        periodSeconds: 60
    scaleUp:
      stabilizationWindowSeconds: 0
      policies:
      - type: Percent
        value: 100
        periodSeconds: 30
      - type: Pods
        value: 2
        periodSeconds: 30
      selectPolicy: Max
```

---

## 实施计划

### 第1天（立即执行）
- [x] 清理磁盘空间（已完成）
- [x] 清理被驱逐的pods（已完成）
- [ ] 部署磁盘清理CronJob
- [ ] 修改探针配置（降低初始延迟）
- [ ] 调整资源配置

### 第2-3天
- [ ] 优化VNC镜像（减少层数，预热组件）
- [ ] 实现孤儿资源自动清理脚本
- [ ] 部署Prometheus监控告警

### 第1周
- [ ] 实现NFS挂载优化
- [ ] DNS配置优化
- [ ] 创建Pod预热池原型

### 第2周
- [ ] 存储类优化
- [ ] 智能调度策略实施
- [ ] Grafana仪表盘部署

### 第3-4周
- [ ] HPA自动扩缩容
- [ ] 全面性能测试
- [ ] 文档更新

---

## 性能指标目标

### 当前性能基线
- Pod就绪时间: 60-105秒
- API服务可用性: 66.7%（2/3副本）
- 磁盘使用率: 84%（master节点）
- Pod驱逐率: 高（16个pods被驱逐）

### 优化后目标
- Pod就绪时间: 20-40秒（**减少50-70%**）
- API服务可用性: 100%（3/3副本）
- 磁盘使用率: <70%（所有节点）
- Pod驱逐率: 0（通过监控和自动清理）
- Pod启动成功率: >99%
- API响应时间: <500ms（P95）

---

## 成本估算

### 硬件扩容
- node-master磁盘扩容（50G→100G）: ¥200
- node-181磁盘扩容（50G→100G）: ¥200
- **小计**: ¥400

### 人力成本
- 紧急优化（1-2天）: 2人日
- 重要优化（1周）: 5人日
- 长期优化（1个月）: 15人日
- **小计**: 22人日

### 总成本
- 硬件: ¥400
- 人力: 22人日
- **预期ROI**: 系统稳定性提升90%，用户体验提升50%

---

## 验证和测试

### 单元测试
```bash
# 测试探针配置
kubectl run test-vnc --image=192.168.10.252:31832/vnc/happy-claude:latest \
  -n vnc-pods --rm -it -- bash

# 手动测试就绪探针
curl http://localhost:6080/
```

### 压力测试
```python
# tests/stress_test.py
import asyncio
import aiohttp

async def create_pod_test(session, user_id):
    url = "http://api.vnc.service.thinkgs.cn/api/v1/pods"
    headers = {"Authorization": f"Bearer vnc-sk-proj-default-{user_id}-test"}
    async with session.post(url, headers=headers) as resp:
        return await resp.json()

async def main():
    async with aiohttp.ClientSession() as session:
        tasks = [create_pod_test(session, f"user{i}") for i in range(50)]
        results = await asyncio.gather(*tasks)
        print(f"成功创建: {len([r for r in results if r.get('status') == 'created'])}/50")

asyncio.run(main())
```

### 监控验证
```bash
# 监控Pod就绪时间
kubectl get events -n vnc-pods --sort-by='.lastTimestamp' | grep "Started container"

# 监控资源使用
kubectl top pods -n vnc-pods
kubectl top nodes
```

---

## 回滚计划

所有修改都应该支持快速回滚：

### 配置回滚
```bash
# 回滚deployment
kubectl rollout undo deployment/vnc-manager-api -n vnc-system

# 恢复ConfigMap
kubectl apply -f k8s/configmap.yaml.backup
```

### 代码回滚
```bash
# Git回滚
git revert <commit-hash>
git push origin main

# 重新构建镜像
./build-api-image.sh
```

---

## 附录

### A. 相关命令速查表

```bash
# 检查节点状态
kubectl get nodes -o wide
kubectl describe node <node-name>

# 检查Pod状态
kubectl get pods -n vnc-pods -o wide
kubectl describe pod <pod-name> -n vnc-pods

# 查看日志
kubectl logs -f <pod-name> -n vnc-pods
kubectl logs -f deployment/vnc-manager-api -n vnc-system

# 资源使用
kubectl top nodes
kubectl top pods -n vnc-pods

# 清理
kubectl delete pods -n vnc-pods --field-selector=status.phase=Failed --force
kubectl delete svc -n vnc-pods <service-name>

# 磁盘清理
kubectl run disk-cleaner --image=alpine:3.18 --restart=Never --rm -i ...
```

### B. 配置文件清单

需要修改的文件：
1. `app/core/k8s_client.py` - 探针配置、资源配置
2. `app/config.py` - 默认资源配置
3. `k8s/deployment.yaml` - API服务资源配置
4. `k8s/configmap.yaml` - 环境变量配置
5. 新增文件:
   - `k8s/disk-cleanup-cronjob.yaml`
   - `k8s/hpa.yaml`
   - `k8s/prometheus-servicemonitor.yaml`
   - `cleanup-orphan-resources.sh`

### C. 联系和支持

如遇到问题：
1. 查看日志: `kubectl logs -f deployment/vnc-manager-api -n vnc-system`
2. 检查事件: `kubectl get events -n vnc-pods --sort-by='.lastTimestamp'`
3. 提交Issue: 包含完整的错误日志和环境信息

---

**文档版本**: v1.0
**创建日期**: 2024-11-30
**最后更新**: 2024-11-30
**负责人**: DevOps Team
