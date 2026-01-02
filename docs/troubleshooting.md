# 🔧 故障排查指南

## ProcessTransport is not ready for writing

### 错误描述

```
CLIConnectionError: ProcessTransport is not ready for writing
```

### 常见原因

#### 1. 使用非官方 API ⚠️

**问题：** Claude Agent SDK 仅支持 Anthropic 官方 API，不兼容第三方 API。

**症状：**
- 使用 Kimi、DeepSeek、OpenAI 等兼容接口
- 设置了 `ANTHROPIC_BASE_URL` 指向非官方地址
- API Key 不是以 `sk-ant-` 开头

**解决方案：**
```bash
# .env 文件
ANTHROPIC_API_KEY=sk-ant-xxxxx  # 必须是官方 API Key
# 删除或注释以下配置
# ANTHROPIC_BASE_URL=https://api.moonshot.cn/anthropic
```

获取官方 API Key: https://console.anthropic.com/

---

#### 2. 会话关闭后调用方法

**问题：** 在响应迭代完成后调用 `rewind_files()` 或其他需要进程通信的方法。

**错误代码示例：**
```python
# ❌ 错误：在循环外调用 rewind_files
async with ClaudeSDKClient(options) as client:
    await client.query("分析这个文件")
    async for message in client.receive_response():
        # 处理消息
        pass
    
    # 错误！此时连接已关闭
    await client.rewind_files(checkpoint_id)
```

**正确代码：**
```python
# ✅ 正确：在循环内调用 rewind_files
async with ClaudeSDKClient(ClaudeAgentOptions(
    enable_file_checkpointing=True
)) as client:
    await client.query("分析这个文件")
    async for message in client.receive_response():
        if isinstance(message, ResultMessage):
            # 在循环内调用
            await client.rewind_files(checkpoint_id)
            break
```

**恢复会话后调用：**
```python
# ✅ 正确：恢复会话后再调用 rewind
async with ClaudeSDKClient(ClaudeAgentOptions(
    enable_file_checkpointing=True,
    resume=session_id
)) as client:
    # 发送空查询恢复会话
    await client.query("")
    async for message in client.receive_response():
        # 现在可以安全地调用 rewind
        await client.rewind_files(checkpoint_id)
        break
```

---

#### 3. CLI 进程意外终止

**问题：** CLI 进程崩溃或被强制终止。

**可能原因：**
- 系统资源不足
- 网络连接中断
- API 请求超时

**解决方案：**
- 检查系统资源（内存、CPU）
- 确保网络连接稳定
- 增加超时时间（如果支持）
- 添加重试机制

---

## ExceptionGroup: unhandled errors in a TaskGroup

### 错误描述

```
ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception)
```

### 原因

Python 3.11+ 使用 `TaskGroup` 进行并发任务管理，当子任务抛出异常时会产生 `ExceptionGroup`。

### 解决方案

使用 `BaseException` 捕获而不是 `Exception`：

```python
# ❌ 错误：无法捕获 ExceptionGroup
try:
    async for message in query(prompt, options):
        # 处理消息
        pass
except Exception as e:  # ExceptionGroup 不是 Exception 的子类
    print(f"Error: {e}")

# ✅ 正确：使用 BaseException
try:
    async for message in query(prompt, options):
        # 处理消息
        pass
except BaseException as e:
    if hasattr(e, 'exceptions'):
        # 处理 ExceptionGroup
        for sub_e in e.exceptions:
            print(f"Sub-error: {sub_e}")
    else:
        print(f"Error: {e}")
```

---

## 认证失败 (401/403)

### 错误描述

```
401 Unauthorized
403 Forbidden
```

### 解决方案

1. **检查 API Key 是否正确**
   ```bash
   echo $ANTHROPIC_API_KEY
   ```

2. **确认 API Key 格式**
   - 必须以 `sk-ant-` 开头
   - 长度通常为 100+ 字符

3. **检查 API Key 权限**
   - 访问 https://console.anthropic.com/
   - 确认 API Key 未过期
   - 确认账户有足够的额度

---

## 连接超时

### 错误描述

```
TimeoutError
ConnectionError
```

### 解决方案

1. **检查网络连接**
   ```bash
   curl https://api.anthropic.com/v1/messages
   ```

2. **检查代理设置**
   ```bash
   # 如果使用代理
   export HTTP_PROXY=http://proxy.example.com:8080
   export HTTPS_PROXY=http://proxy.example.com:8080
   ```

3. **增加超时时间**（如果 SDK 支持）

---

## 调试技巧

### 1. 启用详细日志

```python
options = ClaudeAgentOptions(
    stderr=lambda msg: print(f"[CLI] {msg}"),
    extra_args={"debug-to-stderr": None}
)
```

### 2. 检查环境变量

```python
import os
print("ANTHROPIC_API_KEY:", os.getenv("ANTHROPIC_API_KEY", "")[:10] + "...")
print("ANTHROPIC_BASE_URL:", os.getenv("ANTHROPIC_BASE_URL", "未设置"))
print("ANTHROPIC_MODEL:", os.getenv("ANTHROPIC_MODEL", "未设置"))
```

### 3. 捕获完整错误堆栈

```python
import traceback

try:
    async for message in query(prompt, options):
        pass
except BaseException as e:
    print("完整错误堆栈:")
    traceback.print_exc()
    
    if hasattr(e, 'exceptions'):
        print(f"\nExceptionGroup 包含 {len(e.exceptions)} 个子异常:")
        for i, sub_e in enumerate(e.exceptions):
            print(f"  {i+1}. {type(sub_e).__name__}: {sub_e}")
```

---

## 常见问题 FAQ

### Q: 可以使用 OpenAI 兼容接口吗？

**A:** 不可以。Claude Agent SDK 仅支持 Anthropic 官方 API。

### Q: 如何获取免费的 API Key？

**A:** Anthropic 提供新用户免费额度。访问 https://console.anthropic.com/ 注册。

### Q: 支持哪些模型？

**A:** 支持所有 Claude 模型：
- `claude-opus-4-20250514`
- `claude-sonnet-4-20250514`
- `claude-haiku-4-20250514`
- 以及旧版本模型

### Q: 如何查看 API 使用量？

**A:** 访问 https://console.anthropic.com/settings/usage

---

## 获取帮助

- **官方文档**: https://docs.anthropic.com/
- **SDK 文档**: https://docs.anthropic.com/en/docs/agents/claude-agent-sdk
- **GitHub Issues**: https://github.com/anthropics/anthropic-sdk-python/issues
