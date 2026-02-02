#!/bin/bash

# VNC Pod Manager - 端口暴露功能部署脚本
# 用途: 重启 API 服务以应用新的代码更改

set -e

echo "========================================="
echo "VNC Pod Manager - 端口暴露功能部署"
echo "========================================="
echo ""

# 检查 kubectl 是否可用
if ! command -v kubectl &> /dev/null; then
    echo "错误: kubectl 未安装或不在 PATH 中"
    exit 1
fi

# 检查集群连接
echo "1. 检查集群连接..."
if ! kubectl cluster-info &> /dev/null; then
    echo "错误: 无法连接到 Kubernetes 集群"
    exit 1
fi
echo "✓ 集群连接正常"
echo ""

# 检查命名空间
echo "2. 检查命名空间..."
if ! kubectl get namespace vnc-system &> /dev/null; then
    echo "错误: vnc-system 命名空间不存在"
    exit 1
fi
if ! kubectl get namespace vnc-pods &> /dev/null; then
    echo "错误: vnc-pods 命名空间不存在"
    exit 1
fi
echo "✓ 命名空间存在"
echo ""

# 应用测试 Ingress（可选）
echo "3. 是否部署测试 Ingress? (y/n)"
read -r deploy_test
if [ "$deploy_test" = "y" ]; then
    echo "部署测试 Ingress..."
    kubectl apply -f test-subdomain-ingress.yaml
    echo "✓ 测试 Ingress 已部署"
    echo ""
    echo "测试访问: https://test.vnc.shadanai.com"
    echo "如果返回 Nginx 欢迎页面，说明 NPM 配置正确"
    echo ""
fi

# 重启 API 服务
echo "4. 重启 API 服务以应用新代码..."
kubectl rollout restart deployment/vnc-manager-api -n vnc-system

echo "等待 API 服务重启..."
kubectl rollout status deployment/vnc-manager-api -n vnc-system --timeout=120s

echo "✓ API 服务重启完成"
echo ""

# 检查 API 服务状态
echo "5. 检查 API 服务状态..."
kubectl get pods -n vnc-system -l app=vnc-manager-api
echo ""

# 查看最新日志
echo "6. 查看 API 服务日志（最后 20 行）..."
POD_NAME=$(kubectl get pods -n vnc-system -l app=vnc-manager-api -o jsonpath='{.items[0].metadata.name}')
kubectl logs -n vnc-system "$POD_NAME" --tail=20
echo ""

echo "========================================="
echo "部署完成！"
echo "========================================="
echo ""
echo "下一步:"
echo "1. 测试创建新的 Pod，验证端口暴露功能"
echo "2. 在 VNC 中启动服务，测试端口子域名访问"
echo "3. 查看 PORT-EXPOSURE-GUIDE.md 了解详细使用方法"
echo ""
echo "测试命令:"
echo "  curl -X POST http://api.vnc.service.thinkgs.cn/api/v1/pods \\"
echo "    -H 'Authorization: Bearer <your-token>' \\"
echo "    -H 'Content-Type: application/json'"
echo ""
