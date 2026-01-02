# 🤖 Claude Agent SDK Demos

> 全面演示 Claude Agent SDK 的各种能力 - 从基础查询到多代理协作

## 📋 Demo 列表

| Demo | 名称 | 能力 | 核心 API |
|------|------|------|----------|
| 1 | 基础查询和多轮对话 | 单轮/多轮对话 | `query()`, `ClaudeSDKClient` |
| 2 | 自定义工具 | MCP 工具定义 | `@tool`, `create_sdk_mcp_server` |
| 3 | Hooks 钩子 | 工具拦截 | `PreToolUse`, `PostToolUse` |
| 4 | 权限控制 | 细粒度权限 | `can_use_tool`, `PermissionResult` |
| 5 | 流式消息处理 | 消息类型 | `TextBlock`, `ThinkingBlock`, `StreamEvent` |
| 6 | 结构化输出 | JSON Schema | `output_format` |
| 7 | 子代理 | 多代理协作 | `agents` 配置 |

## 🚀 快速开始

### 环境要求

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) 包管理器

### 安装依赖

```bash
make install
```

### 配置环境变量

创建 `.env` 文件：

```bash
ANTHROPIC_API_KEY=sk-ant-xxxxx  # 必须是 Anthropic 官方 API Key
# 可选配置
ANTHROPIC_MODEL=claude-sonnet-4-20250514
```

**⚠️ 重要提示：**

- **必须使用 Anthropic 官方 API**，获取地址：https://console.anthropic.com/
- **不支持第三方 API**（如 OpenAI、DeepSeek、Kimi 等兼容接口）
- API Key 必须以 `sk-ant-` 开头
- 不要设置 `ANTHROPIC_BASE_URL`（除非使用企业版）

### 启动服务

```bash
make serve
```

访问 http://localhost:8000 查看所有 Demo。

## 📁 项目结构

```
├── server.py                    # 统一服务器入口
├── pyproject.toml              # 项目配置
├── Makefile                    # 常用命令
└── demos/
    ├── index.html              # 主页
    ├── 01_basic_query/         # Demo 1
    │   ├── backend.py
    │   └── frontend.html
    ├── 02_custom_tools/        # Demo 2
    ├── 03_hooks/               # Demo 3
    ├── 04_permission/          # Demo 4
    ├── 05_streaming/           # Demo 5
    ├── 06_structured_output/   # Demo 6
    └── 07_subagents/           # Demo 7
```

## 🛠 可用命令

```bash
make install    # 安装依赖
make serve      # 启动服务 (端口 8000)
make dev        # 开发模式 (热重载)
make clean      # 清理缓存
make help       # 显示帮助
```

## 🎯 各 Demo 详细说明

### Demo 1: 基础查询和多轮对话

演示 `query()` 函数和 `ClaudeSDKClient` 的使用：
- 单轮查询：无状态的一次性对话
- 多轮对话：有状态的会话管理，支持上下文记忆
- 消息类型：`UserMessage`, `AssistantMessage`, `ResultMessage`

### Demo 2: 自定义工具

演示使用 `@tool` 装饰器创建自定义工具：
- 基础工具定义（加减乘除）
- 复杂 JSON Schema 参数
- 有状态工具（数据存储）
- `allowed_tools` / `disallowed_tools` 控制

### Demo 3: Hooks 钩子

演示 `PreToolUse` 和 `PostToolUse` 钩子：
- 工具执行前验证（安全策略）
- 工具执行后处理（日志记录）
- `HookMatcher` 匹配特定工具
- 权限决策 (`allow` / `deny`)

### Demo 4: 权限控制

演示 `can_use_tool` 回调函数：
- `PermissionResultAllow` - 允许执行
- `PermissionResultDeny` - 拒绝执行
- `updated_input` - 修改工具输入
- `interrupt` - 中断对话

### Demo 5: 流式消息处理

演示各种消息类型和内容块：
- `TextBlock` - 文本内容
- `ThinkingBlock` - 思考过程
- `ToolUseBlock` - 工具调用
- `ToolResultBlock` - 工具结果
- `StreamEvent` - 流式部分更新

### Demo 6: 结构化输出

演示 JSON Schema 结构化响应：
- 预定义 Schema（人物、产品、文章摘要等）
- 自定义 Schema 支持
- 强类型响应验证

### Demo 7: 子代理

演示专门化子代理和任务委派：
- 研究员代理 (Researcher)
- 写作代理 (Writer)
- 翻译代理 (Translator)
- 代码审查代理 (Code Reviewer)
- 多代理协作工作流

## 🔧 故障排查

遇到问题？查看详细指南：

**常见错误：**
- ❌ **`ProcessTransport is not ready for writing`** 
  - 📖 [完全解决指南](./docs/PROCESSTRANSPORT_ERROR.md) ⭐ 必读！
  - 🔍 [快速排查](./docs/troubleshooting.md#processtransport-is-not-ready-for-writing)
  
- ❌ **`ExceptionGroup: unhandled errors in a TaskGroup`**
  - 🔍 [解决方案](./docs/troubleshooting.md#exceptiongroup-unhandled-errors-in-a-taskgroup)
  
- ❌ **认证失败 (401/403)**
  - 🔍 [解决方案](./docs/troubleshooting.md#认证失败-401403)

**示例代码：**
- 📝 [文件检查点和会话恢复](./docs/examples/file_checkpointing.py)
- 📝 [错误处理最佳实践](./demos/02_custom_tools/backend.py)

## 📚 参考资料

- [Claude Agent SDK 官方文档](https://docs.anthropic.com/en/docs/agents/claude-agent-sdk)
- [Anthropic API 文档](https://docs.anthropic.com/)
- [故障排查指南](./docs/troubleshooting.md)

## 📄 License

MIT
