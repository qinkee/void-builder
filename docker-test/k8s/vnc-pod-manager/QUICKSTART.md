# 快速开始 - 一键部署

## 在K8s集群环境中执行

### 1. 确认连接到正确的K8s集群

```bash
kubectl cluster-info
kubectl config current-context
```

### 2. 切换到项目目录

```bash
cd /path/to/void-builder/docker-test/k8s/vnc-pod-manager
```

### 3. 执行一键部署

```bash
chmod +x deploy.sh
./deploy.sh all
```

脚本将自动完成：
1. ✅ 部署OnlyOffice Document Server
2. ✅ 更新ConfigMap和Secret
3. ✅ 构建API Docker镜像
4. ✅ 推送镜像到仓库
5. ✅ 重启API服务
6. ✅ 验证部署状态

### 4. 查看部署结果

```bash
# 检查服务状态
kubectl get pods -n vnc-system
kubectl get svc -n vnc-system

# 查看API日志
kubectl logs -n vnc-system -l app=vnc-manager-api --tail=50

# 查看OnlyOffice日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=50
```

## 访问服务

- **API服务**: `http://<NodeIP>:8000`
- **OnlyOffice**: `http://<NodeIP>:30980`
- **API文档**: `http://<NodeIP>:8000/docs`

## 测试新功能

### 文件操作API

```bash
# 替换为实际的token和pod名称
TOKEN="your-user-token"
POD_NAME="vnc-user123"

# 列出文件
curl -X GET "http://<NodeIP>:8000/api/v1/pods/${POD_NAME}/files?path=/home/nodeuser/workspace" \
  -H "Authorization: Bearer ${TOKEN}"
```

### OnlyOffice预览

```bash
# 获取预览配置
curl -X GET "http://<NodeIP>:8000/api/v1/office/preview-config?pod_name=${POD_NAME}&file_path=/home/nodeuser/workspace/test.docx" \
  -H "Authorization: Bearer ${TOKEN}"
```

## 故障排查

如果部署失败，请检查：

1. **kubectl连接**: 确保能连接到K8s集群
2. **Docker环境**: 确保Docker运行正常
3. **镜像仓库**: 确保能访问`192.168.10.252:31832`
4. **资源限制**: OnlyOffice需要至少2Gi内存

详细故障排查请参考：`DEPLOYMENT.md`

## 回滚

```bash
# 查看部署历史
kubectl rollout history deployment/vnc-manager-api -n vnc-system

# 回滚到上一版本
kubectl rollout undo deployment/vnc-manager-api -n vnc-system

# 删除OnlyOffice
kubectl delete -f k8s/onlyoffice-deployment.yaml
```

## 更多信息

- 完整部署文档: `DEPLOYMENT.md`
- 实施细节: `FILE_API_ONLYOFFICE_IMPLEMENTATION.md`
- 前端集成示例: 参考实施文档第四章
