#!/bin/bash

# Test Node Development Docker image

set -e

# Configuration
DOCKER_REGISTRY="192.168.10.252:31832"
IMAGE_NAME="dev/node-claude"
IMAGE_TAG="latest"
FULL_IMAGE="${DOCKER_REGISTRY}/${IMAGE_NAME}:${IMAGE_TAG}"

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

print_success() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_fail() {
    echo -e "${RED}[✗]${NC} $1"
}

TEST_PASSED=0
TEST_FAILED=0

run_test() {
    local test_name="$1"
    local test_command="$2"

    print_info "Testing: $test_name"
    if docker run --rm ${FULL_IMAGE} bash -c "$test_command" > /dev/null 2>&1; then
        print_success "$test_name"
        ((TEST_PASSED++))
    else
        print_fail "$test_name"
        ((TEST_FAILED++))
    fi
}

# Check if image exists
print_info "Checking if image exists: ${FULL_IMAGE}"
if docker image inspect ${FULL_IMAGE} > /dev/null 2>&1; then
    print_success "Image exists"
else
    print_error "Image not found. Please build the image first."
    exit 1
fi

echo ""
print_info "Starting image tests..."
echo ""

# Test 1: Check Node.js
run_test "Node.js installed" "node --version"

# Test 2: Check npm
run_test "npm installed" "npm --version"

# Test 3: Check Claude Code
run_test "Claude Code installed" "which claude-code"

# Test 4: Check Happy CLI
run_test "Happy CLI installed" "which happy"

# Test 5: Check im-platform-mcp
run_test "im-platform-mcp installed" "npm list -g im-platform-mcp"

# Test 6: Check Git
run_test "Git installed" "git --version"

# Test 7: Check environment variables
print_info "Testing: Environment variables"
ENV_CHECK=$(docker run --rm ${FULL_IMAGE} bash -c '
    [[ ! -z "$ANTHROPIC_BASE_URL" ]] && \
    [[ ! -z "$ANTHROPIC_AUTH_TOKEN" ]] && \
    [[ ! -z "$ANTHROPIC_MODEL" ]] && \
    [[ ! -z "$HAPPY_SERVER_URL" ]] && \
    [[ ! -z "$HAPPY_WEBAPP_URL" ]] && \
    echo "OK"
')
if [[ "$ENV_CHECK" == "OK" ]]; then
    print_success "Environment variables"
    ((TEST_PASSED++))
else
    print_fail "Environment variables"
    ((TEST_FAILED++))
fi

# Test 8: Check workspace directory
run_test "Workspace directory exists" "test -d /home/nodeuser/workspace"

# Test 9: Check README file
run_test "README file exists" "test -f /home/nodeuser/README.md"

# Test 10: Check user permissions
run_test "User can write to workspace" "touch /home/nodeuser/workspace/test.txt && rm /home/nodeuser/workspace/test.txt"

# Display detailed information
echo ""
print_info "Detailed Version Information:"
docker run --rm ${FULL_IMAGE} bash -c "
    echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
    echo 'Node.js:'
    node --version
    echo ''
    echo 'npm:'
    npm --version
    echo ''
    echo 'Claude Code:'
    claude-code --version 2>&1 | head -3 || echo 'Version info not available'
    echo ''
    echo 'Happy CLI:'
    happy --version 2>&1 | head -3 || echo 'Version info not available'
    echo ''
    echo 'im-platform-mcp:'
    npm list -g im-platform-mcp 2>&1 | grep im-platform-mcp
    echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
"

# Display environment variables
echo ""
print_info "Environment Variables:"
docker run --rm ${FULL_IMAGE} bash -c "
    echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
    env | grep -E 'ANTHROPIC|HAPPY' | sort
    echo '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━'
"

# Summary
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TEST_FAILED -eq 0 ]]; then
    print_success "All tests passed! (${TEST_PASSED}/${TEST_PASSED})"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    exit 0
else
    print_error "Some tests failed. (Passed: ${TEST_PASSED}, Failed: ${TEST_FAILED})"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    exit 1
fi
