# ProcessTransport Error 完全解决指南

## 📋 目录

1. [错误概述](#错误概述)
2. [根本原因](#根本原因)
3. [解决方案](#解决方案)
4. [代码示例](#代码示例)
5. [预防措施](#预防措施)

---

## 错误概述

```
CLIConnectionError: ProcessTransport is not ready for writing
```

这是 Claude Agent SDK 中最常见的错误之一，表示尝试向已关闭或未准备好的 CLI 进程写入数据。

---

## 根本原因

### 1. 使用非官方 API (最常见) ⚠️

**问题描述：**
Claude Agent SDK 通过 Claude Code CLI 工作，仅支持 Anthropic 官方 API。使用第三方 API 会导致进程通信失败。

**不兼容的 API：**
- ❌ Kimi (moonshot.cn)
- ❌ DeepSeek
- ❌ OpenAI
- ❌ anyrouter.top 等 API 代理服务
- ❌ 任何 OpenAI 兼容接口

#### 🔬 深入技术分析：为什么第三方 API 会导致此错误？

**错误链分析：**

```
第三方 API (如 anyrouter.top)
    ↓
不支持 /v1/messages/count_tokens 端点 (返回 404)
    ↓
CLI 内部调用失败，进入错误状态
    ↓
流式传输也失败 ("request ended without sending any chunks")
    ↓
CLI 进程异常终止或进入不可用状态
    ↓
ProcessTransport._ready = False
    ↓
后续写入触发 "ProcessTransport is not ready for writing"
```

**实际日志证据：**

1. **API 配置检测：**
```
ANTHROPIC_BASE_URL: https://anyrouter.top
[WARNING] ANTHROPIC_BASE_URL 设置为非官方 API: https://anyrouter.top
```

2. **关键端点不支持（核心问题）：**
```
[CLI STDERR] [ERROR] "Error: Error: 404 {"error":{"message":"Invalid URL (POST /v1/messages/count_tokens)","type":"invalid_request_error"...
```
> 第三方 API 代理通常只实现 `/v1/messages` 主端点，但 Claude Code CLI 还需要调用 `/v1/messages/count_tokens` 来计算 token 数量。

3. **流式传输协议不兼容：**
```
[CLI STDERR] [ERROR] Error streaming, falling back to non-streaming mode: request ended without sending any chunks
```

4. **最终触发 ProcessTransport 错误：**
```
[ERROR] ExceptionGroup: ProcessTransport is not ready for writing
```

**源码层面的解释：**

在 `subprocess_cli.py` 中，当 CLI 进程遇到 API 错误后：

```python
# 第 528-529 行
if not self._ready or not self._stdin_stream:
    raise CLIConnectionError("ProcessTransport is not ready for writing")
```

`_ready` 状态会在以下情况被设置为 `False`：
- 进程关闭时 (`close()` 方法)
- 写入失败时
- 进程异常退出时

**检测方法：**
```python
import os
base_url = os.getenv("ANTHROPIC_BASE_URL", "")
if base_url and "anthropic.com" not in base_url:
    print("⚠️ 使用了非官方 API!")
```

**解决方案：**
```bash
# .env 文件
ANTHROPIC_API_KEY=sk-ant-xxxxx  # 必须是官方 API Key
# 删除以下配置
# ANTHROPIC_BASE_URL=https://api.moonshot.cn/anthropic
# ANTHROPIC_BASE_URL=https://anyrouter.top
# ANTHROPIC_AUTH_TOKEN=...
```

获取官方 API Key: https://console.anthropic.com/

#### 📊 第三方 API 缺失的功能

| 端点/功能 | 官方 API | 第三方代理 |
|-----------|----------|------------|
| `/v1/messages` | ✅ | ✅ |
| `/v1/messages/count_tokens` | ✅ | ❌ (404) |
| 完整流式传输协议 | ✅ | ⚠️ 部分支持 |
| 组织设置检查 | ✅ | ❌ (401) |
| Claude Code CLI 兼容 | ✅ | ❌ |

---

### 2. 在响应循环外调用方法

**问题描述：**
当响应迭代完成后，CLI 进程连接会关闭。此时调用 `rewind_files()` 等方法会失败。

**错误代码：**
```python
# ❌ 错误示例
async with ClaudeSDKClient(options) as client:
    await client.query("分析文件")
    
    # 迭代响应
    async for message in client.receive_response():
        if isinstance(message, ResultMessage):
            checkpoint_id = message.file_checkpoints[0].id
        # 循环结束
    
    # ❌ 错误！连接已关闭
    await client.rewind_files(checkpoint_id)
```

**正确代码：**
```python
# ✅ 正确示例 1: 在循环内调用
async with ClaudeSDKClient(options) as client:
    await client.query("分析文件")
    
    async for message in client.receive_response():
        if isinstance(message, ResultMessage):
            checkpoint_id = message.file_checkpoints[0].id
            # ✅ 在循环内调用
            await client.rewind_files(checkpoint_id)
            break

# ✅ 正确示例 2: 恢复会话后调用
async with ClaudeSDKClient(ClaudeAgentOptions(
    enable_file_checkpointing=True,
    resume=session_id
)) as client:
    # 发送空查询恢复会话
    await client.query("")
    async for message in client.receive_response():
        # 现在可以安全调用
        await client.rewind_files(checkpoint_id)
        break
```

---

### 3. CLI 进程意外终止

**可能原因：**
- 系统资源不足（内存、CPU）
- 网络连接中断
- API 请求超时
- SDK 内部 bug

**诊断方法：**
```python
# 启用详细日志
options = ClaudeAgentOptions(
    stderr=lambda msg: print(f"[CLI] {msg}"),
    extra_args={"debug-to-stderr": None}
)
```

**解决方案：**
- 检查系统资源
- 确保网络稳定
- 添加重试机制
- 更新 SDK 到最新版本

---

## 解决方案

### 方案 1: 使用官方 API

```bash
# 1. 获取 Anthropic API Key
# 访问: https://console.anthropic.com/

# 2. 配置环境变量
cat > .env << EOF
ANTHROPIC_API_KEY=sk-ant-xxxxx
ANTHROPIC_MODEL=claude-sonnet-4-20250514
EOF

# 3. 删除非官方配置
# 移除 ANTHROPIC_BASE_URL
# 移除 ANTHROPIC_AUTH_TOKEN
```

### 方案 2: 正确使用 rewind_files

```python
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions, ResultMessage

async def correct_rewind_usage():
    """正确的 rewind_files 用法"""
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True
    )
    
    async with ClaudeSDKClient(options) as client:
        await client.query("分析这个文件")
        
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                if message.file_checkpoints:
                    checkpoint_id = message.file_checkpoints[0].id
                    # ✅ 在循环内调用
                    await client.rewind_files(checkpoint_id)
                break
```

### 方案 3: 恢复会话

```python
async def resume_and_rewind(session_id: str, checkpoint_id: str):
    """恢复会话后调用 rewind"""
    options = ClaudeAgentOptions(
        enable_file_checkpointing=True,
        resume=session_id
    )
    
    async with ClaudeSDKClient(options) as client:
        # 发送空查询恢复会话
        await client.query("")
        
        async for message in client.receive_response():
            # 现在连接已恢复，可以安全调用
            await client.rewind_files(checkpoint_id)
            break
```

### 方案 4: 添加错误处理

```python
async def robust_query_with_retry():
    """带重试的健壮查询"""
    max_retries = 3
    
    for attempt in range(max_retries):
        try:
            async with ClaudeSDKClient(options) as client:
                await client.query("你的查询")
                
                async for message in client.receive_response():
                    # 处理消息
                    pass
                
                return  # 成功
                
        except Exception as e:
            if "ProcessTransport" in str(e):
                print(f"尝试 {attempt + 1}/{max_retries} 失败")
                if attempt < max_retries - 1:
                    await asyncio.sleep(1)
                    continue
            raise
```

---

## 代码示例

完整示例请参考：
- [file_checkpointing.py](./examples/file_checkpointing.py) - 文件检查点示例
- [demos/02_custom_tools/backend.py](../demos/02_custom_tools/backend.py) - 错误处理示例

---

## 预防措施

### 1. 启动时验证配置

```python
import os

def validate_api_config():
    """验证 API 配置"""
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    base_url = os.getenv("ANTHROPIC_BASE_URL", "")
    
    # 检查 API Key
    if not api_key:
        raise ValueError("未设置 ANTHROPIC_API_KEY")
    
    if not api_key.startswith("sk-ant-"):
        raise ValueError("API Key 格式错误，必须以 sk-ant- 开头")
    
    # 检查 Base URL
    if base_url and "anthropic.com" not in base_url:
        raise ValueError(f"不支持的 API: {base_url}")
    
    print("✅ API 配置验证通过")

# 在应用启动时调用
validate_api_config()
```

### 2. 添加统一错误处理

```python
async def safe_query(prompt: str, options: ClaudeAgentOptions):
    """安全的查询包装器"""
    try:
        async for message in query(prompt, options):
            yield message
            
    except BaseException as e:
        # 处理 ExceptionGroup
        if hasattr(e, 'exceptions'):
            for sub_e in e.exceptions:
                if "ProcessTransport" in str(sub_e):
                    raise RuntimeError(
                        "CLI 进程通信错误。请检查：\n"
                        "1. 是否使用官方 Anthropic API\n"
                        "2. 是否在正确的位置调用方法\n"
                        "3. 网络连接是否正常"
                    ) from sub_e
        raise
```

### 3. 使用健康检查

```python
async def check_cli_health():
    """检查 CLI 进程健康状态"""
    try:
        options = ClaudeAgentOptions(
            system_prompt="健康检查"
        )
        
        async for message in query("test", options):
            return True  # CLI 正常
            
    except Exception as e:
        print(f"❌ CLI 健康检查失败: {e}")
        return False
```

---

## 调试技巧

### 1. 启用详细日志

```python
import logging

# 启用 SDK 日志
logging.basicConfig(level=logging.DEBUG)

# 捕获 CLI 输出
def log_stderr(msg: str):
    print(f"[CLI STDERR] {msg}")

options = ClaudeAgentOptions(
    stderr=log_stderr,
    extra_args={"debug-to-stderr": None}
)
```

### 2. 检查环境变量

```bash
# 打印所有 ANTHROPIC_* 环境变量
env | grep ANTHROPIC
```

### 3. 测试 API 连接

```bash
# 使用 curl 测试 API
curl https://api.anthropic.com/v1/messages \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "content-type: application/json" \
  -d '{
    "model": "claude-sonnet-4-20250514",
    "max_tokens": 10,
    "messages": [{"role": "user", "content": "test"}]
  }'
```

---

## 相关资源

- [故障排查指南](./troubleshooting.md)
- [官方文档](https://docs.anthropic.com/en/docs/agents/claude-agent-sdk)
- [示例代码](./examples/)

---

## 总结

**ProcessTransport 错误的主要原因：**

1. ✅ **使用官方 API** - 最重要！
2. ✅ **在正确位置调用方法** - 在循环内或恢复会话后
3. ✅ **添加错误处理** - 捕获 BaseException 和 ExceptionGroup
4. ✅ **启用日志** - 便于调试
5. ✅ **添加重试机制** - 提高健壮性

遵循这些最佳实践，可以避免 99% 的 ProcessTransport 错误！
