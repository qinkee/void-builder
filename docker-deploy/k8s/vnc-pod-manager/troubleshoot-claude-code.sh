#!/bin/bash

# Claude Code 智能体任务排查脚本
# 用于排查 vnc-1 pod 中 Claude Code 执行报错问题

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# 日志函数
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_debug() {
    echo -e "${BLUE}[DEBUG]${NC} $1"
}

# 检查 kubectl 配置
check_kubectl() {
    log_info "检查 kubectl 连接..."
    
    if ! kubectl cluster-info &> /dev/null; then
        log_error "无法连接到 Kubernetes 集群"
        log_info "请先配置 kubeconfig："
        echo "export KUBECONFIG=~/.kube/config-remote"
        echo "或者运行: ./configure-k8s.sh"
        exit 1
    fi
    
    log_info "✓ Kubernetes 集群连接正常"
    kubectl cluster-info
}

# 查找 vnc-1 pod
find_vnc_pod() {
    log_info "查找 vnc-1 pod..."
    
    # 尝试在 vnc-system 命名空间查找
    VNC_POD=$(kubectl get pods -n vnc-system -l app=vnc-pod-manager --no-headers 2>/dev/null | grep vnc-1 | awk '{print $1}' | head -1)
    
    if [ -z "$VNC_POD" ]; then
        # 尝试在默认命名空间查找
        VNC_POD=$(kubectl get pods --all-namespaces --no-headers 2>/dev/null | grep vnc-1 | awk '{print $1}' | head -1)
        NAMESPACE=$(kubectl get pods --all-namespaces --no-headers 2>/dev/null | grep vnc-1 | awk '{print $1}' | head -1)
    else
        NAMESPACE="vnc-system"
    fi
    
    if [ -z "$VNC_POD" ]; then
        log_error "未找到 vnc-1 pod"
        log_info "当前所有 pods："
        kubectl get pods --all-namespaces | grep vnc
        exit 1
    fi
    
    log_info "✓ 找到 vnc-1 pod: $VNC_POD (namespace: $NAMESPACE)"
}

# 检查 pod 状态
check_pod_status() {
    log_info "检查 pod 状态..."
    
    kubectl get pod $VNC_POD -n $NAMESPACE -o wide
    
    # 检查 pod 是否运行中
    POD_STATUS=$(kubectl get pod $VNC_POD -n $NAMESPACE -o jsonpath='{.status.phase}')
    if [ "$POD_STATUS" != "Running" ]; then
        log_warn "Pod 状态不是 Running: $POD_STATUS"
        log_info "Pod 事件："
        kubectl describe pod $VNC_POD -n $NAMESPACE | tail -20
    fi
}

# 检查 Happy CLI 配置
check_happy_config() {
    log_info "检查 Happy CLI 配置..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== Happy CLI 状态 ==='
        which happy || echo 'Happy CLI 未安装'
        
        echo -e '\n=== Happy 配置目录 ==='
        ls -la ~/.happy/ 2>/dev/null || echo '~/.happy/ 不存在'
        
        echo -e '\n=== Happy 访问密钥 ==='
        if [ -f ~/.happy/access.key ]; then
            echo '✓ access.key 存在'
            ls -la ~/.happy/access.key
        else
            echo '✗ access.key 不存在'
        fi
        
        echo -e '\n=== Happy 设置文件 ==='
        if [ -f ~/.happy/settings.json ]; then
            echo '✓ settings.json 存在'
            cat ~/.happy/settings.json
        else
            echo '✗ settings.json 不存在'
        fi
        
        echo -e '\n=== Happy 守护进程状态 ==='
        happy daemon status 2>/dev/null || echo '守护进程未运行'
    "
}

# 检查环境变量
check_env_vars() {
    log_info "检查环境变量..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== Claude/Anthropic 相关环境变量 ==='
        env | grep -E '(ANTHROPIC|CLAUDE|HAPPY)' | sort
        
        echo -e '\n=== 网络连接测试 ==='
        curl -s -o /dev/null -w 'API连接测试: %{http_code}\n' https://api.anthropic.com/v1/messages || echo 'API 连接失败'
        
        echo -e '\n=== DNS 解析测试 ==='
        nslookup api.anthropic.com || echo 'DNS 解析失败'
    "
}

