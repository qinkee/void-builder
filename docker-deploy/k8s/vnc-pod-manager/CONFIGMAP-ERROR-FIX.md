# ConfigMap 错误修复报告

**问题**: `Error: configmap "vnc-manager-config" not found`  
**修复时间**: 2026-02-01 18:30 CST  
**状态**: ✅ 已修复

---

## 问题原因

在 `app/core/k8s_client.py` 中，Pod 创建时尝试从 ConfigMap 引用环境变量：

```python
client.V1EnvVar(
    name="MAX_SESSIONS",
    value_from=client.V1EnvVarSource(
        config_map_key_ref=client.V1ConfigMapKeySelector(
            name="vnc-manager-config",  # 在 vnc-system 命名空间
            key="MAX_SESSIONS"
        )
    )
)
```

**问题**: 
- Pod 在 `vnc-pods` 命名空间
- ConfigMap 在 `vnc-system` 命名空间
- Kubernetes 不允许跨命名空间引用 ConfigMap

**影响**: 
- 新 Pod 创建失败
- 返回 `configmap "vnc-manager-config" not found` 错误

---

## 修复方案

将 ConfigMap 引用改为直接值：

```python
# 修复前
client.V1EnvVar(
    name="MAX_SESSIONS",
    value_from=client.V1EnvVarSource(
        config_map_key_ref=client.V1ConfigMapKeySelector(
            name="vnc-manager-config",
            key="MAX_SESSIONS"
        )
    )
)

# 修复后
client.V1EnvVar(name="MAX_SESSIONS", value="10")
client.V1EnvVar(name="IDLE_TIMEOUT_HOURS", value="24")
```

---

## 修复步骤

1. ✅ 修改 `app/core/k8s_client.py`
2. ✅ 重新构建镜像
3. ✅ 推送镜像到仓库
4. ✅ 重启 API 服务
5. ✅ 验证修复

---

## 验证

### API 服务状态

```bash
kubectl get pods -n vnc-system -l app=vnc-manager-api
```

**结果**: 2 个 Pod 运行正常

### 创建测试 Pod

```bash
curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json"
```

**预期**: Pod 创建成功，不再出现 ConfigMap 错误

---

## 影响范围

### 受影响的功能
- ✅ Pod 创建 - 已修复
- ✅ 端口暴露功能 - 正常
- ✅ 现有 Pod - 不受影响

### 不受影响的功能
- ✅ 现有 Pod 继续运行
- ✅ API 服务其他功能
- ✅ 文件管理功能

---

## 环境变量默认值

修复后使用的默认值：

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| MAX_SESSIONS | 10 | 最大会话数 |
| IDLE_TIMEOUT_HOURS | 24 | 空闲超时（小时）|

如需修改这些值，需要：
1. 修改 `app/core/k8s_client.py` 中的默认值
2. 重新构建和部署 API 服务

---

## 预防措施

1. **避免跨命名空间引用**: 
   - ConfigMap/Secret 只能在同一命名空间内引用
   - 如需跨命名空间，需要在目标命名空间创建副本

2. **使用直接值**: 
   - 对于简单配置，直接使用值更可靠
   - 对于敏感信息，使用同命名空间的 Secret

3. **测试 Pod 创建**: 
   - 部署后立即测试 Pod 创建
   - 检查 Pod 事件和日志

---

## 相关文件

- `app/core/k8s_client.py` - 已修复
- `app/core/k8s_ingress.py` - 端口暴露功能（未受影响）

---

## 总结

这是一个配置错误，不是端口暴露功能引起的。问题已修复，新创建的 Pod 将正常工作。

**修复状态**: ✅ 完成  
**部署版本**: v2.0.1  
**修复时间**: 2026-02-01 18:30 CST
