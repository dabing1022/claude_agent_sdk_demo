"""
Demo 3: Hooks (PreToolUse / PostToolUse)

演示 Claude Agent SDK 的钩子能力：
- PreToolUse: 工具执行前拦截，可验证、修改或拒绝
- PostToolUse: 工具执行后处理，可添加上下文或日志
- HookMatcher: 匹配特定工具的钩子
"""

import json
from typing import Any, AsyncGenerator
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    tool,
    create_sdk_mcp_server,
    HookMatcher,
    HookInput,
    HookContext,
    HookJSONOutput,
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo3", tags=["Demo 3: Hooks"])

# 存储钩子日志
hook_logs: list[dict] = []


# ===== 定义工具 =====

@tool("bash_command", "执行 bash 命令", {"command": str})
async def bash_command(args: dict[str, Any]) -> dict[str, Any]:
    command = args["command"]
    # 模拟执行（不实际执行危险命令）
    return {"content": [{"type": "text", "text": f"[模拟执行] $ {command}\n输出: 命令执行成功"}]}


@tool("write_file", "写入文件", {"path": str, "content": str})
async def write_file(args: dict[str, Any]) -> dict[str, Any]:
    # 模拟写入
    return {"content": [{"type": "text", "text": f"[模拟] 已写入文件: {args['path']}"}]}


@tool("read_file", "读取文件", {"path": str})
async def read_file_tool(args: dict[str, Any]) -> dict[str, Any]:
    # 模拟读取
    return {"content": [{"type": "text", "text": f"[模拟] 文件内容: {args['path']} 的内容..."}]}


@tool("calculate", "计算表达式", {"expression": str})
async def calculate(args: dict[str, Any]) -> dict[str, Any]:
    try:
        # 安全的计算（只允许数字和基本运算符）
        expr = args["expression"]
        allowed = set("0123456789+-*/.() ")
        if all(c in allowed for c in expr):
            result = eval(expr)
            return {"content": [{"type": "text", "text": f"计算结果: {expr} = {result}"}]}
        else:
            return {"content": [{"type": "text", "text": "表达式包含不允许的字符"}], "isError": True}
    except Exception as e:
        return {"content": [{"type": "text", "text": f"计算错误: {str(e)}"}], "isError": True}


# 创建 MCP Server
tools_server = create_sdk_mcp_server(
    name="tools",
    version="1.0.0",
    tools=[bash_command, write_file, read_file_tool, calculate]
)


# ===== 定义 Hooks =====

# 危险命令黑名单
DANGEROUS_PATTERNS = ["rm -rf", "sudo", "mkfs", "dd if=", ":(){ :|:& };:"]
# 敏感文件路径
SENSITIVE_PATHS = ["/etc/", "/root/", "/var/", ".env", "password", "secret"]


async def pre_bash_hook(
    input_data: HookInput,
    tool_use_id: str | None,
    context: HookContext
) -> HookJSONOutput:
    """PreToolUse 钩子：验证 bash 命令安全性"""
    tool_input = input_data.get("tool_input", {})
    command = tool_input.get("command", "")

    log_entry = {
        "hook": "PreToolUse:Bash",
        "command": command,
        "action": "allow"
    }

    # 检查危险命令
    for pattern in DANGEROUS_PATTERNS:
        if pattern in command.lower():
            log_entry["action"] = "deny"
            log_entry["reason"] = f"包含危险模式: {pattern}"
            hook_logs.append(log_entry)
            
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"🚫 安全策略：命令包含危险模式 '{pattern}'"
                }
            }

    hook_logs.append(log_entry)
    return {}


async def pre_file_hook(
    input_data: HookInput,
    tool_use_id: str | None,
    context: HookContext
) -> HookJSONOutput:
    """PreToolUse 钩子：验证文件操作安全性"""
    tool_name = input_data.get("tool_name", "")
    tool_input = input_data.get("tool_input", {})
    path = tool_input.get("path", "")

    log_entry = {
        "hook": f"PreToolUse:{tool_name}",
        "path": path,
        "action": "allow"
    }

    # 检查敏感路径
    for sensitive in SENSITIVE_PATHS:
        if sensitive in path.lower():
            log_entry["action"] = "deny"
            log_entry["reason"] = f"敏感路径: {sensitive}"
            hook_logs.append(log_entry)
            
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"🔒 安全策略：不允许访问敏感路径 '{sensitive}'"
                }
            }

    hook_logs.append(log_entry)
    return {}


