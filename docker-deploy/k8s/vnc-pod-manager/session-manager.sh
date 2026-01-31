#!/bin/bash
# Session Manager - 自动管理 Happy CLI 会话，防止内存耗尽

MAX_SESSIONS=${MAX_SESSIONS:-5}
IDLE_TIMEOUT_HOURS=${IDLE_TIMEOUT_HOURS:-1}
CHECK_INTERVAL=30
LOG_FILE="/var/log/session-manager.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

get_session_count() {
    ps aux | grep -E 'happy|node.*happy-coder' | grep -v daemon | grep -v grep | grep -v session-manager | wc -l | tr -d ' '
}

get_session_pids() {
    ps aux | grep -E 'happy|node.*happy-coder' | grep -v daemon | grep -v grep | grep -v session-manager | awk '{print $2}'
}

find_idle_session() {
    local idle_minutes=$((IDLE_TIMEOUT_HOURS * 60))
    local claude_dir="$HOME/.claude"
    
    if [ ! -d "$claude_dir" ]; then
        return 1
    fi
    
    # 查找超过指定时间未修改的会话文件
    local idle_files=$(find "$claude_dir" -name "*.jsonl" -mmin +$idle_minutes 2>/dev/null)
    
    if [ -z "$idle_files" ]; then
        return 1
    fi
    
    # 获取最老的空闲会话对应的进程
    for session_file in $idle_files; do
        local session_id=$(basename "$session_file" .jsonl)
        # 尝试找到对应的进程
        local pid=$(ps aux | grep -E "happy|node.*happy-coder" | grep -v daemon | grep -v grep | grep -v session-manager | head -1 | awk '{print $2}')
        if [ -n "$pid" ]; then
            echo "$pid"
            return 0
        fi
    done
    
    return 1
}

get_oldest_session_pid() {
    ps aux | grep -E 'happy|node.*happy-coder' | grep -v daemon | grep -v grep | grep -v session-manager | sort -k10 | head -1 | awk '{print $2}'
}

kill_session() {
    local pid=$1
    if [ -z "$pid" ]; then
        return 1
    fi
    
    log "Terminating session (PID: $pid)"
    kill -15 "$pid" 2>/dev/null
    sleep 2
    
    if ps -p "$pid" > /dev/null 2>&1; then
        log "Force killing session (PID: $pid)"
        kill -9 "$pid" 2>/dev/null
    fi
    
    return 0
}

log "Session manager started (max: $MAX_SESSIONS, idle timeout: ${IDLE_TIMEOUT_HOURS}h)"

while true; do
    session_count=$(get_session_count)
    
    if [ "$session_count" -gt "$MAX_SESSIONS" ]; then
        log "Session limit exceeded ($session_count > $MAX_SESSIONS)"
        
        # 优先终止空闲会话
        idle_pid=$(find_idle_session)
        if [ -n "$idle_pid" ]; then
            log "Found idle session (PID: $idle_pid, idle > ${IDLE_TIMEOUT_HOURS}h)"
            kill_session "$idle_pid"
        else
            # 没有空闲会话，终止最老的
            oldest_pid=$(get_oldest_session_pid)
            if [ -n "$oldest_pid" ]; then
                log "No idle sessions, terminating oldest (PID: $oldest_pid)"
                kill_session "$oldest_pid"
            fi
        fi
    fi
    
    sleep "$CHECK_INTERVAL"
done
