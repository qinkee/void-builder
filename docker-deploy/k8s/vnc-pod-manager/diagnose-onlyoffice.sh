#!/bin/bash
# OnlyOffice Ingress 快速诊断脚本

set -e

echo "======================================"
echo "OnlyOffice Ingress 部署诊断"
echo "======================================"
echo ""

# 设置 kubeconfig
export KUBECONFIG=~/.kube/config-k8s-remote

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 1. 检查 Ingress 状态
echo "1️⃣  检查 Ingress 状态..."
if kubectl get ingress onlyoffice-ingress -n vnc-system &>/dev/null; then
    kubectl get ingress onlyoffice-ingress -n vnc-system
    echo -e "${GREEN}✓ Ingress 已创建${NC}"
else
    echo -e "${RED}✗ Ingress 不存在${NC}"
    exit 1
fi
echo ""

# 2. 检查 DNS 解析
echo "2️⃣  检查 DNS 解析..."
if nslookup onlyoffice.vnc.service.thinkgs.cn &>/dev/null; then
    echo -e "${GREEN}✓ DNS 解析正常${NC}"
    nslookup onlyoffice.vnc.service.thinkgs.cn | grep "Address:" | tail -1
else
    echo -e "${RED}✗ DNS 解析失败${NC}"
fi
echo ""

# 3. 检查 OnlyOffice Pod 状态
echo "3️⃣  检查 OnlyOffice Pod 状态..."
POD_STATUS=$(kubectl get pods -n vnc-system -l app=onlyoffice -o jsonpath='{.items[0].status.phase}' 2>/dev/null || echo "NotFound")
if [ "$POD_STATUS" = "Running" ]; then
    echo -e "${GREEN}✓ OnlyOffice Pod 运行中${NC}"
    kubectl get pods -n vnc-system -l app=onlyoffice
elif [ "$POD_STATUS" = "NotFound" ]; then
    echo -e "${RED}✗ OnlyOffice Pod 不存在${NC}"
    echo "   请检查 OnlyOffice Deployment 是否已部署"
else
    echo -e "${YELLOW}⚠ OnlyOffice Pod 状态: $POD_STATUS${NC}"
    kubectl get pods -n vnc-system -l app=onlyoffice
fi
echo ""

# 4. 检查 Service 端点
echo "4️⃣  检查 Service 端点..."
ENDPOINTS=$(kubectl get endpoints onlyoffice -n vnc-system -o jsonpath='{.subsets[0].addresses[0].ip}' 2>/dev/null || echo "")
if [ -n "$ENDPOINTS" ]; then
    echo -e "${GREEN}✓ Service 有可用端点${NC}"
    kubectl get endpoints onlyoffice -n vnc-system
else
    echo -e "${RED}✗ Service 无可用端点${NC}"
    echo "   OnlyOffice Pod 可能未就绪"
fi
echo ""

# 5. 测试 HTTP 访问
echo "5️⃣  测试 HTTP 访问..."
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://onlyoffice.vnc.service.thinkgs.cn/ 2>/dev/null || echo "000")
if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "302" ]; then
    echo -e "${GREEN}✓ HTTP 访问正常 (状态码: $HTTP_CODE)${NC}"
elif [ "$HTTP_CODE" = "404" ]; then
    echo -e "${YELLOW}⚠ HTTP 返回 404${NC}"
    echo "   OnlyOffice 可能还在启动中，请等待 3-5 分钟"
elif [ "$HTTP_CODE" = "502" ] || [ "$HTTP_CODE" = "503" ]; then
    echo -e "${RED}✗ HTTP 返回 $HTTP_CODE (后端服务不可用)${NC}"
    echo "   检查 OnlyOffice Pod 是否健康"
else
    echo -e "${RED}✗ HTTP 访问失败 (状态码: $HTTP_CODE)${NC}"
fi
echo ""

# 6. 测试 OnlyOffice API
echo "6️⃣  测试 OnlyOffice API JS..."
API_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://onlyoffice.vnc.service.thinkgs.cn/web-apps/apps/api/documents/api.js 2>/dev/null || echo "000")
if [ "$API_CODE" = "200" ]; then
    echo -e "${GREEN}✓ OnlyOffice API 可访问${NC}"
else
    echo -e "${YELLOW}⚠ OnlyOffice API 不可访问 (状态码: $API_CODE)${NC}"
fi
echo ""

# 7. 检查后端配置
echo "7️⃣  检查后端配置..."
ONLYOFFICE_URL=$(kubectl get configmap vnc-manager-config -n vnc-system -o jsonpath='{.data.ONLYOFFICE_PUBLIC_URL}' 2>/dev/null || echo "")
if [ "$ONLYOFFICE_URL" = "http://onlyoffice.vnc.service.thinkgs.cn" ]; then
    echo -e "${GREEN}✓ ConfigMap 配置正确${NC}"
    echo "   ONLYOFFICE_PUBLIC_URL=$ONLYOFFICE_URL"
else
    echo -e "${RED}✗ ConfigMap 配置不正确${NC}"
    echo "   当前值: $ONLYOFFICE_URL"
    echo "   期望值: http://onlyoffice.vnc.service.thinkgs.cn"
fi
echo ""

# 总结
echo "======================================"
echo "诊断总结"
echo "======================================"
echo ""

if [ "$POD_STATUS" = "Running" ] && [ -n "$ENDPOINTS" ] && [ "$HTTP_CODE" = "200" -o "$HTTP_CODE" = "302" ]; then
    echo -e "${GREEN}✓ 所有检查通过！OnlyOffice Ingress 部署成功${NC}"
    echo ""
    echo "下一步："
    echo "  1. 启动 happy 应用测试 Office 文件预览"
    echo "  2. 考虑配置 HTTPS（参考 INGRESS_DEPLOYMENT_GUIDE.md）"
elif [ "$HTTP_CODE" = "404" ]; then
    echo -e "${YELLOW}⚠ OnlyOffice 服务可能还在启动中${NC}"
    echo ""
    echo "建议操作："
    echo "  1. 等待 3-5 分钟后重新运行此脚本"
    echo "  2. 检查 Pod 日志："
    echo "     kubectl logs -n vnc-system -l app=onlyoffice --tail=50"
else
    echo -e "${RED}✗ 发现问题，需要进一步排查${NC}"
    echo ""
    echo "建议操作："
    echo "  1. 检查 OnlyOffice Pod 日志："
    echo "     kubectl logs -n vnc-system -l app=onlyoffice --tail=100"
    echo "  2. 查看 Pod 详情："
    echo "     kubectl describe pod -n vnc-system -l app=onlyoffice"
    echo "  3. 参考完整文档："
    echo "     cat INGRESS_DEPLOYMENT_GUIDE.md"
fi
echo ""
