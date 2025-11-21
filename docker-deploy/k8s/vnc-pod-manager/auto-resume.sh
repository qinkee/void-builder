#!/bin/bash
# Auto-resume last session when container restarts

CLAUDE_DIR="${HOME}/.claude"
HAPPY_STATE="${HAPPY_HOME_DIR:-$HOME/.happy}/last-session"

# Find most recent Claude session
find_last_session() {
    if [ ! -d "$CLAUDE_DIR/projects" ]; then
        return 1
    fi

    # Find the most recently modified .jsonl file
    find "$CLAUDE_DIR/projects" -name "*.jsonl" -type f -printf '%T@ %p\n' 2>/dev/null | \
        sort -rn | \
        head -1 | \
        awk '{print $2}' | \
        xargs basename 2>/dev/null | \
        sed 's/.jsonl$//'
}

# Save session ID
save_session() {
    local session_id="$1"
    echo "$session_id" > "$HAPPY_STATE"
    echo "[Auto-resume] Saved session: $session_id"
}

# Load saved session
load_session() {
    if [ -f "$HAPPY_STATE" ]; then
        cat "$HAPPY_STATE"
    fi
}

# Check if session file exists
session_exists() {
    local session_id="$1"
    find "$CLAUDE_DIR/projects" -name "${session_id}.jsonl" -type f 2>/dev/null | grep -q .
}

case "$1" in
    "save")
        SESSION_ID="$2"
        if [ -n "$SESSION_ID" ]; then
            save_session "$SESSION_ID"
        else
            # Auto-detect last session
            LAST_SESSION=$(find_last_session)
            if [ -n "$LAST_SESSION" ]; then
                save_session "$LAST_SESSION"
            fi
        fi
        ;;

    "load")
        SAVED=$(load_session)
        if [ -n "$SAVED" ] && session_exists "$SAVED"; then
            echo "$SAVED"
        else
            # Fallback to most recent
            find_last_session
        fi
        ;;

    "resume")
        SESSION_ID=$(load_session)
        if [ -n "$SESSION_ID" ] && session_exists "$SESSION_ID"; then
            echo "Resuming session: $SESSION_ID"
            exec happy --resume "$SESSION_ID" "$@"
        else
            echo "No saved session found, starting new session"
            exec happy "$@"
        fi
        ;;

    *)
        echo "Usage:"
        echo "  auto-resume.sh save [session-id]   # Save session for auto-resume"
        echo "  auto-resume.sh load                # Get last session ID"
        echo "  auto-resume.sh resume              # Auto-resume last session"
        exit 1
        ;;
esac
