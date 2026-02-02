# ConfigMap 错误 - 快速修复指南

## 问题

创建 VNC Pod 时报错：
```
Error: configmap "vnc-manager-config" not found
```

Pod 状态：`Pending`  
容器状态：`CreateContainerConfigError`

## 原因

Pod 是用旧版本代码创建的，引用了跨命名空间的 ConfigMap。

## 解决方案

### 方法 1: 通过 API 删除并重新创建（推荐）

```bash
# 1. 删除失败的 Pod
curl -X DELETE http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-<user_id> \
  -H "Authorization: Bearer <your-token>"

# 2. 重新创建 Pod
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json"
```

### 方法 2: 直接使用 kubectl（管理员）

```bash
# 1. 强制删除失败的 Pod
kubectl delete pod vnc-<user_id> -n vnc-pods --force --grace-period=0

# 2. 删除相关资源（如果存在）
kubectl delete svc vnc-service-<user_id> -n vnc-pods --ignore-not-found
kubectl delete ingress vnc-ingress-<user_id> -n vnc-pods --ignore-not-found

# 3. 通过 API 重新创建
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json"
```

## 验证

### 检查 Pod 状态

```bash
kubectl get pod vnc-<user_id> -n vnc-pods
```

**预期**: 状态应该是 `Running`，不再是 `Pending`

### 检查 Pod 事件

```bash
kubectl describe pod vnc-<user_id> -n vnc-pods | tail -20
```

**预期**: 没有 ConfigMap 错误

### 检查容器状态

```bash
kubectl get pod vnc-<user_id> -n vnc-pods -o jsonpath='{.status.containerStatuses[0].state}'
```

**预期**: 显示 `running`，不是 `waiting`

## 预防

1. **确保 API 服务已更新**
   ```bash
   kubectl get pods -n vnc-system -l app=vnc-manager-api
   ```
   检查 Pod 的 AGE，应该是最近创建的

2. **检查镜像版本**
   ```bash
   kubectl get deployment vnc-manager-api -n vnc-system -o jsonpath='{.spec.template.spec.containers[0].image}'
   ```
   应该显示：`192.168.10.252:31832/vnc/manager-api:latest`

3. **测试 Pod 创建**
   - 创建新 Pod 前，确认 API 服务已更新
   - 创建后立即检查 Pod 状态
   - 如果出现 Pending，立即检查事件

## 已修复的版本

- **修复时间**: 2026-02-01 18:30 CST
- **版本**: v2.0.1
- **修复内容**: 移除跨命名空间 ConfigMap 引用

## 受影响的 Pod

只有在修复之前创建的 Pod 会受影响。修复后创建的 Pod 不会有这个问题。

**如何识别受影响的 Pod**:
```bash
kubectl get pods -n vnc-pods -o wide
```

如果 Pod 状态是 `Pending` 且创建时间在 18:30 之前，需要删除重建。

## 批量修复脚本

如果有多个失败的 Pod：

```bash
#!/bin/bash
# 查找所有 Pending 状态的 VNC Pod
for pod in $(kubectl get pods -n vnc-pods --field-selector=status.phase=Pending -o name | grep vnc-); do
  echo "Deleting $pod..."
  kubectl delete $pod -n vnc-pods --force --grace-period=0
done

echo "All failed pods deleted. Please recreate them via API."
```

## 联系支持

如果问题仍然存在：
1. 检查 API 服务日志
2. 检查 Pod 事件
3. 提供错误信息

---

**状态**: ✅ 已修复  
**最后更新**: 2026-02-01 18:33 CST
