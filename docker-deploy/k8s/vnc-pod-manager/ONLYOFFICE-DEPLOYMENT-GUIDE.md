# OnlyOffice Kubernetes 部署排查与避坑指南

## 📋 目录

- [当前稳定配置](#当前稳定配置)
- [常见问题排查](#常见问题排查)
- [版本管理策略](#版本管理策略)
- [部署前检查清单](#部署前检查清单)
- [回滚方案](#回滚方案)
- [监控和验证](#监控和验证)

---

## 🎯 当前稳定配置

### 镜像版本
```yaml
image: onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d
# 对应版本: 9.1.0-168
```

**⚠️ 重要**: 使用 SHA256 固定镜像版本，避免 `latest` 或版本号标签带来的不确定性。

### 核心环境变量

#### ConfigMap (onlyoffice-config)
```yaml
# JWT 配置
JWT_ENABLED: "false"                    # 禁用 OnlyOffice JWT，使用 API 层面的 token

# 数据库配置（内置 PostgreSQL）
DB_TYPE: "postgres"
DB_HOST: "localhost"
DB_PORT: "5432"
DB_NAME: "onlyoffice"
DB_USER: "onlyoffice"

# 私有 IP 访问配置（关键！）
DS_ALLOWPRIVATEIPADDRESS: "true"
DS_ALLOWMETAIPADDRESS: "true"
ALLOW_PRIVATE_IP_ADDRESS: "true"
ALLOW_META_IP_ADDRESS: "true"
```

#### Secret (onlyoffice-secret)
```yaml
DB_PWD: "onlyoffice_password"
JWT_SECRET: "your-very-secure-jwt-secret-change-in-production"
```

### PostStart 钩子配置

当前配置包含关键的私有 IP 访问修复：

```yaml
lifecycle:
  postStart:
    exec:
      command:
      - /bin/bash
      - -c
      - |
        # 等待配置文件生成
        sleep 10
        # 安装 jq 用于 JSON 处理
        apt-get update -qq && apt-get install -y -qq jq > /dev/null 2>&1 || true
        # 修改 local.json 允许私有 IP 访问
        if [ -f /etc/onlyoffice/documentserver/local.json ]; then
          cp /etc/onlyoffice/documentserver/local.json /tmp/local.json.bak
          cat > /tmp/patch.json << 'PATCH'
        {
          "services": {
            "CoAuthoring": {
              "requestFilteringAgent": {
                "allowPrivateIPAddress": true,
                "allowMetaIPAddress": true
              }
            }
          }
        }
        PATCH
          jq -s '.[0] * .[1]' /tmp/local.json.bak /tmp/patch.json > /etc/onlyoffice/documentserver/local.json || true
        fi
```

### 探针配置

```yaml
livenessProbe:
  httpGet:
    path: /healthcheck
    port: 80
  initialDelaySeconds: 60      # 给足时间初始化
  periodSeconds: 30
  timeoutSeconds: 10
  failureThreshold: 5          # 容忍更多失败

readinessProbe:
  httpGet:
    path: /healthcheck
    port: 80
  initialDelaySeconds: 30
  periodSeconds: 10
  timeoutSeconds: 5
  failureThreshold: 3
```

---

## 🔍 常见问题排查

### 问题 1: WebSocket 连接失败

**症状**:
```
WebSocket connection to 'wss://onlyoffice.vnc.service.thinkgs.cn/...' failed
```

**原因**:
- Nginx Proxy Manager (NPM) 使用 HTTP/2，不支持 WebSocket 升级

**解决方案**:
1. 清空 NPM 的 Advanced 配置中的自定义 Nginx 配置
2. 确保启用 "WebSocket Support" 复选框
3. 仅保留必要的超时配置：
   ```nginx
   proxy_read_timeout 3600s;
   proxy_send_timeout 3600s;
   proxy_connect_timeout 600s;
   client_max_body_size 500m;
   ```

**验证**:
```bash
# 测试 WebSocket 连接
curl -i -N -H "Connection: Upgrade" \
  -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Version: 13" \
  -H "Sec-WebSocket-Key: test" \
  https://onlyoffice.vnc.service.thinkgs.cn/
```

---

### 问题 2: 私有 IP 地址访问被拒绝

**症状**:
```
DNS lookup 10.233.x.x is not allowed. Because, It is private IP address.
Error: download error
```

**原因**:
- OnlyOffice 默认阻止访问私有 IP（安全考虑）
- K8s 集群内部通信使用私有 IP

**解决方案**:

需要**同时配置**两个地方：

#### 1. 环境变量（ConfigMap）
```yaml
DS_ALLOWPRIVATEIPADDRESS: "true"
DS_ALLOWMETAIPADDRESS: "true"
ALLOW_PRIVATE_IP_ADDRESS: "true"      # 8.2.0+ 版本必需
ALLOW_META_IP_ADDRESS: "true"
```

#### 2. JSON 配置文件（通过 postStart 钩子）
```json
{
  "services": {
    "CoAuthoring": {
      "requestFilteringAgent": {
        "allowPrivateIPAddress": true,
        "allowMetaIPAddress": true
      }
    }
  }
}
```

**注意**:
- 环境变量配置对某些版本可能不够
- JSON 配置文件修改在 Pod 重启后会丢失
- 必须在 postStart 钩子中自动应用

**验证**:
```bash
# 检查 Pod 内配置
kubectl exec -n vnc-system <pod-name> -- \
  cat /etc/onlyoffice/documentserver/local.json | jq '.services.CoAuthoring.requestFilteringAgent'

# 应该看到：
# {
#   "allowPrivateIPAddress": true,
#   "allowMetaIPAddress": true
# }
```

---

### 问题 3: 数据库密码问题

**症状**:
- OnlyOffice 无法连接内置 PostgreSQL
- 日志显示认证失败

**原因**:
- OnlyOffice 某些版本初始化时可能不正确设置数据库密码
- PostgreSQL 默认认证方式可能与配置不匹配

**当前方案**:
通过环境变量传递密码（已包含在 Secret 中）：
```yaml
env:
  - name: DB_PWD
    valueFrom:
      secretKeyRef:
        name: onlyoffice-secret
        key: DB_PWD
```

**高级修复方案（备用）**:
如果遇到密码问题，可以使用 `onlyoffice-fix-script` ConfigMap：

1. 已存在的 ConfigMap 包含 `fix-db-password.sh` 脚本
2. 修改 Deployment 添加：
   ```yaml
   volumeMounts:
   - name: fix-script
     mountPath: /scripts
     readOnly: true

   volumes:
   - name: fix-script
     configMap:
       name: onlyoffice-fix-script
       defaultMode: 0755

   lifecycle:
     postStart:
       exec:
         command:
         - /bin/bash
         - /scripts/fix-db-password.sh
   ```

---

### 问题 4: 版本升级后功能缺失或不稳定

**症状**:
- 升级到新版本后某些功能消失（如 AI 选项卡）
- 服务不稳定，频繁重启

**原因**:
- 不同 OnlyOffice 版本功能差异大
- 某些版本存在已知 bug
- 配置不兼容

**预防措施**:

1. **永远使用 SHA256 固定版本**
   ```yaml
   # ✅ 正确
   image: onlyoffice/documentserver@sha256:34b92f4a...

   # ❌ 错误
   image: onlyoffice/documentserver:latest
   image: onlyoffice/documentserver:9.1.0
   ```

2. **升级前创建备份**
   ```bash
   ./upgrade-onlyoffice.sh
   # 会自动创建 backups/onlyoffice-YYYYMMDD-HHMMSS/
   ```

3. **渐进式升级**
   - 不要跨多个大版本升级
   - 先在测试环境验证
   - 保持至少 3 个备份

4. **记录稳定配置**
   - 将稳定的 SHA256 记录在此文档
   - 定期提交到 Git
   - 标记 Git tag

---

## 📦 版本管理策略

### 推荐版本固定方式

```yaml
# 1. 获取当前稳定版本的 SHA256
docker pull onlyoffice/documentserver:9.1.0
docker inspect onlyoffice/documentserver:9.1.0 | grep -A 10 RepoDigests

# 2. 使用 SHA256 在部署文件中
image: onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d

# 3. 记录版本信息
echo "9.1.0-168" > VERSION.txt
git add VERSION.txt k8s/onlyoffice-deployment.yaml
git commit -m "fix: pin OnlyOffice to stable version 9.1.0-168"
git tag onlyoffice-v9.1.0-168
```

### 版本历史记录

| 版本 | SHA256 | 状态 | 备注 |
|------|--------|------|------|
| 9.1.0-168 | `34b92f4a67bf...` | ✅ 稳定 | 当前生产版本 |
| 9.2.1 | - | ❌ 不稳定 | 部署后服务异常 |
| 8.2.0 | - | ⚠️ 功能受限 | WebSocket 正常，但功能较少 |

---

## ✅ 部署前检查清单

### 1. 配置文件检查

```bash
# 检查部署文件语法
kubectl apply --dry-run=client -f k8s/onlyoffice-deployment.yaml

# 验证镜像 SHA256
grep "image:" k8s/onlyoffice-deployment.yaml | grep "@sha256"

# 确认环境变量
grep -A 20 "kind: ConfigMap" k8s/onlyoffice-deployment.yaml | grep ALLOW_PRIVATE_IP_ADDRESS

# 检查 postStart 钩子
grep -A 30 "postStart" k8s/onlyoffice-deployment.yaml | grep allowPrivateIPAddress
```

### 2. NPM 配置检查

- [ ] "WebSocket Support" 已启用
- [ ] HTTP/2 Support 已禁用（或使用默认）
- [ ] Advanced 配置中仅包含必要的超时设置
- [ ] SSL 证书有效
- [ ] 域名解析正确

### 3. 资源检查

```bash
# 检查 PVC 状态
kubectl get pvc onlyoffice-data -n vnc-system

# 检查 StorageClass
kubectl get storageclass 183nfs

# 检查节点资源
kubectl top nodes

# 确认命名空间
kubectl get namespace vnc-system
```

### 4. 依赖检查

```bash
# 检查 ConfigMap
kubectl get configmap onlyoffice-config -n vnc-system
kubectl get configmap onlyoffice-fix-script -n vnc-system

# 检查 Secret
kubectl get secret onlyoffice-secret -n vnc-system

# 检查 Service
kubectl get service onlyoffice -n vnc-system
kubectl get service onlyoffice-nodeport -n vnc-system
```

---

## 🔄 回滚方案

### 方案 1: 使用备份脚本回滚（推荐）

```bash
# 查看可用备份
ls -lth backups/

# 执行回滚
./rollback-onlyoffice.sh backups/onlyoffice-YYYYMMDD-HHMMSS -y

# 等待回滚完成
kubectl rollout status deployment/onlyoffice -n vnc-system
```

### 方案 2: 使用稳定部署文件

```bash
# 确保 Git 中有稳定配置
git log --oneline k8s/onlyoffice-deployment.yaml

# 应用稳定配置
kubectl apply -f k8s/onlyoffice-deployment.yaml

# 等待部署完成
kubectl rollout status deployment/onlyoffice -n vnc-system --timeout=10m
```

### 方案 3: Kubernetes 原生回滚

```bash
# 查看部署历史
kubectl rollout history deployment/onlyoffice -n vnc-system

# 回滚到上一个版本
kubectl rollout undo deployment/onlyoffice -n vnc-system

# 回滚到特定版本
kubectl rollout undo deployment/onlyoffice -n vnc-system --to-revision=14
```

### 方案 4: 直接修改镜像（快速回滚）

```bash
# 改回稳定镜像
kubectl set image deployment/onlyoffice \
  onlyoffice=onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d \
  -n vnc-system

# 等待完成
kubectl rollout status deployment/onlyoffice -n vnc-system
```

---

## 🔍 监控和验证

### 部署状态监控

```bash
# 实时监控 Pod 状态
kubectl get pods -n vnc-system -l app=onlyoffice -w

# 查看部署进度
kubectl rollout status deployment/onlyoffice -n vnc-system

# 查看 Pod 详细信息
kubectl describe pod -n vnc-system -l app=onlyoffice

# 查看日志
kubectl logs -n vnc-system -l app=onlyoffice --tail=100 -f
```

### 健康检查

```bash
# 1. 检查 healthcheck 端点
POD_NAME=$(kubectl get pods -n vnc-system -l app=onlyoffice -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n vnc-system $POD_NAME -- curl -f http://localhost/healthcheck

# 2. 检查通过 NodePort 访问
curl -f http://192.168.10.181:30980/healthcheck

# 3. 检查通过域名访问
curl -f https://onlyoffice.vnc.service.thinkgs.cn/healthcheck

# 4. 测试文档编辑功能
# 通过 API 创建编辑会话并验证
```

### 配置验证

```bash
# 验证私有 IP 配置（环境变量）
kubectl exec -n vnc-system $POD_NAME -- env | grep ALLOW_PRIVATE

# 验证私有 IP 配置（JSON 文件）
kubectl exec -n vnc-system $POD_NAME -- \
  cat /etc/onlyoffice/documentserver/local.json | jq '.services.CoAuthoring.requestFilteringAgent'

# 验证数据库连接
kubectl exec -n vnc-system $POD_NAME -- \
  pg_isready -h localhost -p 5432 -U onlyoffice

# 验证镜像版本
kubectl get deployment onlyoffice -n vnc-system -o jsonpath='{.spec.template.spec.containers[0].image}'
```

### 性能监控

```bash
# 查看资源使用
kubectl top pod -n vnc-system -l app=onlyoffice

# 查看 Pod 事件
kubectl get events -n vnc-system --field-selector involvedObject.name=$POD_NAME --sort-by='.lastTimestamp'

# 查看持久化存储使用
kubectl exec -n vnc-system $POD_NAME -- df -h | grep onlyoffice
```

---

## 🚨 紧急故障处理

### 问题：Pod CrashLoopBackOff

```bash
# 1. 查看崩溃原因
kubectl logs -n vnc-system $POD_NAME --previous

# 2. 检查资源限制
kubectl describe pod -n vnc-system $POD_NAME | grep -A 10 "Limits\|Requests"

# 3. 临时增加资源
kubectl patch deployment onlyoffice -n vnc-system -p '{"spec":{"template":{"spec":{"containers":[{"name":"onlyoffice","resources":{"limits":{"memory":"6Gi","cpu":"4"}}}]}}}}'

# 4. 如果仍失败，回滚版本
kubectl rollout undo deployment/onlyoffice -n vnc-system
```

### 问题：服务无响应

```bash
# 1. 检查 Pod 是否 Ready
kubectl get pods -n vnc-system -l app=onlyoffice

# 2. 重启 Pod（如果 Ready 但无响应）
kubectl delete pod -n vnc-system -l app=onlyoffice

# 3. 检查 Service 端点
kubectl get endpoints onlyoffice -n vnc-system

# 4. 检查网络策略
kubectl get networkpolicies -n vnc-system
```

### 问题：数据丢失风险

```bash
# 1. 立即备份 PVC 数据
kubectl exec -n vnc-system $POD_NAME -- \
  tar czf /tmp/onlyoffice-backup-$(date +%Y%m%d-%H%M%S).tar.gz \
  /var/www/onlyoffice/Data

# 2. 复制到本地
kubectl cp vnc-system/$POD_NAME:/tmp/onlyoffice-backup-*.tar.gz \
  ./backups/

# 3. 检查 PVC 状态
kubectl get pvc onlyoffice-data -n vnc-system -o yaml
```

---

## 📝 维护建议

### 定期任务

1. **每周**
   - 检查 Pod 健康状态
   - 查看错误日志
   - 监控资源使用

2. **每月**
   - 备份 PVC 数据
   - 清理旧的日志文件
   - 检查是否有安全更新

3. **每季度**
   - 评估版本升级
   - 测试回滚流程
   - 审查配置优化

### 文档更新

每次重大变更后更新：
- [ ] 当前稳定版本信息
- [ ] 版本历史表格
- [ ] 已知问题列表
- [ ] Git 提交记录

---

## 📚 参考资源

### 官方文档
- OnlyOffice Docker 部署: https://github.com/ONLYOFFICE/Docker-DocumentServer
- OnlyOffice API 文档: https://api.onlyoffice.com/editors/basic
- Kubernetes 最佳实践: https://kubernetes.io/docs/concepts/workloads/

### 工具脚本

项目中提供的脚本：
- `upgrade-onlyoffice.sh` - 升级脚本（自动备份）
- `rollback-onlyoffice.sh` - 回滚脚本
- `fresh-deploy-onlyoffice-9.2.1.sh` - 全新部署脚本
- `k8s/onlyoffice-deployment.yaml` - 稳定部署文件

### 重要文件位置

```
vnc-pod-manager/
├── k8s/
│   ├── onlyoffice-deployment.yaml          # 主部署文件 ⭐
│   ├── onlyoffice-deployment.yaml.backup-* # 自动备份
│   ├── onlyoffice-fix-db-password.sh       # 数据库密码修复
│   └── onlyoffice-init-fix.sh              # 初始化修复
├── backups/                                # 升级备份目录
│   └── onlyoffice-YYYYMMDD-HHMMSS/
│       ├── deployment-backup.yaml
│       ├── configmap-backup.yaml
│       ├── secret-backup.yaml
│       └── current-image.txt               # 镜像版本记录
├── upgrade-onlyoffice.sh                   # 升级工具
├── rollback-onlyoffice.sh                  # 回滚工具
└── ONLYOFFICE-DEPLOYMENT-GUIDE.md          # 本文档
```

---

## ✍️ 变更日志

### 2025-12-19
- ✅ 确认稳定版本: 9.1.0-168 (SHA: 34b92f4a...)
- ✅ 修复 WebSocket 连接问题（NPM 配置）
- ✅ 修复私有 IP 访问问题（环境变量 + JSON 配置）
- ✅ 创建升级和回滚脚本
- ✅ 创建本部署指南

### 后续计划
- [ ] 探索 AI 功能所需的具体版本
- [ ] 配置 Prometheus 监控
- [ ] 实现自动化健康检查
- [ ] 配置告警通知

---

**维护者**: 傻蛋 AI 团队
**最后更新**: 2025-12-19
**文档版本**: 1.0

---

## 🎓 最佳实践总结

### DO ✅
1. 使用 SHA256 固定镜像版本
2. 部署前创建备份
3. 同时配置环境变量和 JSON 文件（私有 IP）
4. 保持充足的资源限制
5. 使用 postStart 钩子自动修复配置
6. 定期提交稳定配置到 Git
7. 保留至少 3 个历史备份
8. 测试健康检查端点

### DON'T ❌
1. 不要使用 `latest` 标签
2. 不要跨多个大版本升级
3. 不要忽略 NPM WebSocket 配置
4. 不要手动修改 Pod 内配置（重启会丢失）
5. 不要在生产环境直接测试新版本
6. 不要删除 postStart 钩子
7. 不要减少探针的容错次数
8. 不要忽略错误日志

---

**记住**：稳定性 > 新功能。宁可使用旧版本稳定运行，也不要频繁升级导致服务中断。
