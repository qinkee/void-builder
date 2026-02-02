# 文件 API 错误说明

## 问题

访问文件 API 返回 500 错误：
```
GET /api/v1/pods/vnc-1/files?path=%2Froot%2Fworkspace
Status: 500 Internal Server Error
```

## 错误原因

**错误日志**:
```
container not found ("vnc")
Failed to execute command in pod vnc-1
```

**根本原因**: 
Pod `vnc-1` 缺少对应的 Service (`vnc-service-1`)。

这个 Pod 可能是在以下情况下创建的：
1. 在我们部署新代码之前创建
2. 创建过程中出现错误，Service 未成功创建
3. Service 被意外删除

## 解决方案

### 方案 1: 重新创建 Pod（推荐）

删除并重新创建 Pod，这样会使用新代码创建完整的资源（Pod + Service + Ingress）：

```bash
# 1. 删除现有 Pod
curl -X DELETE http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-1 \
  -H "Authorization: Bearer <token>"

# 2. 重新创建 Pod
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json"
```

### 方案 2: 手动创建 Service（临时方案）

如果不想删除 Pod，可以手动创建 Service：

```bash
kubectl apply -f - <<EOF
apiVersion: v1
kind: Service
metadata:
  name: vnc-service-1
  namespace: vnc-pods
  labels:
    app: vnc
    user: "1"
    managed-by: vnc-manager
  ownerReferences:
  - apiVersion: v1
    kind: Pod
    name: vnc-1
    uid: $(kubectl get pod vnc-1 -n vnc-pods -o jsonpath='{.metadata.uid}')
    controller: true
    blockOwnerDeletion: true
spec:
  type: ClusterIP
  selector:
    app: vnc
    user: "1"
  ports:
  - name: vnc
    port: 5901
    targetPort: 5901
    protocol: TCP
  - name: novnc
    port: 6080
    targetPort: 6080
    protocol: TCP
  - name: ssh
    port: 22
    targetPort: 22
    protocol: TCP
  - name: moltbot
    port: 18789
    targetPort: 18789
    protocol: TCP
EOF
```

**注意**: 方案 2 只创建了基础端口，不包含 3000-9000 的用户端口。

## 验证

创建 Service 后，验证文件 API 是否正常：

```bash
curl "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-1/files?path=%2Froot%2Fworkspace" \
  -H "Authorization: Bearer <token>"
```

## 预防措施

为了避免这个问题，确保：

1. **使用新代码创建 Pod**: 确保 API 服务已更新到最新版本
2. **检查资源创建**: 创建 Pod 后检查 Service 和 Ingress 是否都创建成功
3. **监控日志**: 定期检查 API 日志，及时发现资源创建失败

## 相关命令

```bash
# 检查 Pod 是否有对应的 Service
kubectl get svc -n vnc-pods | grep vnc-service-1

# 检查 Pod 是否有对应的 Ingress
kubectl get ingress -n vnc-pods | grep vnc-ingress-1

# 查看 Pod 详情
kubectl describe pod vnc-1 -n vnc-pods

# 查看 API 日志
kubectl logs -n vnc-system deployment/vnc-manager-api --tail=50
```

## 总结

这个错误与端口暴露功能无关，是因为 Pod 缺少必需的 Service 资源。

**推荐操作**: 重新创建 Pod 以使用完整的新功能（包括端口暴露）。
