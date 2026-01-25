#!/bin/bash
# backup-docker-images.sh - 备份关键Docker镜像

set -e

BACKUP_DIR="/tmp/docker-images-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

echo "🐳 开始备份Docker镜像..."

# 1. 获取所有使用的镜像
echo "📋 收集集群中使用的镜像..."
kubectl get pods --all-namespaces -o jsonpath='{range .items[*]}{.spec.containers[*].image}{"\n"}{end}' | sort | uniq > "$BACKUP_DIR/image-list.txt"

# 2. 分类镜像
echo "🏷️ 分类镜像..."
grep "192.168.10.252" "$BACKUP_DIR/image-list.txt" > "$BACKUP_DIR/private-images.txt" || touch "$BACKUP_DIR/private-images.txt"
grep -v "192.168.10.252" "$BACKUP_DIR/image-list.txt" > "$BACKUP_DIR/public-images.txt" || touch "$BACKUP_DIR/public-images.txt"

# 3. 备份私有镜像 (关键)
echo "💾 备份私有镜像..."
mkdir -p "$BACKUP_DIR/private-images"

while read -r image; do
    if [ -n "$image" ]; then
        echo "备份镜像: $image"
        # 导出镜像
        image_name=$(echo "$image" | sed 's/[\/:]/_/g')
        docker pull "$image" 2>/dev/null || echo "警告: 无法拉取 $image"
        docker save "$image" | gzip > "$BACKUP_DIR/private-images/${image_name}.tar.gz"
    fi
done < "$BACKUP_DIR/private-images.txt"

# 4. 备份关键公共镜像
echo "🌐 备份关键公共镜像..."
mkdir -p "$BACKUP_DIR/public-images"

# 关键系统镜像
CRITICAL_IMAGES=(
    "k8s.gcr.io/kube-apiserver:v1.26.4"
    "k8s.gcr.io/kube-controller-manager:v1.26.4"
    "k8s.gcr.io/kube-scheduler:v1.26.4"
    "k8s.gcr.io/kube-proxy:v1.26.4"
    "k8s.gcr.io/coredns/coredns:v1.9.3"
    "onlyoffice/documentserver@sha256:34b92f4a67bfd939bd6b75893e8217556e3b977f81e49472f7e28737b741ba1d"
    "redis:7-alpine"
    "quay.io/calico/node:v3.24.5"
    "quay.io/calico/kube-controllers:v3.24.5"
)

for image in "${CRITICAL_IMAGES[@]}"; do
    echo "备份关键镜像: $image"
    image_name=$(echo "$image" | sed 's/[\/:]/_/g' | sed 's/@sha256_/_sha256_/g')
    docker pull "$image" 2>/dev/null || echo "警告: 无法拉取 $image"
    docker save "$image" | gzip > "$BACKUP_DIR/public-images/${image_name}.tar.gz"
done

# 5. 创建镜像恢复脚本
cat > "$BACKUP_DIR/restore-images.sh" << 'EOF'
#!/bin/bash
# 镜像恢复脚本

set -e

echo "🐳 开始恢复Docker镜像..."

# 恢复私有镜像
echo "💾 恢复私有镜像..."
for image_file in private-images/*.tar.gz; do
    if [ -f "$image_file" ]; then
        echo "恢复: $image_file"
        gunzip -c "$image_file" | docker load
    fi
done

# 恢复公共镜像
echo "🌐 恢复公共镜像..."
for image_file in public-images/*.tar.gz; do
    if [ -f "$image_file" ]; then
        echo "恢复: $image_file"
        gunzip -c "$image_file" | docker load
    fi
done

echo "✅ 镜像恢复完成"
echo "🔍 验证镜像:"
docker images | head -10
EOF

chmod +x "$BACKUP_DIR/restore-images.sh"

# 6. 创建镜像清单
cat > "$BACKUP_DIR/image-manifest.txt" << EOF
Docker镜像备份清单
备份时间: $(date)
备份位置: $BACKUP_DIR

📊 镜像统计:
私有镜像数量: $(wc -l < "$BACKUP_DIR/private-images.txt")
关键公共镜像数量: ${#CRITICAL_IMAGES[@]}
总镜像数量: $(wc -l < "$BACKUP_DIR/image-list.txt")

🏷️ 私有镜像列表:
$(cat "$BACKUP_DIR/private-images.txt")

🌐 关键公共镜像:
$(printf '%s\n' "${CRITICAL_IMAGES[@]}")

📁 备份结构:
├── image-list.txt        # 完整镜像列表
├── private-images.txt    # 私有镜像列表
├── public-images.txt     # 公共镜像列表
├── private-images/       # 私有镜像备份
├── public-images/        # 关键公共镜像备份
├── restore-images.sh     # 镜像恢复脚本
└── image-manifest.txt    # 本清单文件

🚨 重要提醒:
1. 私有镜像是集群恢复的关键依赖
2. 公共镜像可以重新拉取，但备份可加速恢复
3. 镜像仓库故障时，此备份是唯一恢复途径
4. 建议定期更新镜像备份
EOF

# 7. 压缩备份
echo "📦 压缩镜像备份..."
tar -czf "$BACKUP_DIR.tar.gz" -C "$(dirname $BACKUP_DIR)" "$(basename $BACKUP_DIR)"

echo "✅ Docker镜像备份完成!"
echo "📁 备份文件: $BACKUP_DIR.tar.gz"
echo "📊 备份大小: $(du -sh $BACKUP_DIR.tar.gz | cut -f1)"

# 显示备份内容
echo ""
echo "📋 备份内容摘要:"
echo "私有镜像: $(cat $BACKUP_DIR/private-images.txt | wc -l) 个"
echo "关键镜像: ${#CRITICAL_IMAGES[@]} 个"
echo "备份文件: $(find $BACKUP_DIR -name "*.tar.gz" | wc -l) 个"

echo ""
echo "🎯 下一步建议:"
echo "1. 将镜像备份上传到安全位置"
echo "2. 测试镜像恢复流程"
echo "3. 建立私有镜像仓库的备份策略"
echo "4. 考虑使用Harbor等企业级镜像仓库"
