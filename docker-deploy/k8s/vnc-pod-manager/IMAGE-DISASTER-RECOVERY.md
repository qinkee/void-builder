# 镜像仓库容灾分析

## 🚨 当前镜像依赖风险

### 关键发现
- **私有镜像仓库**: `192.168.10.252:31832` (单点故障)
- **关键私有镜像**: 
  - `vnc/manager-api:latest` (API服务)
  - `vnc/happy-claude:latest` (VNC桌面)

### 风险评估
| 风险类型 | 影响程度 | 恢复难度 | 备注 |
|---------|---------|---------|------|
| 私有仓库故障 | 🔴 严重 | 🔴 困难 | 无法创建新Pod |
| 公共镜像不可达 | 🟡 中等 | 🟢 简单 | 可重新拉取 |
| 镜像版本丢失 | 🔴 严重 | 🔴 困难 | 需要重新构建 |

## 🛡️ 完整恢复所需组件

### 1. 配置文件 ✅
- Kubernetes资源配置
- 节点系统配置  
- 部署脚本

### 2. 镜像文件 ⚠️
- 私有镜像 (关键)
- 系统镜像 (可重新拉取)

### 3. 数据存储 (可选)
- 用户工作空间数据
- 应用状态数据

## 🔧 镜像容灾方案

### 立即实施
1. **备份关键镜像**
   ```bash
   ./backup-docker-images.sh
   ```

2. **多仓库策略**
   ```bash
   # 推送到备用仓库
   docker tag 192.168.10.252:31832/vnc/manager-api:latest backup-registry/vnc/manager-api:latest
   docker push backup-registry/vnc/manager-api:latest
   ```

### 长期规划
1. **Harbor企业仓库**
   - 高可用部署
   - 镜像复制
   - 垃圾回收

2. **云端备份**
   - 阿里云ACR
   - 腾讯云TCR
   - Docker Hub

## ✅ 完整恢复清单

有了以下备份，可以100%恢复集群:

### 必需文件
- [ ] 集群配置备份 (已完成)
- [ ] Docker镜像备份 (待执行)
- [ ] 镜像仓库配置

### 可选文件  
- [ ] 用户数据备份
- [ ] 监控配置
- [ ] 日志数据

## 🚀 一键恢复流程

```bash
# 1. 恢复镜像
tar -xzf docker-images-backup-*.tar.gz
cd docker-images-backup-*/
./restore-images.sh

# 2. 恢复集群
tar -xzf cluster-config-backup-*.tar.gz  
cd cluster-config-backup-*/
./rebuild-cluster.sh

# 3. 验证服务
kubectl get pods --all-namespaces
curl http://api.vnc.service.thinkgs.cn/health
```
