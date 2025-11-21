#!/bin/bash
# OnlyOffice 配置脚本 - 禁用 secure_link 验证

echo "配置 OnlyOffice Document Server..."

# 等待 OnlyOffice 启动
echo "等待 OnlyOffice 服务启动..."
for i in {1..30}; do
  if curl -s http://localhost/healthcheck 2>/dev/null | grep -q "true"; then
    echo "OnlyOffice 服务已启动"
    break
  fi
  sleep 2
done

# 创建禁用 secure_link 的配置
cat > /etc/nginx/includes/ds-docservice-custom.conf << 'EOF'
#welcome page
location = / { return 308 $the_scheme://$the_host$the_prefix/welcome/; }

#script caching protection
location ~ ^(?<cache>\/web-apps\/apps\/(?!api\/documents\/api\.js$).*)$ {
  return 308 $the_scheme://$the_host$the_prefix/9.1.0-$cache_tag$cache;
}

#disable caching for api.js
location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(web-apps\/apps\/api\/documents\/api\.js)$ {
  expires off;
  add_header Cache-Control "no-store, no-cache, must-revalidate";
  gzip_static on;
  alias  /var/www/onlyoffice/documentserver/$2;
}

location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(document_editor_service_worker.js)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  gzip_static on;
  alias  /var/www/onlyoffice/documentserver/sdkjs/common/serviceworker/$2;
}

#suppress logging the unsupported locale error in web-apps
location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(web-apps)(\/.*\.json)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  error_log /dev/null crit;
  gzip_static on;
  alias /var/www/onlyoffice/documentserver/$2$3;
}

#suppress logging the unsupported locale error in plugins
location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(sdkjs-plugins)(\/.*\.json)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  error_log /dev/null crit;
  gzip_static on;
  alias /var/www/onlyoffice/documentserver/$2$3;
}

location ~ ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(web-apps|sdkjs|sdkjs-plugins|fonts|dictionaries)(\/.*)$ {
  add_header Cache-Control "public, max-age=31536000, immutable" always;
  gzip_static on;
  alias /var/www/onlyoffice/documentserver/$2$3;
}

# 禁用 secure_link 验证 - 允许直接访问缓存文件
location ~* ^(\/cache\/files.*)(\/.*) {
  alias /var/lib/onlyoffice/documentserver/App_Data$1;
  add_header Content-Disposition "attachment; filename*=UTF-8''$arg_filename";
}

# Allow "/internal" interface only from 127.0.0.1
location ~* ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(internal)(\/.*)$ {
  allow 127.0.0.1;
  deny all;
  proxy_pass http://docservice/$2$3;
}

# Allow "/info" interface only from 127.0.0.1
location ~* ^(\/[\d]+\.[\d]+\.[\d]+[\.|-][\w]+)?\/(info)(\/.*)$ {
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

location ~ ^/([\d]+\.[\d]+\.[\d]+[\.|-][\w]+)/(?<path>.*)$ {
  proxy_pass http://docservice/$path$is_args$args;
  proxy_http_version 1.1;
}
EOF

# 备份原配置并替换
if [ -f /etc/nginx/includes/ds-docservice.conf ]; then
  cp /etc/nginx/includes/ds-docservice.conf /etc/nginx/includes/ds-docservice.conf.bak
fi
cp /etc/nginx/includes/ds-docservice-custom.conf /etc/nginx/includes/ds-docservice.conf

# 重新加载 Nginx
echo "重新加载 Nginx 配置..."
nginx -s reload

echo "✓ OnlyOffice 配置完成"
echo "  - 已禁用 secure_link 验证"
echo "  - 缓存文件可直接访问"
