#!/bin/bash

# API 切换脚本
# 用法: ./switch-api.sh [moonshot|aicodemirror]

set -e

API_TYPE=${1:-moonshot}

echo "切换到 $API_TYPE API..."

case $API_TYPE in
    "moonshot")
        echo "配置 Moonshot API..."
        kubectl patch configmap vnc-pod-config -n vnc-pods --patch='
        data:
          ANTHROPIC_BASE_URL: "https://api.moonshot.cn/anthropic"
          ANTHROPIC_MODEL: "kimi-k2-thinking-turbo"
          ANTHROPIC_SMALL_FAST_MODEL: "kimi-k2-thinking-turbo"
          ANTHROPIC_DEFAULT_OPUS_MODEL: "kimi-k2-thinking-turbo"
          ANTHROPIC_DEFAULT_SONNET_MODEL: "kimi-k2-thinking-turbo"
          ANTHROPIC_DEFAULT_HAIKU_MODEL: "kimi-k2-thinking-turbo"
          CLAUDE_CODE_SUBAGENT_MODEL: "kimi-k2-thinking-turbo"
        '
        
        kubectl patch secret vnc-pod-secret -n vnc-pods --patch='
        stringData:
          ANTHROPIC_API_KEY: "sk-MOZtXwGuuNrE6Wm4QwYjYQouKDWlK58STjzBG5hP0FsdRVmn"
          ANTHROPIC_AUTH_TOKEN: "sk-MOZtXwGuuNrE6Wm4QwYjYQouKDWlK58STjzBG5hP0FsdRVmn"
        '
        ;;
        
    "aicodemirror")
        echo "配置 AI Code Mirror API..."
        kubectl patch configmap vnc-pod-config -n vnc-pods --patch='
        data:
          ANTHROPIC_BASE_URL: "https://api.aicodemirror.com/api/claudecode"
          ANTHROPIC_MODEL: "claude-sonnet-4"
          ANTHROPIC_SMALL_FAST_MODEL: "claude-haiku-4"
        '
        
        kubectl patch secret vnc-pod-secret -n vnc-pods --patch='
        stringData:
          ANTHROPIC_API_KEY: "sk-ant-api03-qv0nh5QKrzaeJZe2eV5jiTtXqMlZpW0h_2ufgvC-Yg5fzzc4edhRSWhijsaS6XKs5EpL-67jRYZJ5AJ4qngxow"
          ANTHROPIC_AUTH_TOKEN: "sk-ant-api03-qv0nh5QKrzaeJZe2eV5jiTtXqMlZpW0h_2ufgvC-Yg5fzzc4edhRSWhijsaS6XKs5EpL-67jRYZJ5AJ4qngxow"
        '
        ;;
        
    *)
        echo "错误: 不支持的API类型 '$API_TYPE'"
        echo "支持的类型: moonshot, aicodemirror"
        exit 1
        ;;
esac

echo "✓ 配置已更新"
echo ""
echo "重启 vnc-1 pod 以应用新配置:"
echo "kubectl delete pod vnc-1 -n vnc-pods"
echo ""
echo "或者手动重启容器内的 Happy 守护进程:"
echo "kubectl exec -it vnc-1 -n vnc-pods -- happy daemon stop"
echo "kubectl exec -it vnc-1 -n vnc-pods -- happy daemon start"
