#!/bin/bash
# Quick test script for Happy container

set -e

CONTAINER_NAME="happy-test-$(date +%s)"
IMAGE="192.168.10.252:31832/dev/node-claude:latest"

echo "=========================================="
echo "Testing Happy Container"
echo "=========================================="
echo ""

# Build image
echo "Step 1: Building image..."
docker build -f Dockerfile.node -t $IMAGE .
echo "✓ Build complete"
echo ""

# Start container with persistent volumes
echo "Step 2: Starting container..."
docker run -d \
  --name $CONTAINER_NAME \
  -v happy-test-data:/root/.happy \
  -v claude-test-sessions:/root/.claude \
  $IMAGE

echo "✓ Container started: $CONTAINER_NAME"
echo ""

# Wait for container to be ready
echo "Step 3: Waiting for container initialization..."
sleep 5

# Check logs
echo "Container logs:"
echo "---"
docker logs $CONTAINER_NAME
echo "---"
echo ""

# Test authentication needed
echo "Step 4: Testing authentication prompt..."
docker logs $CONTAINER_NAME | grep -q "No credentials found" && echo "✓ First time setup detected" || echo "⚠ Unexpected state"
echo ""

echo "=========================================="
echo "Manual Test Steps:"
echo "=========================================="
echo ""
echo "1. Authenticate:"
echo "   docker exec -it $CONTAINER_NAME happy auth login"
echo ""
echo "2. Start a conversation:"
echo "   docker exec -it $CONTAINER_NAME happy"
echo "   # Ask: 'create a test file hello.txt'"
echo ""
echo "3. List sessions:"
echo "   docker exec $CONTAINER_NAME list-sessions.sh"
echo ""
echo "4. Test session resume after restart:"
echo "   docker restart $CONTAINER_NAME"
echo "   docker exec -it $CONTAINER_NAME happy --resume"
echo "   # Ask: 'what did we create before?'"
echo ""
echo "5. Cleanup when done:"
echo "   docker stop $CONTAINER_NAME"
echo "   docker rm $CONTAINER_NAME"
echo "   docker volume rm happy-test-data claude-test-sessions"
echo ""
echo "Container name: $CONTAINER_NAME"
echo "=========================================="
