#!/bin/bash
# Don't use set -e: daemon start failures should not crash the container
set +e

HAPPY_HOME="${HAPPY_HOME_DIR:-$HOME/.happy}"
ACCESS_KEY_FILE="$HAPPY_HOME/access.key"
SETTINGS_FILE="$HAPPY_HOME/settings.json"

# Create workspace directory if it doesn't exist
mkdir -p "$HOME/workspace"

mkdir -p "$HAPPY_HOME/logs"

# Setup chat archive symlinks (requires IM_API_URL environment variable)
if [ -n "$IM_API_URL" ]; then
    echo "Setting up chat archive symlinks..."
    /usr/local/bin/setup-chat-symlinks.sh || echo "⚠️  Failed to setup chat symlinks (non-fatal)"
fi

# Initialize credentials from environment if provided
if [ -n "$HAPPY_AUTH_TOKEN" ] && [ -n "$HAPPY_AUTH_PUBLIC_KEY" ] && [ -n "$HAPPY_AUTH_MACHINE_KEY" ]; then
    echo "Initializing Happy credentials from environment variables..."
    cat > "$ACCESS_KEY_FILE" <<EOF
{
  "encryption": {
    "publicKey": "$HAPPY_AUTH_PUBLIC_KEY",
    "machineKey": "$HAPPY_AUTH_MACHINE_KEY"
  },
  "token": "$HAPPY_AUTH_TOKEN"
}
EOF
    chmod 600 "$ACCESS_KEY_FILE"
    echo "✓ Credentials initialized from environment"
fi

# Initialize settings with machineId if provided
if [ -n "$HAPPY_MACHINE_ID" ]; then
    cat > "$SETTINGS_FILE" <<EOF
{
  "onboardingCompleted": true,
  "machineId": "$HAPPY_MACHINE_ID",
  "machineIdConfirmedByServer": true
}
EOF
    echo "✓ Machine ID set: $HAPPY_MACHINE_ID"
fi

# Check credentials status
if [ -f "$ACCESS_KEY_FILE" ]; then
    echo "=========================================="
    echo "Found existing credentials"
    echo "=========================================="
    echo "  Location: $ACCESS_KEY_FILE"
    echo "  Container will use saved identity"
    echo ""

    # Always start daemon when credentials exist
    echo "Starting Happy daemon..."

    # Stop any existing daemon first
    happy daemon stop 2>/dev/null || true
    sleep 1

    # Start daemon
    happy daemon start

    # Wait for daemon to be ready (with timeout)
    DAEMON_READY=0
    for i in {1..30}; do
        if happy daemon status > /dev/null 2>&1; then
            DAEMON_READY=1
            echo "✓ Happy daemon started successfully"
            break
        fi
        sleep 1
    done

    if [ $DAEMON_READY -eq 0 ]; then
        echo "⚠ Warning: Daemon did not start within 30 seconds"
        echo "  Check logs: happy daemon logs"
    fi

    echo ""
    echo "=========================================="
    echo "Container ready!"
    echo "=========================================="
    echo "  Status:   Online"
    echo "  Daemon:   Running"
    echo "  Data:     $HAPPY_HOME"
    echo "  Sessions: $HOME/.claude"
    echo ""
    echo "Commands:"
    echo "  happy                      # Start interactive session"
    echo "  happy --resume             # Resume last session"
    echo "  list-sessions.sh           # List all sessions"
    echo "  happy daemon status        # Check daemon"
    echo "=========================================="
    echo ""
else
    echo "=========================================="
    echo "No credentials found - First time setup"
    echo "=========================================="
    echo ""
    echo "To authenticate, run:"
    echo "  docker exec -it <container-name> happy auth login"
    echo ""
    echo "Or set environment variables:"
    echo "  HAPPY_AUTH_TOKEN, HAPPY_AUTH_PUBLIC_KEY, HAPPY_AUTH_MACHINE_KEY"
    echo ""
    echo "Container ready. Waiting for authentication..."
    echo "=========================================="
    echo ""

    # Poll for credentials file creation (in case credentials are added after container start)
    echo "Monitoring for credentials file..."
    while [ ! -f "$ACCESS_KEY_FILE" ]; do
        sleep 5
    done
    
    echo ""
    echo "✓ Credentials file detected! Starting daemon..."
    
    # Stop any existing daemon first
    happy daemon stop 2>/dev/null || true
    sleep 1
    
    # Start daemon
    happy daemon start
    
    # Wait for daemon to be ready (with timeout)
    DAEMON_READY=0
    for i in {1..30}; do
        if happy daemon status > /dev/null 2>&1; then
            DAEMON_READY=1
            echo "✓ Happy daemon started successfully"
            break
        fi
        sleep 1
    done
    
    if [ $DAEMON_READY -eq 0 ]; then
        echo "⚠ Warning: Daemon did not start within 30 seconds"
        echo "  Check logs: happy daemon logs"
    fi
    
    echo ""
    echo "=========================================="
    echo "Container ready!"
    echo "=========================================="
    echo "  Status:   Online"
    echo "  Daemon:   Running"
    echo "  Data:     $HAPPY_HOME"
    echo "  Sessions: $HOME/.claude"
    echo "=========================================="
    echo ""
fi

# Keep container running and monitor daemon health
# Create log directory
mkdir -p /var/log
DAEMON_LOG="/var/log/daemon-monitor.log"

# Start session manager in background
if [ -f /usr/local/bin/session-manager.sh ]; then
    echo "✓ Starting session manager (max: ${MAX_SESSIONS:-5}, idle timeout: ${IDLE_TIMEOUT_HOURS:-1}h)"
    /usr/local/bin/session-manager.sh &
fi

echo "✓ Daemon monitor started (checking every 20s)"
echo "$(date '+%Y-%m-%d %H:%M:%S') - Daemon monitor started" >> "$DAEMON_LOG"

while true; do
    sleep 20  # 每20秒检查一次（从30秒优化）

    # Check if daemon is still running (使用pgrep更快速)
    if ! pgrep -f 'happy.*daemon' > /dev/null 2>&1; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') - ⚠️  Happy daemon stopped, auto-restarting..." | tee -a "$DAEMON_LOG"
        happy daemon start >> "$DAEMON_LOG" 2>&1
        sleep 3

        # Verify restart
        if pgrep -f 'happy.*daemon' > /dev/null 2>&1; then
            echo "$(date '+%Y-%m-%d %H:%M:%S') - ✓ Daemon restarted successfully" | tee -a "$DAEMON_LOG"
        else
            echo "$(date '+%Y-%m-%d %H:%M:%S') - ✗ Failed to restart daemon" | tee -a "$DAEMON_LOG"
        fi
    fi
done
