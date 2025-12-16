# 智能体初始化 API 测试指南

## 功能概述

智能体初始化 API 提供异步初始化功能，支持：
- 下载并安装技能包到 `/root/.claude/skills/{skill_name}/`
- 根据 systemPrompt 创建 `/root/workspace/CLAUDE.md`
- 配置 MCP 服务器到 `/root/.claude/claude_desktop_config.json`

## API 端点

### 1. 初始化智能体（异步）

**接口**: `POST /api/v1/pods/{pod_name}/agents/init`

**请求头**:
```bash
Authorization: Bearer your-vnc-token-here
Content-Type: application/json
```

**请求体**:
```json
{
  "agent_id": "adde22521fec46599ba12832ead06b81",
  "version": 1  // 可选的版本号，用于缓存优化
}
```

**响应**（立即返回）:
```json
{
  "status": "accepted",
  "task_id": "uuid-xxxx-xxxx-xxxx",
  "message": "Agent initialization started. Use task_id to query progress."
}
```

**cURL 示例**:
```bash
curl -X POST "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-user123/agents/init" \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "adde22521fec46599ba12832ead06b81"
  }'
```

### 2. 查询任务状态

**接口**: `GET /api/v1/pods/{pod_name}/agents/tasks/{task_id}`

**请求头**:
```bash
Authorization: Bearer your-vnc-token-here
```

**响应**（进行中）:
```json
{
  "task_id": "uuid-xxxx-xxxx-xxxx",
  "pod_name": "vnc-user123",
  "agent_id": "adde22521fec46599ba12832ead06b81",
  "status": "processing",
  "progress": {
    "current_step": "installing_skills",
    "total_steps": 4,
    "skills_installed": 2,
    "total_skills": 5,
    "mcp_servers_configured": 0,
    "total_mcp_servers": 2
  },
  "result": {
    "skills_installed": ["skill1", "skill2"],
    "systemPrompt_created": false,
    "mcp_servers_initialized": []
  },
  "errors": [],
  "created_at": "2025-12-11T10:00:00.000000",
  "updated_at": "2025-12-11T10:00:30.000000"
}
```

**响应**（完成 - 成功）:
```json
{
  "task_id": "uuid-xxxx-xxxx-xxxx",
  "pod_name": "vnc-user123",
  "agent_id": "adde22521fec46599ba12832ead06b81",
  "status": "success",
  "progress": {
    "current_step": "completed",
    "total_steps": 4,
    "skills_installed": 5,
    "total_skills": 5,
    "mcp_servers_configured": 2,
    "total_mcp_servers": 2
  },
  "result": {
    "skills_installed": ["skill1", "skill2", "skill3", "skill4", "skill5"],
    "systemPrompt_created": true,
    "mcp_servers_initialized": ["server1", "server2"]
  },
  "errors": [],
  "created_at": "2025-12-11T10:00:00.000000",
  "updated_at": "2025-12-11T10:02:00.000000"
}
```

**响应**（部分成功）:
```json
{
  "task_id": "uuid-xxxx-xxxx-xxxx",
  "pod_name": "vnc-user123",
  "agent_id": "adde22521fec46599ba12832ead06b81",
  "status": "partial_success",
  "progress": {
    "current_step": "completed",
    "total_steps": 4,
    "skills_installed": 3,
    "total_skills": 5,
    "mcp_servers_configured": 1,
    "total_mcp_servers": 2
  },
  "result": {
    "skills_installed": ["skill1", "skill2", "skill3"],
    "systemPrompt_created": true,
    "mcp_servers_initialized": ["server1"]
  },
  "errors": [
    "Failed to install skill skill4: Download timeout",
    "Failed to install skill skill5: Invalid ZIP format",
    "Failed to initialize MCP server server2: Package not found"
  ],
  "created_at": "2025-12-11T10:00:00.000000",
  "updated_at": "2025-12-11T10:02:00.000000"
}
```

**cURL 示例**:
```bash
curl -X GET "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-user123/agents/tasks/uuid-xxxx-xxxx-xxxx" \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz"
```

