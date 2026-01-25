# 集群恢复所需镜像清单

## 🔴 关键私有镜像 (必须备份)

| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `192.168.10.252:31832/vnc/manager-api:latest` | VNC管理API服务 | 🔴 P0 | **核心服务**，无此镜像无法管理VNC Pod |
| `192.168.10.252:31832/vnc/happy-claude:latest` | VNC桌面环境 | 🔴 P0 | **用户桌面**，无此镜像无法创建用户Pod |

## 🟡 关键系统镜像 (建议备份)

### Kubernetes核心组件
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `k8s.gcr.io/kube-apiserver:v1.26.4` | API服务器 | 🟡 P1 | 集群控制平面核心 |
| `k8s.gcr.io/kube-controller-manager:v1.26.4` | 控制器管理器 | 🟡 P1 | 资源控制器 |
| `k8s.gcr.io/kube-scheduler:v1.26.4` | 调度器 | 🟡 P1 | Pod调度核心 |
| `k8s.gcr.io/kube-proxy:v1.26.4` | 网络代理 | 🟡 P1 | 网络服务发现 |
| `k8s.gcr.io/coredns/coredns:v1.9.3` | DNS服务 | 🟡 P1 | 集群DNS解析 |

### 网络组件
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `quay.io/calico/node:v3.24.5` | Calico网络节点 | 🟡 P1 | Pod网络通信 |
| `quay.io/calico/kube-controllers:v3.24.5` | Calico控制器 | 🟡 P1 | 网络策略管理 |
| `k8s.gcr.io/dns/k8s-dns-node-cache:1.22.18` | DNS缓存 | 🟢 P2 | DNS性能优化 |

### 应用服务
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d` | 文档预览服务 | 🟡 P1 | 固定SHA256，确保版本一致 |
| `redis:7-alpine` | 缓存数据库 | 🟡 P1 | 会话和缓存存储 |

## 🟢 辅助组件镜像 (可重新拉取)

### 存储和网络
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `swr.cn-east-2.myhuaweicloud.com/kuboard-dependency/nfs-subdir-external-provisioner:v4.0.2` | NFS存储供应商 | 🟢 P2 | 动态存储分配 |
| `swr.cn-east-2.myhuaweicloud.com/kuboard-dependency/ingress-nginx:v1.0.0` | Nginx Ingress | 🟢 P2 | 外部访问入口 |
| `docker.io/library/nginx:1.23.2` | Nginx代理 | 🟢 P2 | 负载均衡 |

### 管理工具
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `eipwork/kuboard:v3.5.2.4` | 集群管理界面 | 🟢 P3 | 可选管理工具 |
| `swr.cn-east-2.myhuaweicloud.com/kuboard/kuboard-pv-browser:v3.0.1` | 存储浏览器 | 🟢 P3 | 存储管理工具 |
| `k8s.gcr.io/metrics-server/metrics-server:v0.6.2` | 指标收集 | 🟢 P3 | 监控数据收集 |
| `alpine:3.18` | 工具镜像 | 🟢 P3 | 清理任务等 |

### 测试组件 (可忽略)
| 镜像名称 | 用途 | 优先级 | 注意事项 |
|---------|------|--------|---------|
| `docker.io/mirantis/k8s-netchecker-agent:v1.2.2` | 网络测试代理 | ⚪ P4 | 测试工具，非必需 |
| `docker.io/mirantis/k8s-netchecker-server:v1.2.2` | 网络测试服务 | ⚪ P4 | 测试工具，非必需 |
| `quay.io/coreos/etcd:v3.5.6` | etcd数据库 | ⚪ P4 | 测试组件中的etcd |

## 📊 备份策略建议

### 立即备份 (P0 - 关键)
```bash
# 私有镜像 - 必须备份
192.168.10.252:31832/vnc/manager-api:latest
192.168.10.252:31832/vnc/happy-claude:latest
```

### 优先备份 (P1 - 重要)
```bash
# 系统核心组件
k8s.gcr.io/kube-apiserver:v1.26.4
k8s.gcr.io/kube-controller-manager:v1.26.4
k8s.gcr.io/kube-scheduler:v1.26.4
k8s.gcr.io/kube-proxy:v1.26.4
k8s.gcr.io/coredns/coredns:v1.9.3

# 网络组件
quay.io/calico/node:v3.24.5
quay.io/calico/kube-controllers:v3.24.5

# 应用服务
onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d
redis:7-alpine
```

## ⚠️ 关键注意事项

### 1. 私有镜像仓库风险
- **单点故障**: `192.168.10.252:31832` 故障将导致无法创建新Pod
- **版本锁定**: 使用`latest`标签，版本可能变化
- **网络依赖**: 恢复时需要网络访问私有仓库

### 2. 镜像版本固定
- **OnlyOffice**: 使用SHA256固定版本，确保一致性
- **Kubernetes**: 版本必须匹配 (v1.26.4)
- **Calico**: 网络组件版本兼容性重要

### 3. 恢复优先级
1. **P0镜像**: 无此无法启动核心服务
2. **P1镜像**: 影响集群基本功能
3. **P2镜像**: 影响辅助功能
4. **P3镜像**: 管理和监控功能
5. **P4镜像**: 测试和调试功能

### 4. 备份大小估算
- **P0镜像**: ~2-3GB (关键私有镜像)
- **P1镜像**: ~5-8GB (系统核心组件)
- **全部镜像**: ~15-20GB (包含所有组件)

## 🚀 快速恢复命令

```bash
# 1. 恢复关键私有镜像
docker load < vnc-manager-api.tar.gz
docker load < vnc-happy-claude.tar.gz

# 2. 恢复系统镜像
docker load < kube-apiserver-v1.26.4.tar.gz
docker load < coredns-v1.9.3.tar.gz
docker load < calico-node-v3.24.5.tar.gz

# 3. 恢复应用镜像
docker load < onlyoffice-documentserver.tar.gz
docker load < redis-7-alpine.tar.gz

# 4. 验证镜像
docker images | grep -E "(vnc|kube|calico|onlyoffice|redis)"
```
