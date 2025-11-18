#!/bin/bash

# Build Node Development Docker image for linux/amd64 platform

set -e

# Configuration
DOCKER_REGISTRY="192.168.10.252:31832"
IMAGE_NAME="dev/node-claude"
IMAGE_TAG="latest"
DOCKERFILE_PATH="./Dockerfile.node"

# Check for --no-cache parameter
NO_CACHE=""
if [[ "$1" == "--no-cache" ]]; then
    NO_CACHE="--no-cache"
fi

# Nexus registry credentials
NEXUS_USER="admin"
NEXUS_PASSWORD="thinkgs123"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Detect architecture
ARCH=$(uname -m)
if [[ "$ARCH" == "arm64" || "$ARCH" == "aarch64" ]]; then
    print_warn "Detected ARM64 architecture, will build for AMD64 platform"
    export DOCKER_DEFAULT_PLATFORM=linux/amd64
    BUILD_PLATFORM="--platform linux/amd64"
else
    print_info "Detected AMD64 architecture"
    BUILD_PLATFORM=""
fi

# Login to registry
print_info "Logging in to Docker registry..."
echo "${NEXUS_PASSWORD}" | docker login ${DOCKER_REGISTRY} -u ${NEXUS_USER} --password-stdin
if [ $? -eq 0 ]; then
    print_info "Successfully logged in to registry"
else
    print_error "Failed to login to registry"
    exit 1
fi

# Check if Dockerfile exists
if [ ! -f "${DOCKERFILE_PATH}" ]; then
    print_error "Dockerfile not found at ${DOCKERFILE_PATH}"
    exit 1
fi

# Build the Node image
if [ -n "${NO_CACHE}" ]; then
    print_info "Building Node Development image for linux/amd64 with --no-cache..."
else
    print_info "Building Node Development image for linux/amd64..."
fi
print_info "Using Dockerfile: ${DOCKERFILE_PATH}"

# Get the directory containing the Dockerfile
DOCKER_CONTEXT=$(dirname "${DOCKERFILE_PATH}")
if [ "${DOCKER_CONTEXT}" == "." ]; then
    DOCKER_CONTEXT=$(pwd)
fi

# Build the image
docker build ${BUILD_PLATFORM} ${NO_CACHE} \
    -t ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG} \
    -f ${DOCKERFILE_PATH} \
    ${DOCKER_CONTEXT}

if [ $? -eq 0 ]; then
    print_info "Successfully built Node image"
else
    print_error "Failed to build Node image"
    exit 1
fi

# Push the image
print_info "Pushing Node image to registry..."
docker push ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}

if [ $? -eq 0 ]; then
    print_info "Successfully pushed Node image to registry"
    print_info "Image available at: ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}"
else
    print_error "Failed to push Node image"
    exit 1
fi

# Verify the image architecture
print_info "Verifying image architecture..."
docker inspect ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG} --format='Architecture: {{.Architecture}}, OS: {{.Os}}' || true

# Display installed tools versions
print_info "Verifying installed tools..."
docker run --rm ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG} bash -c "
    echo '=== Tool Versions ===' && \
    echo 'Node: $(node --version)' && \
    echo 'npm: $(npm --version)' && \
    echo 'Python3: $(python3 --version)' && \
    echo 'pip3: $(python3 -m pip --version)' && \
    echo 'Claude Code: $(claude-code --version 2>&1 | head -1)' && \
    echo 'Happy: $(happy --version 2>&1 | head -1)' && \
    echo 'im-platform-mcp: $(npm list -g im-platform-mcp 2>&1 | grep im-platform-mcp | head -1)' && \
    echo 'User: $(whoami)' && \
    echo '===================='
" || true

print_info "✅ Node Development image build completed successfully!"
print_info "Image: ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}"
print_info ""
print_info "To test the image locally:"
print_info "  docker run -it --rm ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}"
print_info ""
print_info "To run with environment variable overrides:"
print_info "  docker run -it --rm -e ANTHROPIC_AUTH_TOKEN=your-token ${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}"
