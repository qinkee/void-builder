#!/bin/bash

# OnlyOffice和API部署脚本
# 用法: ./deploy.sh [onlyoffice|api|all]

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 脚本目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
K8S_DIR="${SCRIPT_DIR}/k8s"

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

# 检查kubectl连接
check_kubectl() {
    log_info "检查kubectl连接..."
    if ! kubectl cluster-info &> /dev/null; then
        log_error "无法连接到Kubernetes集群，请检查kubectl配置"
        exit 1
    fi
    log_info "Kubernetes集群连接正常"
}

# 部署OnlyOffice
deploy_onlyoffice() {
    log_info "开始部署OnlyOffice..."

    # 应用部署配置
    kubectl apply -f "${K8S_DIR}/onlyoffice-deployment.yaml"

    log_info "等待OnlyOffice Pod就绪..."
    kubectl wait --for=condition=ready pod -l app=onlyoffice -n vnc-system --timeout=300s || {
        log_warn "OnlyOffice Pod未在5分钟内就绪，请手动检查状态"
        kubectl get pods -n vnc-system -l app=onlyoffice
    }

    log_info "OnlyOffice部署完成"
    log_info "ClusterIP Service: onlyoffice.vnc-system.svc.cluster.local:9980"
    log_info "NodePort Service: <NodeIP>:30980"
}

# 更新ConfigMap和Secret
update_config() {
    log_info "更新ConfigMap和Secret..."

    kubectl apply -f "${K8S_DIR}/configmap.yaml"
    kubectl apply -f "${K8S_DIR}/secret.yaml"

    log_info "配置更新完成"
}

# 重新构建API镜像
build_api() {
    log_info "开始构建API Docker镜像..."

    cd "${SCRIPT_DIR}"

    # 检查Dockerfile是否存在
    if [ ! -f "Dockerfile" ]; then
        log_error "Dockerfile不存在"
        exit 1
    fi

    # 构建镜像
    IMAGE_NAME="192.168.10.252:31832/vnc/manager-api:latest"
    docker build -t "${IMAGE_NAME}" .

    log_info "推送镜像到仓库..."
    docker push "${IMAGE_NAME}"

    log_info "API镜像构建和推送完成"
}

# 部署API
deploy_api() {
    log_info "开始部署API服务..."

    # 更新配置
    update_config

    # 重启API Deployment以应用新配置
    kubectl rollout restart deployment/vnc-manager-api -n vnc-system

    log_info "等待API Pod就绪..."
    kubectl rollout status deployment/vnc-manager-api -n vnc-system --timeout=180s

    log_info "API服务部署完成"
}

# 验证部署状态
verify_deployment() {
    log_info "验证部署状态..."

    echo ""
    log_info "=== OnlyOffice状态 ==="
    kubectl get pods -n vnc-system -l app=onlyoffice
    kubectl get svc -n vnc-system -l app=onlyoffice

    echo ""
    log_info "=== API状态 ==="
    kubectl get pods -n vnc-system -l app=vnc-manager-api
    kubectl get svc -n vnc-system -l app=vnc-manager-api

    echo ""
    log_info "=== 检查API日志 ==="
    kubectl logs -n vnc-system -l app=vnc-manager-api --tail=20 | grep -i "onlyoffice\|file" || true

    echo ""
    log_info "部署验证完成"
}

# 主函数
main() {
    local action="${1:-all}"

    log_info "开始部署流程: ${action}"

    # 检查kubectl连接
    check_kubectl

    case "$action" in
        onlyoffice)
            deploy_onlyoffice
            verify_deployment
            ;;
        api)
            build_api
            deploy_api
            verify_deployment
            ;;
        all)
            deploy_onlyoffice
            sleep 10  # 等待OnlyOffice启动
            build_api
            deploy_api
            verify_deployment
            ;;
        verify)
            verify_deployment
            ;;
        *)
            log_error "未知操作: $action"
            echo "用法: $0 [onlyoffice|api|all|verify]"
            exit 1
            ;;
    esac

    log_info "所有操作完成!"
}

# 执行主函数
main "$@"
