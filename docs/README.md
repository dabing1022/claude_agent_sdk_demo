# 📚 Claude Agent SDK Demo 文档中心

## 📋 文档索引

### 🔧 故障排查

| 文档 | 描述 | 推荐度 |
|------|------|--------|
| [ProcessTransport 错误完全指南](./PROCESSTRANSPORT_ERROR.md) | 最常见错误的详细解决方案 | ⭐⭐⭐⭐⭐ |
| [故障排查指南](./troubleshooting.md) | 所有常见问题的快速参考 | ⭐⭐⭐⭐ |

### 📝 示例代码

| 示例 | 描述 | 难度 |
|------|------|------|
| [文件检查点和会话恢复](./examples/file_checkpointing.py) | 正确使用 rewind_files() | 中级 |

---

## 🚨 最常见问题

### 1. ProcessTransport is not ready for writing

**症状：**
```
CLIConnectionError: ProcessTransport is not ready for writing
```

**原因：**
- 使用了非官方 API（如 Kimi、DeepSeek）
- 在响应循环外调用 `rewind_files()`
- CLI 进程意外终止

**解决方案：**
👉 [查看完整指南](./PROCESSTRANSPORT_ERROR.md)

---

### 2. ExceptionGroup: unhandled errors in a TaskGroup

**症状：**
```
ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception)
```

**原因：**
Python 3.11+ 使用 TaskGroup，异常类型为 ExceptionGroup

**解决方案：**
```python
# ❌ 错误
except Exception as e:
    pass

# ✅ 正确
except BaseException as e:
    if hasattr(e, 'exceptions'):
        for sub_e in e.exceptions:
            print(f"子异常: {sub_e}")
```

👉 [查看详细说明](./troubleshooting.md#exceptiongroup-unhandled-errors-in-a-taskgroup)

---

### 3. 认证失败 (401/403)

**症状：**
```
401 Unauthorized
403 Forbidden
```

**原因：**
- API Key 错误或过期
- API Key 格式不正确
- 账户额度不足

**解决方案：**
1. 检查 API Key: `echo $ANTHROPIC_API_KEY`
2. 确认格式: 必须以 `sk-ant-` 开头
3. 访问控制台: https://console.anthropic.com/

👉 [查看详细说明](./troubleshooting.md#认证失败-401403)

---

## 📖 快速参考

### API 配置

```bash
# .env 文件
ANTHROPIC_API_KEY=sk-ant-xxxxx  # 必需
ANTHROPIC_MODEL=claude-sonnet-4-20250514  # 可选
```

### 基础用法

```python
from claude_agent_sdk import query, ClaudeAgentOptions

options = ClaudeAgentOptions(
    system_prompt="你是一个助手",
    max_turns=5
)

async for message in query("你好", options):
    print(message)
```

### 错误处理

```python
try:
    async for message in query(prompt, options):
        # 处理消息
        pass
except BaseException as e:
    if hasattr(e, 'exceptions'):
        # 处理 ExceptionGroup
        for sub_e in e.exceptions:
            print(f"错误: {sub_e}")
    else:
        print(f"错误: {e}")
```

---

## 🔗 相关链接

### 官方资源
- [Claude Agent SDK 官方文档](https://docs.anthropic.com/en/docs/agents/claude-agent-sdk)
- [Anthropic API 文档](https://docs.anthropic.com/)
- [Anthropic 控制台](https://console.anthropic.com/)

### 项目资源
- [主 README](../README.md)
- [Demo 列表](../demos/)
- [示例代码](./examples/)

---

## 💡 最佳实践

### 1. 始终使用官方 API
```bash
# ✅ 正确
ANTHROPIC_API_KEY=sk-ant-xxxxx

# ❌ 错误
ANTHROPIC_BASE_URL=https://api.moonshot.cn/anthropic
```

### 2. 在正确位置调用方法
```python
# ✅ 正确：在循环内
async for message in client.receive_response():
    if isinstance(message, ResultMessage):
        await client.rewind_files(checkpoint_id)
        break

# ❌ 错误：在循环外
async for message in client.receive_response():
    pass
await client.rewind_files(checkpoint_id)  # 连接已关闭！
```

### 3. 使用 BaseException 捕获异常
```python
# ✅ 正确
except BaseException as e:
    pass

# ❌ 错误（无法捕获 ExceptionGroup）
except Exception as e:
    pass
```

### 4. 启用详细日志
```python
options = ClaudeAgentOptions(
    stderr=lambda msg: print(f"[CLI] {msg}"),
    extra_args={"debug-to-stderr": None}
)
```

### 5. 添加重试机制
```python
max_retries = 3
for attempt in range(max_retries):
    try:
        async for message in query(prompt, options):
            pass
        break
    except Exception as e:
        if attempt < max_retries - 1:
            await asyncio.sleep(1)
            continue
        raise
```

---

## 🆘 获取帮助

遇到问题？按以下顺序查找答案：

1. 📖 查看 [ProcessTransport 错误指南](./PROCESSTRANSPORT_ERROR.md)
2. 🔍 搜索 [故障排查指南](./troubleshooting.md)
3. 💻 参考 [示例代码](./examples/)
4. 🌐 访问 [官方文档](https://docs.anthropic.com/)
5. 💬 提交 [GitHub Issue](https://github.com/anthropics/anthropic-sdk-python/issues)

---

## 📝 贡献

发现文档错误或有改进建议？欢迎提交 PR！

---

**最后更新：** 2026-01-02
