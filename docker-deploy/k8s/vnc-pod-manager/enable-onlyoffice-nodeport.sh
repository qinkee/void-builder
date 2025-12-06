#!/bin/bash
# OnlyOffice NodePort 配置脚本
# 在 192.168.10.180 服务器上执行

set -e

echo "=== OnlyOffice NodePort 配置 ==="
echo ""

# 1. 检查当前 Service 状态
echo "1. 检查当前 OnlyOffice Services..."
kubectl get svc -n vnc-system | grep onlyoffice
echo ""

# 2. 检查 NodePort Service 是否存在
if kubectl get svc onlyoffice-nodeport -n vnc-system &> /dev/null; then
    echo "✅ NodePort Service 已存在"
    kubectl get svc onlyoffice-nodeport -n vnc-system
else
    echo "⚠️  NodePort Service 不存在，正在创建..."
    # 应用 NodePort Service 配置
    kubectl apply -f - <<'EOF'
apiVersion: v1
kind: Service
metadata:
  name: onlyoffice-nodeport
  namespace: vnc-system
  labels:
    app: onlyoffice
spec:
  type: NodePort
  ports:
  - name: http
    port: 80
    targetPort: 80
    nodePort: 30980
    protocol: TCP
  selector:
    app: onlyoffice
EOF
    echo "✅ NodePort Service 已创建"
fi
echo ""

# 3. 测试 NodePort 访问
echo "3. 测试 NodePort 访问..."
echo "   测试本地访问:"
curl -I http://127.0.0.1:30980/ 2>&1 | head -5
echo ""

echo "   测试 node-181 访问:"
curl -I http://192.168.10.181:30980/ 2>&1 | head -5
echo ""

# 4. 测试 API JS 文件
echo "4. 测试 OnlyOffice API JS 文件..."
curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js 2>&1 | head -5
echo ""

# 5. 更新后端 ConfigMap
echo "5. 更新后端 ConfigMap 使用 NodePort URL..."
kubectl patch configmap vnc-manager-config -n vnc-system --type merge -p '{
  "data": {
    "ONLYOFFICE_PUBLIC_URL": "http://192.168.10.181:30980"
  }
}'
echo "✅ ConfigMap 已更新"
echo ""

# 6. 重启 API 使配置生效
echo "6. 重启 vnc-manager-api..."
kubectl rollout restart deployment vnc-manager-api -n vnc-system
echo "✅ API 正在重启..."
echo ""

# 7. 等待 API 就绪
echo "7. 等待 API 就绪..."
kubectl rollout status deployment vnc-manager-api -n vnc-system --timeout=120s
echo ""

# 8. 最终验证
echo "=== 配置完成 ==="
echo ""
echo "✅ OnlyOffice NodePort 配置成功！"
echo ""
echo "访问地址:"
echo "  - 内网: http://192.168.10.181:30980"
echo "  - 外网: http://vnc.service.thinkgs.cn:30980 (需要开放防火墙端口 30980)"
echo ""
echo "测试 API JS 文件:"
echo "  curl -I http://192.168.10.181:30980/web-apps/apps/api/documents/api.js"
echo ""
echo "在 happy 应用中测试:"
echo "  cd /Users/david/ThinkgsProjects/shadan/happy"
echo "  yarn web"
echo "  双击任意 Office 文件"
echo ""
echo "如果外网访问失败，需要在 NPM 中配置:"
echo "  Domain: onlyoffice.vnc.service.thinkgs.cn"
echo "  Forward to: 192.168.10.181:30980"
echo ""
