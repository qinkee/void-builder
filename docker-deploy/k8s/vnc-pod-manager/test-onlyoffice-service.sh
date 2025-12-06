#!/bin/bash
# 测试 OnlyOffice 服务是否正常（在集群内测试）

export KUBECONFIG=~/.kube/config-k8s-remote

echo "创建临时测试 Pod..."
kubectl run test-onlyoffice --image=curlimages/curl --rm -i --restart=Never -n vnc-system -- sh -c '
echo "====== 测试 OnlyOffice Service ======";
echo "1. 测试 Service DNS 解析:";
nslookup onlyoffice.vnc-system.svc.cluster.local || echo "DNS 解析失败";
echo "";
echo "2. 测试 Service 端口 9980:";
curl -I http://onlyoffice.vnc-system.svc.cluster.local:9980/ 2>&1 | head -20;
echo "";
echo "3. 测试容器直接端口 80:";
curl -I http://onlyoffice.vnc-system.svc.cluster.local:80/ 2>&1 | head -20;
echo "";
echo "4. 测试 OnlyOffice API:";
curl -I http://onlyoffice.vnc-system.svc.cluster.local:9980/web-apps/apps/api/documents/api.js 2>&1 | head -10;
'
