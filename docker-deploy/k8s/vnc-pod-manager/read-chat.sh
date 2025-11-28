#!/bin/bash
# 读取聊天归档消息的便捷工具
# 用法: read-chat.sh private-1-166 | read-chat.sh group-16

set -e

CHAT_ID="$1"
IM_DIR="/root/im"

if [ -z "$CHAT_ID" ]; then
    echo "Usage: read-chat.sh <chat-id>"
    echo ""
    echo "Examples:"
    echo "  read-chat.sh private-1-166    # 读取私聊记录"
    echo "  read-chat.sh group-16         # 读取群聊记录"
    echo ""
    echo "Available chats:"
    ls -1 "$IM_DIR" 2>/dev/null | grep -E "^(private|group)-" || echo "  No chats found"
    exit 1
fi

CHAT_PATH="$IM_DIR/$CHAT_ID"

if [ ! -d "$CHAT_PATH" ]; then
    echo "Error: Chat directory not found: $CHAT_ID"
    echo ""
    echo "Available chats:"
    ls -1 "$IM_DIR" 2>/dev/null | grep -E "^(private|group)-" || echo "  No chats found"
    exit 1
fi

XLMETA_FILE="$CHAT_PATH/messages.md/xl.meta"

if [ ! -f "$XLMETA_FILE" ]; then
    echo "Error: Messages file not found: $XLMETA_FILE"
    exit 1
fi

# 使用Python工具读取xl.meta
/usr/local/bin/read-xlmeta.py "$XLMETA_FILE"
