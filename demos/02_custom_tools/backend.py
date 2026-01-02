"""
Demo 2: 自定义工具 (Custom Tools)

演示 Anthropic API 的工具调用能力：
- 定义工具 schema
- 处理工具调用
- 工具结果返回
"""

import json
import os
from typing import Any, AsyncGenerator
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv
import anthropic

load_dotenv()

router = APIRouter(prefix="/api/demo2", tags=["Demo 2: Custom Tools"])


# ===== 工具定义 =====

CALCULATOR_TOOLS = [
    {
        "name": "add",
        "description": "将两个数字相加",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "第一个数字"},
                "b": {"type": "number", "description": "第二个数字"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "subtract",
        "description": "将第一个数字减去第二个数字",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "被减数"},
                "b": {"type": "number", "description": "减数"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "multiply",
        "description": "将两个数字相乘",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "第一个数字"},
                "b": {"type": "number", "description": "第二个数字"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "divide",
        "description": "将第一个数字除以第二个数字",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "被除数"},
                "b": {"type": "number", "description": "除数"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "power",
        "description": "计算幂次方",
        "input_schema": {
            "type": "object",
            "properties": {
                "base": {"type": "number", "description": "底数"},
                "exponent": {"type": "number", "description": "指数"},
            },
            "required": ["base", "exponent"],
        },
    },
]

STORE_TOOLS = [
    {
        "name": "add_item",
        "description": "添加一个项目到存储",
        "input_schema": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "description": "要添加的项目"},
            },
            "required": ["item"],
        },
    },
    {
        "name": "list_items",
        "description": "列出所有存储的项目",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "clear_store",
        "description": "清空存储",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
]


# ===== 工具执行 =====

class DataStore:
    def __init__(self):
        self.items: list[str] = []


store = DataStore()


def execute_tool(name: str, input_data: dict[str, Any]) -> str:
    """执行工具"""
    match name:
        case "add":
            a, b = input_data["a"], input_data["b"]
            return f"{a} + {b} = {a + b}"
        case "subtract":
            a, b = input_data["a"], input_data["b"]
            return f"{a} - {b} = {a - b}"
        case "multiply":
            a, b = input_data["a"], input_data["b"]
            return f"{a} × {b} = {a * b}"
        case "divide":
            a, b = input_data["a"], input_data["b"]
            if b == 0:
                return "错误: 除数不能为零!"
            return f"{a} ÷ {b} = {a / b}"
        case "power":
            base, exp = input_data["base"], input_data["exponent"]
            return f"{base}^{exp} = {base ** exp}"
        case "add_item":
            item = input_data["item"]
            store.items.append(item)
            return f"已添加 '{item}'。当前共有 {len(store.items)} 个项目。"
        case "list_items":
            if not store.items:
                return "存储为空"
            return "存储的项目:\n" + "\n".join(f"• {item}" for item in store.items)
        case "clear_store":
            store.items.clear()
            return "存储已清空"
        case _:
            return f"未知工具: {name}"


def get_client():
    api_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
    base_url = os.getenv("ANTHROPIC_BASE_URL")
    return anthropic.AsyncAnthropic(api_key=api_key, base_url=base_url)


def get_model():
    return os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")


class ChatRequest(BaseModel):
    message: str
    tool_set: str = "calculator"  # "calculator", "store", "all"


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_with_tools(prompt: str, tool_set: str) -> AsyncGenerator[str, None]:
    """带工具的流式查询"""
    client = get_client()
    model = get_model()

    # 选择工具集
    tools = []
    if tool_set in ["calculator", "all"]:
        tools.extend(CALCULATOR_TOOLS)
    if tool_set in ["store", "all"]:
        tools.extend(STORE_TOOLS)

    yield sse_event("start", tool_set=tool_set, tools_count=len(tools))

    messages: list[dict] = [{"role": "user", "content": prompt}]

    try:
        while True:
            async with client.messages.stream(
                model=model,
                max_tokens=1024,
                system="你是一个智能助手，可以使用提供的工具完成任务。执行计算时使用计算器工具，管理数据时使用存储工具。",
                tools=tools,
                messages=messages
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_delta" and hasattr(event.delta, "text"):
                        yield sse_event("text", content=event.delta.text)

                response = await stream.get_final_message()

            # 如果不是工具调用，结束循环
            if response.stop_reason != "tool_use":
                break

            # 处理工具调用
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                yield sse_event("tool_use", name=block.name, input=block.input)
                result = execute_tool(block.name, block.input)
                yield sse_event("tool_result", name=block.name, result=result)

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

        yield sse_event("result",
            model=response.model,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens
            }
        )

    except Exception as e:
        yield sse_event("error", message=str(e))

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
        "calculator": [{"name": t["name"], "description": t["description"]} for t in CALCULATOR_TOOLS],
        "store": [{"name": t["name"], "description": t["description"]} for t in STORE_TOOLS],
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
        "description": "演示如何定义和使用工具进行函数调用",
        "features": [
            "工具 Schema 定义",
            "工具调用处理",
            "工具结果返回",
            "多轮工具调用",
            "有状态工具 (DataStore)",
        ],
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "带工具的对话"},
            {"method": "GET", "path": "/tools", "description": "获取工具列表"},
            {"method": "GET", "path": "/store/items", "description": "获取存储内容"},
        ]
    }