async def post_tool_hook(
    input_data: HookInput,
    tool_use_id: str | None,
    context: HookContext
) -> HookJSONOutput:
    """PostToolUse 钩子：记录工具执行结果"""
    tool_response = input_data.get("tool_response", "")

    log_entry = {
        "hook": "PostToolUse",
        "tool_use_id": tool_use_id,
        "has_error": "error" in str(tool_response).lower()
    }
    hook_logs.append(log_entry)

    # 如果结果包含错误，添加上下文提示
    if "error" in str(tool_response).lower():
        return {
            "systemMessage": "⚠️ 工具执行遇到错误，请考虑其他方法",
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": "建议检查输入参数或尝试替代方案"
            }
        }

    return {}


class ChatRequest(BaseModel):
    message: str
    enable_hooks: bool = True


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_with_hooks(prompt: str, enable_hooks: bool) -> AsyncGenerator[str, None]:
    """带钩子的流式查询"""
    
    # 配置钩子
    hooks = None
    if enable_hooks:
        hooks = {
            "PreToolUse": [
                HookMatcher(matcher="bash_command", hooks=[pre_bash_hook]),
                HookMatcher(matcher="write_file", hooks=[pre_file_hook]),
                HookMatcher(matcher="read_file", hooks=[pre_file_hook]),
            ],
            "PostToolUse": [
                HookMatcher(matcher=None, hooks=[post_tool_hook])  # 匹配所有工具
            ]
        }

    options = ClaudeAgentOptions(
        mcp_servers={"tools": tools_server},
        allowed_tools=[
            "mcp__tools__bash_command",
            "mcp__tools__write_file",
            "mcp__tools__read_file",
            "mcp__tools__calculate",
        ],
        hooks=hooks,
        system_prompt="""你是一个系统管理助手。你可以执行 bash 命令、读写文件和进行计算。
注意：系统有安全策略，某些危险操作会被阻止。""",
        max_turns=10,
    )

    yield sse_event("start", hooks_enabled=enable_hooks)

    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        yield sse_event("text", content=block.text)
                    elif isinstance(block, ToolUseBlock):
                        yield sse_event("tool_use",
                            name=block.name,
                            tool_id=block.id,
                            input=block.input
                        )

            elif isinstance(message, ResultMessage):
                yield sse_event("result",
                    total_cost=message.total_cost_usd,
                    usage=message.usage
                )

    except BaseException as e:
        # 处理 ExceptionGroup（Python 3.11+ TaskGroup 异常）
        error_msg = str(e)
        if hasattr(e, 'exceptions'):
            sub_errors = [str(sub_e) for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        yield sse_event("error", message=error_msg)

    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    """带钩子的对话 API"""
    return StreamingResponse(
        stream_with_hooks(request.message, request.enable_hooks),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/logs")
async def get_logs():
    """获取钩子日志"""
    return {"logs": hook_logs[-50:]}  # 返回最近 50 条


@router.delete("/logs")
async def clear_logs():
    """清空钩子日志"""
    hook_logs.clear()
    return {"status": "ok", "message": "日志已清空"}


@router.get("/policies")
async def get_policies():
    """获取安全策略"""
    return {
        "dangerous_patterns": DANGEROUS_PATTERNS,
        "sensitive_paths": SENSITIVE_PATHS
    }


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "Hooks (PreToolUse / PostToolUse)",
        "description": "演示如何使用钩子在工具执行前后进行拦截和处理",
        "features": [
            "PreToolUse 钩子 - 工具执行前验证",
            "PostToolUse 钩子 - 工具执行后处理",
            "HookMatcher - 匹配特定工具",
            "权限决策 (allow/deny)",
            "修改工具输入",
            "添加系统消息上下文",
        ],
        "security_policies": {
            "blocked_commands": DANGEROUS_PATTERNS,
            "protected_paths": SENSITIVE_PATHS
        },
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "带钩子的对话"},
            {"method": "GET", "path": "/logs", "description": "获取钩子日志"},
            {"method": "GET", "path": "/policies", "description": "获取安全策略"},
        ]
    }
