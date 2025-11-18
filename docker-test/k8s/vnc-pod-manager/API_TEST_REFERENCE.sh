#!/bin/bash
API="https://api.vnc.service.thinkgs.cn/api/v1"
AUTH="Authorization: Bearer sk-MwbPbOadbUvf7bJo56BbD1C4Ee05462dBd6139E74a68Db88"

echo "=== 测试1: 列出/home/void目录 ==="
curl "${API}/pods/vnc-166/files?path=/home/void" -H "${AUTH}" 2>&1 | grep -v "%"
echo -e "\n"

echo "=== 测试2: 列出/tmp目录 ==="
curl "${API}/pods/vnc-166/files?path=/tmp" -H "${AUTH}" 2>&1 | grep -v "%"
echo -e "\n"

echo "=== 测试3: 上传文件 ==="
echo "Test content for file operations" > /tmp/test-file.txt
curl -X POST "${API}/pods/vnc-166/files/upload" \
  -H "${AUTH}" \
  -F "file=@/tmp/test-file.txt" \
  -F "dest_path=/home/void/test-file.txt" 2>&1 | grep -v "%"
echo -e "\n"

echo "=== 测试4: 确认文件已上传 ==="
curl "${API}/pods/vnc-166/files?path=/home/void" -H "${AUTH}" 2>&1 | grep -v "%" | head -20
echo -e "\n"

echo "=== 测试5: 下载文件 ==="
curl "${API}/pods/vnc-166/files/download?file_path=/home/void/test-file.txt" -H "${AUTH}" 2>&1 | grep -v "%"
echo -e "\n"

echo "=== 测试6: OnlyOffice预览配置 ==="
curl "${API}/office/preview-config?pod_name=vnc-166&file_path=/home/void/test-file.txt&readonly=false" -H "${AUTH}" 2>&1 | grep -v "%" | head -30
echo ""
