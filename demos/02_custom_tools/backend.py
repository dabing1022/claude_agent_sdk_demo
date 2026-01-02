"""
Demo 2: 自定义工具 (Custom Tools with MCP Server)

演示 Claude Agent SDK 的自定义工具能力：
- 使用 @tool 装饰器定义工具
- 创建 MCP Server 管理工具
- 配置 allowed_tools 控制工具访问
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
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    ToolResultBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo2", tags=["Demo 2: Custom Tools"])


# ===== 定义自定义工具 =====

@tool("add", "将两个数字相加", {"a": float, "b": float})
async def add(args: dict[str, Any]) -> dict[str, Any]:
    result = args["a"] + args["b"]
    return {"content": [{"type": "text", "text": f"{args['a']} + {args['b']} = {result}"}]}


@tool("subtract", "将第一个数字减去第二个数字", {"a": float, "b": float})
async def subtract(args: dict[str, Any]) -> dict[str, Any]:
    result = args["a"] - args["b"]
    return {"content": [{"type": "text", "text": f"{args['a']} - {args['b']} = {result}"}]}


@tool("multiply", "将两个数字相乘", {"a": float, "b": float})
async def multiply(args: dict[str, Any]) -> dict[str, Any]:
    result = args["a"] * args["b"]
    return {"content": [{"type": "text", "text": f"{args['a']} × {args['b']} = {result}"}]}


@tool("divide", "将第一个数字除以第二个数字", {"a": float, "b": float})
async def divide(args: dict[str, Any]) -> dict[str, Any]:
    if args["b"] == 0:
        return {"content": [{"type": "text", "text": "错误: 除数不能为零!"}], "isError": True}
    result = args["a"] / args["b"]
    return {"content": [{"type": "text", "text": f"{args['a']} ÷ {args['b']} = {result}"}]}


@tool("power", "计算幂次方", {"base": float, "exponent": float})
async def power(args: dict[str, Any]) -> dict[str, Any]:
    result = args["base"] ** args["exponent"]
    return {"content": [{"type": "text", "text": f"{args['base']}^{args['exponent']} = {result}"}]}


# 使用 JSON Schema 定义复杂工具
@tool(
    "calculate_statistics",
    "计算一组数字的统计信息",
    {
        "type": "object",
        "properties": {
            "numbers": {
                "type": "array",
                "items": {"type": "number"},
                "description": "要计算的数字列表"
            },
            "operations": {
                "type": "array",
                "items": {"type": "string", "enum": ["sum", "average", "max", "min"]},
                "description": "要执行的统计操作"
            }
        },
        "required": ["numbers", "operations"]
    }
)
async def calculate_statistics(args: dict[str, Any]) -> dict[str, Any]:
    numbers = args["numbers"]
    operations = args["operations"]
    results = []

    for op in operations:
        if op == "sum":
            results.append(f"总和: {sum(numbers)}")
        elif op == "average":
            results.append(f"平均值: {sum(numbers) / len(numbers):.2f}")
        elif op == "max":
            results.append(f"最大值: {max(numbers)}")
        elif op == "min":
            results.append(f"最小值: {min(numbers)}")

    return {"content": [{"type": "text", "text": "\n".join(results)}]}


# ===== 有状态工具 =====

class DataStore:
    def __init__(self):
        self.items: list[str] = []


store = DataStore()


@tool("add_item", "添加一个项目到存储", {"item": str})
async def add_item(args: dict[str, Any]) -> dict[str, Any]:
    store.items.append(args["item"])
    return {"content": [{"type": "text", "text": f"已添加 '{args['item']}'。当前共有 {len(store.items)} 个项目。"}]}


@tool("list_items", "列出所有存储的项目", {})
async def list_items(args: dict[str, Any]) -> dict[str, Any]:
    if not store.items:
        return {"content": [{"type": "text", "text": "存储为空"}]}
    items_text = "\n".join(f"• {item}" for item in store.items)
    return {"content": [{"type": "text", "text": f"存储的项目:\n{items_text}"}]}


@tool("clear_store", "清空存储", {})
async def clear_store(args: dict[str, Any]) -> dict[str, Any]:
    store.items.clear()
    return {"content": [{"type": "text", "text": "存储已清空"}]}


# ===== 创建 MCP Server =====

calculator_server = create_sdk_mcp_server(
    name="calculator",
    version="1.0.0",
    tools=[add, subtract, multiply, divide, power, calculate_statistics]
)

store_server = create_sdk_mcp_server(
    name="store",
    version="1.0.0",
    tools=[add_item, list_items, clear_store]
)


class ChatRequest(BaseModel):
    message: str
    tool_set: str = "calculator"  # "calculator", "store", "all"


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_with_tools(prompt: str, tool_set: str) -> AsyncGenerator[str, None]:
    """带工具的流式查询"""
    import os
    
    # 检查 API 配置
    base_url = os.getenv("ANTHROPIC_BASE_URL", "")
    if base_url and "anthropic.com" not in base_url:
        yield sse_event("error", 
            message=f"⚠️ 检测到非官方 API: {base_url}\n\n"
                   "Claude Agent SDK 仅支持官方 Anthropic API。\n"
                   "请设置正确的环境变量：\n"
                   "- ANTHROPIC_API_KEY=sk-ant-xxx\n"
                   "- 移除或注释 ANTHROPIC_BASE_URL\n\n"
                   "第三方 API（如 Kimi、DeepSeek）不兼容。"
        )
        yield "data: [DONE]\n\n"
        return
    
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key or not api_key.startswith("sk-ant-"):
        yield sse_event("error",
            message="⚠️ 未检测到有效的 Anthropic API Key\n\n"
                   "请设置环境变量：\n"
                   "ANTHROPIC_API_KEY=sk-ant-xxx\n\n"
                   "获取 API Key: https://console.anthropic.com/"
        )
        yield "data: [DONE]\n\n"
        return
    
    # 根据选择配置工具
    mcp_servers = {}
    allowed_tools = []

    if tool_set in ["calculator", "all"]:
        mcp_servers["calc"] = calculator_server
        allowed_tools.extend([
            "mcp__calc__add",
            "mcp__calc__subtract", 
            "mcp__calc__multiply",
            "mcp__calc__divide",
            "mcp__calc__power",
            "mcp__calc__calculate_statistics",
        ])

    if tool_set in ["store", "all"]:
        mcp_servers["store"] = store_server
        allowed_tools.extend([
            "mcp__store__add_item",
            "mcp__store__list_items",
            "mcp__store__clear_store",
        ])

    options = ClaudeAgentOptions(
        mcp_servers=mcp_servers,
        allowed_tools=allowed_tools,
        system_prompt="你是一个智能助手，可以使用提供的工具完成任务。执行计算时使用计算器工具，管理数据时使用存储工具。",
        max_turns=10,
    )

    yield sse_event("start", tool_set=tool_set, available_tools=allowed_tools)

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
                    elif isinstance(block, ToolResultBlock):
                        yield sse_event("tool_result",
                            tool_id=block.tool_use_id,
                            content=block.content
                        )

            elif isinstance(message, ResultMessage):
                yield sse_event("result",
                    total_cost=message.total_cost_usd,
                    usage=message.usage
                )

    except BaseException as e:
        # 处理 ExceptionGroup（Python 3.11+ TaskGroup 异常）
        import traceback
        error_msg = str(e)
        error_type = type(e).__name__
        
        # 输出完整的错误堆栈用于调试
        print(f"[ERROR] {error_type}: {error_msg}")
        print("[ERROR] 完整堆栈:")
        traceback.print_exc()
        
        if hasattr(e, 'exceptions'):
            # ExceptionGroup: 提取子异常信息
            print(f"[ERROR] ExceptionGroup 包含 {len(e.exceptions)} 个子异常:")
            for i, sub_e in enumerate(e.exceptions):
                print(f"[ERROR]   子异常 {i+1}: {type(sub_e).__name__}: {sub_e}")
            sub_errors = [f"{type(sub_e).__name__}: {str(sub_e)}" for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        
        # 特殊处理 ProcessTransport 错误
        # 常见原因：
        # 1. 使用非官方 API（如 Kimi、DeepSeek）
        # 2. 在响应迭代完成后调用 rewind_files() 等方法
        # 3. CLI 进程意外终止
        if "ProcessTransport" in error_msg or "not ready for writing" in error_msg:
            user_msg = (
                "⚠️ CLI 进程通信错误\n\n"
                "可能原因：\n"
                "1. 使用了非官方 API（需要 Anthropic 官方 API）\n"
                "2. 会话已关闭后尝试操作（如 rewind_files）\n"
                "3. 进程意外终止\n\n"
                "请检查 API 配置或重试。"
            )
        else:
            user_msg = error_msg
        
        yield sse_event("error", message=user_msg, error_type=error_type, details=error_msg)

    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    """带工具的对话 API"""
    return StreamingResponse(
        stream_with_tools(request.message, request.tool_set),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/tools")
async def get_tools():
    """获取可用工具列表"""
    return {
        "calculator": [
            {"name": "add", "description": "加法"},
            {"name": "subtract", "description": "减法"},
            {"name": "multiply", "description": "乘法"},
            {"name": "divide", "description": "除法"},
            {"name": "power", "description": "幂运算"},
            {"name": "calculate_statistics", "description": "统计计算"},
        ],
        "store": [
            {"name": "add_item", "description": "添加项目"},
            {"name": "list_items", "description": "列出项目"},
            {"name": "clear_store", "description": "清空存储"},
        ]
    }


@router.get("/store/items")
async def get_store_items():
    """获取当前存储内容"""
    return {"items": store.items, "count": len(store.items)}


@router.delete("/store/items")
async def clear_store_items():
    """清空存储"""
    store.items.clear()
    return {"status": "ok", "message": "存储已清空"}


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "自定义工具 (Custom Tools)",
        "description": "演示如何使用 @tool 装饰器创建自定义工具并通过 MCP Server 管理",
        "features": [
            "@tool 装饰器定义工具",
            "create_sdk_mcp_server 创建 MCP 服务器",
            "allowed_tools 控制工具访问",
            "disallowed_tools 禁用特定工具",
            "有状态工具 (DataStore)",
            "JSON Schema 复杂参数定义",
        ],
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "带工具的对话"},
            {"method": "GET", "path": "/tools", "description": "获取工具列表"},
            {"method": "GET", "path": "/store/items", "description": "获取存储内容"},
        ]
    }
