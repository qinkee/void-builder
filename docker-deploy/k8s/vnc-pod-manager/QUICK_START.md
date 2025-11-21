# FileBrowser + OnlyOffice 快速启动指南

## 一键启动 (Docker)

### 前置要求
- Docker 已安装
- 端口可用: 8080, 8081, 9980

### 启动脚本

创建 `quick-start.sh`:

```bash
#!/bin/bash

set -e

echo "========================================="
echo " FileBrowser + OnlyOffice 快速部署"
echo "========================================="
echo ""

# 清理旧容器
echo "1. 清理旧容器..."
docker rm -f node-claude onlyoffice 2>/dev/null || true

# 创建网络
echo "2. 创建 Docker 网络..."
docker network create office-network 2>/dev/null || echo "  网络已存在"

# 创建数据目录
echo "3. 创建数据目录..."
mkdir -p /tmp/onlyoffice-data /tmp/onlyoffice-app-data
chmod 777 /tmp/onlyoffice-data /tmp/onlyoffice-app-data

# 启动 OnlyOffice
echo "4. 启动 OnlyOffice Document Server..."
docker run -d --name onlyoffice \
  --network office-network \
  -p 9980:80 \
  -e JWT_ENABLED=false \
  -e WOPI_ENABLED=true \
  -v /tmp/onlyoffice-data:/var/www/onlyoffice/Data \
  -v /tmp/onlyoffice-app-data:/var/lib/onlyoffice/documentserver/App_Data \
  onlyoffice/documentserver:latest

echo "  OnlyOffice 容器已启动，等待服务就绪..."

# 等待 OnlyOffice 启动
for i in {1..60}; do
  if curl -s http://localhost:9980/healthcheck 2>/dev/null | grep -q "true"; then
    echo "  ✓ OnlyOffice 服务就绪 (${i}秒)"
    break
  fi
  if [ $i -eq 60 ]; then
    echo "  ✗ OnlyOffice 启动超时"
    exit 1
  fi
  sleep 1
done

# 配置 OnlyOffice (禁用 secure_link)
echo "5. 配置 OnlyOffice..."
docker exec onlyoffice bash -c 'cat > /etc/nginx/includes/ds-docservice.conf << '\''EOF'\''
#welcome page
location = / { return 308 $the_scheme://$the_host$the_prefix/welcome/; }

#script caching protection
location ~ ^(?<cache>\/web-apps\/apps\/(?!api\/documents\/api\.js$).*)$ {
  return 308 $the_scheme://$the_host$the_prefix/9.1.0-$cache_tag$cache;
}

#disable caching for api.js
location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)?\/(web-apps\/apps\/api\/documents\/api\.js)$ {
  expires off;
  add_header Cache-Control "no-store, no-cache, must-revalidate";
  gzip_static on;
  alias  /var/www/onlyoffice/documentserver/$2;
}

location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)?\/(document_editor_service_worker.js)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  gzip_static on;
  alias  /var/www/onlyoffice/documentserver/sdkjs/common/serviceworker/$2;
}

#suppress logging the unsupported locale error
location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)?\/(web-apps|sdkjs-plugins)(\/.*\.json)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  error_log /dev/null crit;
  gzip_static on;
  alias /var/www/onlyoffice/documentserver/$2$3;
}

location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)?\/(web-apps|sdkjs|sdkjs-plugins|fonts|dictionaries)(\/.*) {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  gzip_static on;
  alias /var/www/onlyoffice/documentserver/$2$3;
}

# 禁用 secure_link 验证 - 允许直接访问缓存文件
location ~* ^(\/cache\/files.*)(\/.*) {
  alias /var/lib/onlyoffice/documentserver/App_Data$1;
  add_header Content-Disposition "attachment; filename*=UTF-8'\'''\''$arg_filename";
}

# Allow "/internal" and "/info" only from 127.0.0.1
location ~* ^(\/[\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)?\/(internal|info)(\/.*) {
  allow 127.0.0.1;
  deny all;
  proxy_pass http://docservice/$2$3;
}

location / {
  proxy_pass http://docservice;
  proxy_http_version 1.1;
  proxy_read_timeout 300s;
  proxy_send_timeout 300s;
  proxy_connect_timeout 300s;
  proxy_buffering on;
  proxy_buffers 64 32k;
  proxy_busy_buffers_size 64k;
  proxy_max_temp_file_size 0;
  proxy_redirect off;
}

location ~ ^/([\d]+\.[\d]+\.[\d]+[\.\|-][\w]+)/(?<path>.*) {
  proxy_pass http://docservice/$path$is_args$args;
  proxy_http_version 1.1;
}
EOF

nginx -s reload
'

echo "  ✓ OnlyOffice 配置完成"

# 启动 Node-Claude
echo "6. 启动 Node-Claude 容器..."
docker run -d --name node-claude \
  --network office-network \
  -p 8080:8080 -p 8081:8081 \
  -e ONLYOFFICE_URL=http://onlyoffice:80 \
  -e ONLYOFFICE_PUBLIC_URL=http://localhost:9980 \
  -e OFFICE_BRIDGE_INTERNAL_URL=http://node-claude:8081 \
  192.168.10.252:31832/dev/node-claude:latest

echo "  Node-Claude 容器已启动，等待服务就绪..."
sleep 5

# 验证服务
echo "7. 验证服务状态..."
if curl -s http://localhost:8080 > /dev/null; then
  echo "  ✓ FileBrowser 运行正常"
else
  echo "  ✗ FileBrowser 未就绪"
fi

if curl -s http://localhost:8081/health > /dev/null; then
  echo "  ✓ Office Bridge 运行正常"
else
  echo "  ✗ Office Bridge 未就绪"
fi

if curl -s http://localhost:9980/healthcheck 2>/dev/null | grep -q "true"; then
  echo "  ✓ OnlyOffice 运行正常"
else
  echo "  ✗ OnlyOffice 未就绪"
fi

# 创建测试文件
echo "8. 创建测试文件..."
cat > /tmp/test-document.txt << 'TXTEOF'
# 测试文档

这是一个测试文档，用于验证 FileBrowser 和 OnlyOffice 集成。
TXTEOF

docker cp /tmp/test-document.txt node-claude:/home/nodeuser/workspace/README.txt

echo ""
echo "========================================="
echo " 🎉 部署完成！"
echo "========================================="
echo ""
echo "访问地址:"
echo "  📁 FileBrowser:  http://localhost:8080"
echo "     用户名: admin"
echo "     密码: admin"
echo ""
echo "  🔗 Office Bridge: http://localhost:8081"
echo "  📄 OnlyOffice:    http://localhost:9980"
echo ""
echo "使用说明:"
echo "  1. 访问 FileBrowser: http://localhost:8080"
echo "  2. 登录: admin / admin"
echo "  3. 上传 Office 文档 (.docx, .xlsx, .pptx)"
echo "  4. 点击文件旁的 '👁️ 预览' 按钮"
echo "  5. 文档将在 OnlyOffice 中打开"
echo ""
echo "管理命令:"
echo "  查看日志:   docker logs -f node-claude"
echo "  重启服务:   docker restart node-claude onlyoffice"
echo "  停止服务:   docker stop node-claude onlyoffice"
echo "  清理环境:   docker rm -f node-claude onlyoffice"
echo ""
