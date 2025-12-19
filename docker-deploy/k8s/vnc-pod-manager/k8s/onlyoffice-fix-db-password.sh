#!/bin/bash
# OnlyOffice 数据库密码修复脚本
# 解决 OnlyOffice 初始化时未设置数据库密码的 bug

set -e

echo "[$(date)] 开始修复 OnlyOffice 数据库密码..."

# 等待 PostgreSQL 启动
echo "[$(date)] 等待 PostgreSQL 启动..."
for i in {1..30}; do
    if pg_isready -h localhost -p 5432 -U postgres > /dev/null 2>&1; then
        echo "[$(date)] PostgreSQL 已就绪"
        break
    fi
    echo "[$(date)] 等待 PostgreSQL... ($i/30)"
    sleep 2
done

# 等待并强制终止现有的docservice/converter进程（防止它们用旧密码连接）
echo "[$(date)] 检查并终止现有服务进程..."
sleep 5
pkill -9 -f "node.*docservice" 2>/dev/null || echo "无docservice进程"
pkill -9 -f "node.*converter" 2>/dev/null || echo "无converter进程"

# 等待 onlyoffice 数据库用户被创建
echo "[$(date)] 等待 onlyoffice 数据库用户创建..."
for i in {1..60}; do
    if su - postgres -c "psql -tAc \"SELECT 1 FROM pg_roles WHERE rolname='onlyoffice'\"" | grep -q 1; then
        echo "[$(date)] onlyoffice 用户已创建"
        break
    fi
    echo "[$(date)] 等待用户创建... ($i/60)"
    sleep 2
done

# 设置数据库密码
echo "[$(date)] 设置数据库用户密码..."
su - postgres -c "psql -c \"ALTER ROLE onlyoffice WITH PASSWORD 'onlyoffice_password';\"" && {
    echo "[$(date)] 密码设置成功"
} || {
    echo "[$(date)] 警告: 设置密码失败"
}

# 更新 pg_hba.conf 允许密码认证
echo "[$(date)] 配置 PostgreSQL 认证..."
if ! grep -q "host.*onlyoffice.*onlyoffice.*127.0.0.1" /etc/postgresql/16/main/pg_hba.conf; then
    cat >> /etc/postgresql/16/main/pg_hba.conf <<'EOF'
# Allow onlyoffice user with password from localhost
host    onlyoffice      onlyoffice      127.0.0.1/32            scram-sha-256
host    onlyoffice      onlyoffice      ::1/128                 scram-sha-256
EOF
    echo "[$(date)] pg_hba.conf 已更新"

    # 重载 PostgreSQL 配置
    su - postgres -c "psql -c 'SELECT pg_reload_conf();'" > /dev/null 2>&1
    echo "[$(date)] PostgreSQL 配置已重载"
else
    echo "[$(date)] pg_hba.conf 已包含正确配置"
fi

# 等待 supervisor 启动
echo "[$(date)] 等待 supervisor 启动..."
for i in {1..30}; do
    if supervisorctl status > /dev/null 2>&1; then
        echo "[$(date)] Supervisor 已就绪"
        break
    fi
    echo "[$(date)] 等待 supervisor... ($i/30)"
    sleep 2
done

# 重启 docservice 和 converter 以应用新密码
echo "[$(date)] 重启服务以应用配置..."
supervisorctl restart ds:docservice ds:converter > /dev/null 2>&1 || {
    echo "[$(date)] 警告: 重启服务失败，将在后台重试"
    (sleep 10 && supervisorctl restart ds:docservice ds:converter) &
}

echo "[$(date)] 数据库密码修复完成！"