## 任务状态说明

| 状态 | 说明 |
|------|------|
| `pending` | 任务已创建，等待处理 |
| `processing` | 正在处理中 |
| `success` | 全部成功 |
| `partial_success` | 部分成功，有错误但未全部失败 |
| `failed` | 任务失败 |

## 处理步骤说明

| 步骤 | 说明 |
|------|------|
| `pending` | 等待开始 |
| `fetching_agent` | 从 IM API 获取智能体信息 |
| `installing_skills` | 下载并安装技能包 |
| `creating_claude_md` | 创建 CLAUDE.md 文件 |
| `configuring_mcp` | 配置 MCP 服务器 |
| `completed` | 完成 |
| `failed` | 失败 |

## 完整使用流程

### 1. 创建 Pod（如果还没有）

```bash
curl -X POST "http://api.vnc.service.thinkgs.cn/api/v1/pods" \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" \
  -H "Content-Type: application/json"
```

### 2. 初始化智能体

```bash
# 发起初始化请求
RESPONSE=$(curl -X POST "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-user123/agents/init" \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "adde22521fec46599ba12832ead06b81"
  }')

# 提取 task_id
TASK_ID=$(echo $RESPONSE | jq -r '.task_id')
echo "Task ID: $TASK_ID"
```

### 3. 轮询任务状态

```bash
# 轮询查询任务状态（每5秒查询一次）
while true; do
  STATUS=$(curl -s -X GET "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-user123/agents/tasks/$TASK_ID" \
    -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" | jq -r '.status')

  echo "Current status: $STATUS"

  # 如果任务完成（成功、部分成功或失败），退出循环
  if [[ "$STATUS" == "success" || "$STATUS" == "partial_success" || "$STATUS" == "failed" ]]; then
    echo "Task completed with status: $STATUS"
    break
  fi

  sleep 5
done

# 获取最终结果
curl -X GET "http://api.vnc.service.thinkgs.cn/api/v1/pods/vnc-user123/agents/tasks/$TASK_ID" \
  -H "Authorization: Bearer vnc-sk-proj-default-user123-abc456xyz" | jq .
```

### 4. 验证结果

登录到 Pod 检查：

```bash
# 检查技能包
kubectl exec -it vnc-user123 -n vnc-pods -- ls -la /root/.claude/skills/

# 检查 CLAUDE.md
kubectl exec -it vnc-user123 -n vnc-pods -- cat /root/workspace/CLAUDE.md

# 检查 MCP 配置
kubectl exec -it vnc-user123 -n vnc-pods -- cat /root/.claude/claude_desktop_config.json
```

## Python 客户端示例

```python
import requests
import time
import json

# 配置
API_BASE_URL = "http://api.vnc.service.thinkgs.cn/api/v1"
TOKEN = "vnc-sk-proj-default-user123-abc456xyz"
POD_NAME = "vnc-user123"
AGENT_ID = "adde22521fec46599ba12832ead06b81"

# 请求头
headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

# 1. 发起初始化
print("Initializing agent...")
response = requests.post(
    f"{API_BASE_URL}/pods/{POD_NAME}/agents/init",
    headers=headers,
    json={"agent_id": AGENT_ID}
)

if response.status_code == 200:
    task_id = response.json()["task_id"]
    print(f"Task created: {task_id}")
else:
    print(f"Failed to create task: {response.text}")
    exit(1)

# 2. 轮询任务状态
while True:
    response = requests.get(
        f"{API_BASE_URL}/pods/{POD_NAME}/agents/tasks/{task_id}",
        headers=headers
    )

    if response.status_code == 200:
        task_status = response.json()
        status = task_status["status"]
        progress = task_status["progress"]

        print(f"Status: {status} | Step: {progress['current_step']} | "
              f"Skills: {progress['skills_installed']}/{progress['total_skills']} | "
              f"MCP: {progress['mcp_servers_configured']}/{progress['total_mcp_servers']}")

        # 检查是否完成
        if status in ["success", "partial_success", "failed"]:
            print("\nFinal result:")
            print(json.dumps(task_status, indent=2, ensure_ascii=False))

            if task_status.get("errors"):
                print("\nErrors:")
                for error in task_status["errors"]:
                    print(f"  - {error}")

            break
    else:
        print(f"Failed to get task status: {response.text}")
        break

    time.sleep(5)
```

