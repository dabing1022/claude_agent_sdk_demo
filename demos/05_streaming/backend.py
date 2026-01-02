"""
Demo 5: 流式消息处理 (Streaming & Message Types)

演示 Claude Agent SDK 的流式能力：
- 各种消息类型处理 (UserMessage, AssistantMessage, SystemMessage, ResultMessage)
- 内容块类型 (TextBlock, ThinkingBlock, ToolUseBlock, ToolResultBlock)
- StreamEvent 部分消息更新
- 实时 token 计数
"""

import json
import time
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
    UserMessage,
    AssistantMessage,
    SystemMessage,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolUseBlock,
    ToolResultBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo5", tags=["Demo 5: Streaming"])


# ===== 简单工具用于演示 =====

@tool("get_weather", "获取天气信息", {"city": str})
async def get_weather(args: dict[str, Any]) -> dict[str, Any]:
    # 模拟天气数据
    weathers = {
        "北京": {"temp": "15°C", "condition": "晴朗", "humidity": "45%"},
        "上海": {"temp": "18°C", "condition": "多云", "humidity": "60%"},
        "深圳": {"temp": "25°C", "condition": "阴天", "humidity": "75%"},
    }
    city = args["city"]
    weather = weathers.get(city, {"temp": "20°C", "condition": "未知", "humidity": "50%"})
    return {"content": [{"type": "text", "text": f"{city}天气: {weather['temp']}, {weather['condition']}, 湿度 {weather['humidity']}"}]}


@tool("search_info", "搜索信息", {"query": str})
async def search_info(args: dict[str, Any]) -> dict[str, Any]:
    import asyncio
    await asyncio.sleep(0.5)  # 模拟搜索延迟
    return {"content": [{"type": "text", "text": f"搜索 '{args['query']}' 的结果: 找到 3 条相关信息..."}]}


tools_server = create_sdk_mcp_server(
    name="demo",
    version="1.0.0",
    tools=[get_weather, search_info]
)


class ChatRequest(BaseModel):
    message: str
    include_partial: bool = True
    enable_thinking: bool = False


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, 'timestamp': time.time(), **data}, ensure_ascii=False)}\n\n"


async def stream_with_details(
    prompt: str, 
    include_partial: bool,
    enable_thinking: bool
) -> AsyncGenerator[str, None]:
    """详细的流式消息处理"""
    
    options = ClaudeAgentOptions(
        mcp_servers={"demo": tools_server},
        allowed_tools=[
            "mcp__demo__get_weather",
            "mcp__demo__search_info",
        ],
        include_partial_messages=include_partial,
        extra_args={"replay-user-messages": None},  # 获取 UserMessage UUID
        system_prompt="你是一个智能助手，可以获取天气和搜索信息。请详细回答问题。",
        max_turns=10,
        max_thinking_tokens=1000 if enable_thinking else None,
    )

    yield sse_event("stream_start", 
        include_partial=include_partial,
        enable_thinking=enable_thinking
    )

    message_count = 0
    total_input_tokens = 0
    total_output_tokens = 0

    try:
        async for message in query(prompt=prompt, options=options):
            message_count += 1
            
            # UserMessage - 用户消息
            if isinstance(message, UserMessage):
                yield sse_event("user_message",
                    uuid=message.uuid,
                    content=message.content if isinstance(message.content, str) else "[复杂内容]",
                    message_index=message_count
                )
            
            # AssistantMessage - 助手消息
            elif isinstance(message, AssistantMessage):
                yield sse_event("assistant_start",
                    model=message.model,
                    has_error=bool(message.error),
                    error=message.error,
                    message_index=message_count
                )
                
                for i, block in enumerate(message.content):
                    if isinstance(block, TextBlock):
                        yield sse_event("content_block",
                            block_type="text",
                            block_index=i,
                            text=block.text
                        )
                    
                    elif isinstance(block, ThinkingBlock):
                        yield sse_event("content_block",
                            block_type="thinking",
                            block_index=i,
                            thinking=block.thinking
                        )
                    
                    elif isinstance(block, ToolUseBlock):
                        yield sse_event("content_block",
                            block_type="tool_use",
                            block_index=i,
                            tool_id=block.id,
                            tool_name=block.name,
                            tool_input=block.input
                        )
                    
                    elif isinstance(block, ToolResultBlock):
                        yield sse_event("content_block",
                            block_type="tool_result",
                            block_index=i,
                            tool_use_id=block.tool_use_id,
                            content=block.content
                        )
            
            # SystemMessage - 系统消息
            elif isinstance(message, SystemMessage):
                yield sse_event("system_message",
                    subtype=message.subtype,
                    data=message.data,
                    message_index=message_count
                )
            
            # ResultMessage - 结果消息
            elif isinstance(message, ResultMessage):
                if message.usage:
                    total_input_tokens += message.usage.get("input_tokens", 0)
                    total_output_tokens += message.usage.get("output_tokens", 0)
                
                yield sse_event("result_message",
                    total_cost_usd=message.total_cost_usd,
                    usage=message.usage,
                    structured_output=message.structured_output,
                    message_index=message_count
                )
            
            # 其他消息类型可以在这里处理

    except BaseException as e:
        # 处理 ExceptionGroup（Python 3.11+ TaskGroup 异常）
        error_msg = str(e)
        if hasattr(e, 'exceptions'):
            sub_errors = [str(sub_e) for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        yield sse_event("error", message=error_msg)

    yield sse_event("stream_end",
        total_messages=message_count,
        total_input_tokens=total_input_tokens,
        total_output_tokens=total_output_tokens
    )
    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    """详细流式对话 API"""
    return StreamingResponse(
        stream_with_details(
            request.message, 
            request.include_partial,
            request.enable_thinking
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/message-types")
async def get_message_types():
    """获取消息类型说明"""
    return {
        "message_types": [
            {
                "type": "UserMessage",
                "description": "用户发送的消息",
                "fields": ["uuid", "content"]
            },
            {
                "type": "AssistantMessage", 
                "description": "Claude 的响应消息",
                "fields": ["model", "content", "error"]
            },
            {
                "type": "SystemMessage",
                "description": "系统事件消息",
                "fields": ["subtype", "data"]
            },
            {
                "type": "ResultMessage",
                "description": "对话结束时的统计消息",
                "fields": ["total_cost_usd", "usage", "structured_output"]
            },
            {
                "type": "StreamEvent",
                "description": "流式部分更新事件",
                "fields": ["event"]
            }
        ],
        "content_blocks": [
            {"type": "TextBlock", "description": "文本内容", "field": "text"},
            {"type": "ThinkingBlock", "description": "思考过程", "field": "thinking"},
            {"type": "ToolUseBlock", "description": "工具调用", "fields": ["id", "name", "input"]},
            {"type": "ToolResultBlock", "description": "工具结果", "fields": ["tool_use_id", "content"]}
        ]
    }


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "流式消息处理 (Streaming & Message Types)",
        "description": "演示 Claude Agent SDK 的流式响应和各种消息类型处理",
        "features": [
            "UserMessage - 用户消息处理",
            "AssistantMessage - 助手响应处理",
            "SystemMessage - 系统事件处理",
            "ResultMessage - 结果统计处理",
            "StreamEvent - 流式部分更新",
            "TextBlock - 文本内容块",
            "ThinkingBlock - 思考过程块",
            "ToolUseBlock - 工具调用块",
            "ToolResultBlock - 工具结果块",
            "实时 token 计数",
        ],
        "options": [
            {"name": "include_partial_messages", "description": "启用流式部分更新"},
            {"name": "replay-user-messages", "description": "获取用户消息 UUID"},
        ]
    }
