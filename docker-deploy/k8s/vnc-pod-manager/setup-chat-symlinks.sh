#!/bin/bash
# 自动创建聊天归档符号链接脚本
# 根据用户ID查询其私聊和群组，并创建对应的symlink

set -e

# 从环境变量获取用户ID
USER_ID="${USER_ID:-}"
IM_API_URL="${IM_API_URL:-http://192.168.10.14:8888}"
ARCHIVE_DIR="/root/.archive"
IM_DIR="/root/im"

if [ -z "$USER_ID" ]; then
    echo "⚠️  USER_ID environment variable not set, skipping symlink setup"
    exit 0
fi

echo "=========================================="
echo "Setting up chat archive symlinks"
echo "=========================================="
echo "  User ID:      $USER_ID"
echo "  Archive dir:  $ARCHIVE_DIR"
echo "  IM dir:       $IM_DIR"
echo "  API URL:      $IM_API_URL"
echo ""

# 创建IM目录
mkdir -p "$IM_DIR"

# 清理可能存在的旧符号链接
find "$IM_DIR" -maxdepth 1 -type l \( -name "private-*" -o -name "group-*" \) -delete 2>/dev/null || true

# 检查archive目录是否存在
if [ ! -d "$ARCHIVE_DIR" ]; then
    echo "⚠️  Archive directory not found: $ARCHIVE_DIR"
    echo "Skipping symlink setup"
    exit 0
fi

echo "Fetching private chats for user $USER_ID..."

# 查询用户的私聊会话列表
PRIVATE_CHATS=$(curl -s --max-time 5 "$IM_API_URL/user/$USER_ID/private-chats" | jq -r '.data[]?.chatId // empty' 2>/dev/null || echo "")

# 创建私聊符号链接
PRIVATE_COUNT=0
if [ -n "$PRIVATE_CHATS" ]; then
    for chat_id in $PRIVATE_CHATS; do
        if [ -d "$ARCHIVE_DIR/private-$chat_id" ]; then
            ln -sf "$ARCHIVE_DIR/private-$chat_id" "$IM_DIR/private-$chat_id"
            echo "  ✓ Created symlink: private-$chat_id"
            PRIVATE_COUNT=$((PRIVATE_COUNT + 1))
        else
            echo "  ⚠️  Archive directory not found: private-$chat_id"
        fi
    done
else
    echo "  No private chats found for user $USER_ID"
fi

echo ""
echo "Fetching groups for user $USER_ID..."

# 查询用户的群组列表
GROUP_IDS=$(curl -s --max-time 5 "$IM_API_URL/group/list" | jq -r '.data[]?.id // empty' 2>/dev/null || echo "")

# 创建群组符号链接
GROUP_COUNT=0
if [ -n "$GROUP_IDS" ]; then
    for group_id in $GROUP_IDS; do
        if [ -d "$ARCHIVE_DIR/group-$group_id" ]; then
            ln -sf "$ARCHIVE_DIR/group-$group_id" "$IM_DIR/group-$group_id"
            echo "  ✓ Created symlink: group-$group_id"
            GROUP_COUNT=$((GROUP_COUNT + 1))
        else
            echo "  ⚠️  Archive directory not found: group-$group_id"
        fi
    done
else
    echo "  No groups found for user $USER_ID"
fi

echo ""
echo "=========================================="
echo "Symlink setup completed!"
echo "=========================================="
echo "  Private chats: $PRIVATE_COUNT"
echo "  Groups:        $GROUP_COUNT"
echo "  Total:         $((PRIVATE_COUNT + GROUP_COUNT))"
echo ""