# 检查 Claude 会话
check_claude_sessions() {
    log_info "检查 Claude 会话..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== Claude 会话目录 ==='
        ls -la ~/.claude/ 2>/dev/null || echo '~/.claude/ 不存在'
        
        if [ -d ~/.claude ]; then
            echo -e '\n=== 最近的会话 ==='
            find ~/.claude -name '*.json' -type f -exec ls -lt {} + | head -5
            
            echo -e '\n=== 会话错误日志 ==='
            find ~/.claude -name '*.log' -type f -exec tail -10 {} + 2>/dev/null || echo '无错误日志'
        fi
    "
}

# 检查系统资源
check_system_resources() {
    log_info "检查系统资源..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== 系统资源 ==='
        echo 'CPU 和内存:'
        top -bn1 | head -5
        
        echo -e '\n磁盘空间:'
        df -h
        
        echo -e '\n=== 进程状态 ==='
        ps aux | grep -E '(happy|claude|anthropic)' | grep -v grep || echo '无相关进程'
    "
}

# 尝试运行 Claude Code
test_claude_code() {
    log_info "测试 Claude Code 执行..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== 测试 Happy CLI ==='
        
        # 测试基本命令
        echo '1. 测试 happy 版本:'
        happy --version 2>/dev/null || echo 'happy --version 失败'
        
        echo -e '\n2. 测试守护进程:'
        happy daemon status 2>/dev/null || {
            echo '守护进程未运行，尝试启动...'
            happy daemon start 2>/dev/null || echo '启动守护进程失败'
        }
        
        echo -e '\n3. 测试认证状态:'
        happy auth status 2>/dev/null || echo '认证检查失败'
        
        echo -e '\n4. 查看最近日志:'
        if [ -d ~/.happy/logs ]; then
            find ~/.happy/logs -name '*.log' -type f -exec tail -5 {} +
        else
            echo '无日志文件'
        fi
    "
}

# 收集错误日志
collect_error_logs() {
    log_info "收集错误日志..."
    
    kubectl exec -it $VNC_POD -n $NAMESPACE -- bash -c "
        echo '=== 系统日志 ==='
        dmesg | tail -10 2>/dev/null || echo '无系统日志权限'
        
        echo -e '\n=== 容器日志 ==='
        if [ -f /var/log/daemon-monitor.log ]; then
            echo 'Daemon 监控日志:'
            tail -20 /var/log/daemon-monitor.log
        fi
        
        echo -e '\n=== Happy 错误日志 ==='
        if [ -d ~/.happy/logs ]; then
            find ~/.happy/logs -name '*error*' -o -name '*fail*' -type f -exec cat {} +
        fi
    "
}

# 提供修复建议
provide_fix_suggestions() {
    log_info "修复建议..."
    
    echo -e "${YELLOW}常见问题和解决方案:${NC}"
    echo "1. 认证问题:"
    echo "   kubectl exec -it $VNC_POD -n $NAMESPACE -- happy auth login"
    echo ""
    echo "2. 守护进程问题:"
    echo "   kubectl exec -it $VNC_POD -n $NAMESPACE -- happy daemon restart"
    echo ""
    echo "3. 网络问题:"
    echo "   检查防火墙和代理设置"
    echo ""
    echo "4. 环境变量问题:"
    echo "   检查 ANTHROPIC_API_KEY, HAPPY_SERVER_URL 等配置"
    echo ""
    echo "5. 进入容器进行交互式排查:"
    echo "   kubectl exec -it $VNC_POD -n $NAMESPACE -- bash"
}

# 主函数
main() {
    log_info "开始 Claude Code 智能体任务排查..."
    echo "========================================"
    
    check_kubectl
    find_vnc_pod
    check_pod_status
    check_happy_config
    check_env_vars
    check_claude_sessions
    check_system_resources
    test_claude_code
    collect_error_logs
    provide_fix_suggestions
    
    echo "========================================"
    log_info "排查完成！"
    
    echo -e "\n${GREEN}下一步操作:${NC}"
    echo "1. 进入容器: kubectl exec -it $VNC_POD -n $NAMESPACE -- bash"
    echo "2. 查看完整日志: kubectl logs $VNC_POD -n $NAMESPACE"
    echo "3. 重启 pod: kubectl delete pod $VNC_POD -n $NAMESPACE"
}

# 运行主函数
main "$@"