## 错误处理

### 常见错误

1. **401 Unauthorized**: Token 无效或已过期
   - 检查 Token 格式
   - 确认 Token 未被撤销

2. **403 Forbidden**: Pod 不属于当前用户
   - 确认 Pod 名称正确
   - 确认 Token 对应的用户 ID

3. **404 Not Found**: 任务不存在
   - 检查 task_id 是否正确
   - 任务可能已过期（24小时后自动删除）

4. **503 Service Unavailable**: IM API 服务不可用
   - 检查 IM API 服务状态
   - 确认网络连接

### 部分失败处理

当 `status` 为 `partial_success` 时：
- 检查 `errors` 数组了解失败原因
- 检查 `result` 确认哪些部分成功
- 可以手动重试失败的部分，或重新初始化

## 性能说明

- **任务创建**: 瞬时响应（< 100ms）
- **智能体信息获取**: 约 1-2 秒
- **技能包下载**: 根据文件大小，通常 5-30 秒/个
- **技能包解压**: 约 1-5 秒/个
- **CLAUDE.md 创建**: < 1 秒
- **MCP 配置**: < 1 秒/个

**总耗时估算**: 通常 1-5 分钟，取决于技能包数量和大小

## 注意事项

1. **版本缓存策略**:
   - 提供 `version` 参数时，系统会缓存技能包和 MCP 配置的安装状态
   - **CLAUDE.md 文件总是会被更新**，不受版本缓存影响
   - 缓存键分别为：`agent_init_skills:{pod_name}:{agent_id}:{version}` 和 `agent_init_mcp:{pod_name}:{agent_id}:{version}`
   - 如果版本号相同且缓存存在，会跳过技能包下载和 MCP 配置，但仍会创建/更新 CLAUDE.md
2. **幂等性**: 重复调用初始化接口会创建新任务，不会检测之前的任务
3. **并发限制**: 同一 Pod 可以同时有多个初始化任务，但不推荐
4. **任务过期**: 任务数据在 Redis 中保存 24 小时后自动删除
5. **超时控制**: 单个任务最长执行 10 分钟，超时将标记为失败
6. **错误容忍**: 部分失败不会中断整个流程，会继续处理其他项目

## 版本缓存管理

### 查看缓存状态

```bash
kubectl exec -it redis-<pod-id> -n vnc-system -- redis-cli

# 查看特定智能体的技能包缓存
> GET agent_init_skills:vnc-user123:agent-id:1

# 查看特定智能体的 MCP 缓存
> GET agent_init_mcp:vnc-user123:agent-id:1

# 列出所有缓存
> KEYS agent_init_*
```

### 清除缓存

```bash
kubectl exec -it redis-<pod-id> -n vnc-system -- redis-cli

# 清除特定智能体的所有缓存
> DEL agent_init_skills:vnc-user123:agent-id:1
> DEL agent_init_mcp:vnc-user123:agent-id:1

# 清除所有智能体初始化缓存
> KEYS agent_init_* | xargs redis-cli DEL
```

**使用场景**：
- 技能包或 MCP 配置更新但版本号未变时，需要手动清除缓存
- 测试时需要强制重新安装
- 缓存数据损坏或不一致时

## 调试技巧

### 查看 API 日志
```bash
kubectl logs -f deployment/vnc-manager-api -n vnc-system | grep -i "agent\|task"
```

### 查看 Redis 任务数据
```bash
kubectl exec -it redis-<pod-id> -n vnc-system -- redis-cli
> KEYS agent_task:*
> GET agent_task:<task-id>
```

### 在 Pod 内查看下载过程
```bash
kubectl exec -it vnc-user123 -n vnc-pods -- tail -f /var/log/syslog
```
