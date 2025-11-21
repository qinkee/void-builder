#!/bin/bash
# List available Claude sessions for resuming

CLAUDE_DIR="${HOME}/.claude"

# Find all project directories
if [ ! -d "$CLAUDE_DIR/projects" ]; then
    echo "No Claude sessions found at $CLAUDE_DIR/projects"
    exit 0
fi

echo "=========================================="
echo "Available Claude Sessions"
echo "=========================================="
echo ""

# Find all .jsonl files in projects directory
find "$CLAUDE_DIR/projects" -name "*.jsonl" -type f | while read -r session_file; do
    session_id=$(basename "$session_file" .jsonl)
    project_hash=$(basename "$(dirname "$session_file")")
    modified=$(stat -c %y "$session_file" 2>/dev/null || stat -f "%Sm" "$session_file" 2>/dev/null)
    size=$(wc -l < "$session_file")

    # Try to extract first user message as preview
    first_msg=$(grep -m 1 '"role":"user"' "$session_file" 2>/dev/null | \
                sed 's/.*"text":"\([^"]*\)".*/\1/' | \
                head -c 60)

    echo "Session ID: $session_id"
    echo "  Project:  $project_hash"
    echo "  Modified: $modified"
    echo "  Messages: $size lines"
    [ -n "$first_msg" ] && echo "  Preview:  $first_msg..."
    echo ""
done

echo "=========================================="
echo "To resume a session:"
echo "  happy --resume                    # Resume last session"
echo "  happy --resume <session-id>       # Resume specific session"
echo "=========================================="
