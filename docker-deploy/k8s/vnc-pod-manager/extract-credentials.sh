#!/bin/bash
# Helper script to extract Happy credentials from existing installation
# Usage: ./extract-credentials.sh

HAPPY_HOME="${HAPPY_HOME_DIR:-$HOME/.happy}"
ACCESS_KEY_FILE="$HAPPY_HOME/access.key"

if [ ! -f "$ACCESS_KEY_FILE" ]; then
    echo "ERROR: No credentials found at $ACCESS_KEY_FILE"
    echo ""
    echo "Please run 'happy auth login' first to create credentials"
    exit 1
fi

echo "Reading credentials from: $ACCESS_KEY_FILE"
echo ""

TOKEN=$(jq -r '.token' "$ACCESS_KEY_FILE")
PUBLIC_KEY=$(jq -r '.encryption.publicKey' "$ACCESS_KEY_FILE")
MACHINE_KEY=$(jq -r '.encryption.machineKey' "$ACCESS_KEY_FILE")
MACHINE_ID=$(jq -r '.machineId // empty' "$HAPPY_HOME/settings.json" 2>/dev/null)

echo "# Add these environment variables to your docker-compose.yml or docker run command:"
echo ""
echo "HAPPY_AUTH_TOKEN=\"$TOKEN\""
echo "HAPPY_AUTH_PUBLIC_KEY=\"$PUBLIC_KEY\""
echo "HAPPY_AUTH_MACHINE_KEY=\"$MACHINE_KEY\""
[ -n "$MACHINE_ID" ] && echo "HAPPY_MACHINE_ID=\"$MACHINE_ID\""

echo ""
echo "# Or export them for docker run:"
echo ""
echo "export HAPPY_AUTH_TOKEN=\"$TOKEN\""
echo "export HAPPY_AUTH_PUBLIC_KEY=\"$PUBLIC_KEY\""
echo "export HAPPY_AUTH_MACHINE_KEY=\"$MACHINE_KEY\""
[ -n "$MACHINE_ID" ] && echo "export HAPPY_MACHINE_ID=\"$MACHINE_ID\""
