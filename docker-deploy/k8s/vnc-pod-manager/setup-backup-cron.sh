#!/bin/bash
# setup-backup-cron.sh - 设置定期备份任务

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_SCRIPT="$SCRIPT_DIR/cluster-config-backup.sh"
BACKUP_STORAGE="/backup/cluster-configs"

# 创建备份存储目录
mkdir -p "$BACKUP_STORAGE"

# 创建备份包装脚本
cat > "$SCRIPT_DIR/scheduled-backup.sh" << EOF
#!/bin/bash
# 定期备份包装脚本

cd "$SCRIPT_DIR"

# 执行备份
BACKUP_FILE=\$(./cluster-config-backup.sh | grep "备份文件:" | awk '{print \$2}')

if [ -n "\$BACKUP_FILE" ] && [ -f "\$BACKUP_FILE" ]; then
    # 移动到备份存储目录
    mv "\$BACKUP_FILE" "$BACKUP_STORAGE/"
    
    # 保留最近7个备份
    cd "$BACKUP_STORAGE"
    ls -t cluster-config-backup-*.tar.gz | tail -n +8 | xargs -r rm -f
    
    echo "✅ 定期备份完成: \$(basename \$BACKUP_FILE)"
    echo "📁 备份位置: $BACKUP_STORAGE/\$(basename \$BACKUP_FILE)"
else
    echo "❌ 备份失败"
    exit 1
fi
EOF

chmod +x "$SCRIPT_DIR/scheduled-backup.sh"

# 添加到crontab
echo "设置定期备份任务..."
(crontab -l 2>/dev/null; echo "0 3 * * 0 $SCRIPT_DIR/scheduled-backup.sh >> /var/log/cluster-backup.log 2>&1") | crontab -

echo "✅ 定期备份设置完成!"
echo "📅 备份计划: 每周日凌晨3点"
echo "📁 备份存储: $BACKUP_STORAGE"
echo "📝 日志文件: /var/log/cluster-backup.log"
echo ""
echo "🔍 查看当前cron任务:"
crontab -l | grep cluster-backup || echo "未找到备份任务"
