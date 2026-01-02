"""
Demo 1: 基础查询和多轮对话 (Basic Query & Multi-turn Conversation)

演示 Claude Agent SDK 的核心能力：
- query() 函数进行基础查询
- ClaudeSDKClient 进行有状态的多轮对话
- 处理各种消息类型
"""

import json
from typing import AsyncGenerator
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from claude_agent_sdk import (
    query,
    ClaudeSDKClient,
    ClaudeAgentOptions,
    AssistantMessage,
    UserMessage,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolUseBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo1", tags=["Demo 1: Basic Query"])

# 存储会话客户端
sessions: dict[str, ClaudeSDKClient] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


def sse_event(event_type: str, **data) -> str:
    """生成 SSE 格式的事件"""
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_query(prompt: str) -> AsyncGenerator[str, None]:
    """流式查询 - 单轮对话"""
    options = ClaudeAgentOptions(
        system_prompt="你是一个友好的助手，用中文回答问题。保持回答简洁有帮助。",
        max_turns=5,
    )

    yield sse_event("start", message="开始查询...")

    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, UserMessage):
                yield sse_event("user_message", 
                    content=message.content if isinstance(message.content, str) else "[复杂内容]",
                    uuid=message.uuid
                )
            
            elif isinstance(message, AssistantMessage):
                yield sse_event("assistant_start", model=message.model)
                
                for block in message.content:
                    if isinstance(block, TextBlock):
                        yield sse_event("text", content=block.text)
                    elif isinstance(block, ThinkingBlock):
                        yield sse_event("thinking", content=block.thinking)
                    elif isinstance(block, ToolUseBlock):
                        yield sse_event("tool_use", 
                            name=block.name, 
                            tool_id=block.id,
                            input=block.input
                        )
            
            elif isinstance(message, ResultMessage):
                yield sse_event("result",
                    total_cost=message.total_cost_usd,
                    usage=message.usage,
                    structured_output=message.structured_output
                )

    except Exception as e:
        yield sse_event("error", message=str(e))

    yield "data: [DONE]\n\n"


async def stream_conversation(session_id: str, prompt: str) -> AsyncGenerator[str, None]:
    """流式多轮对话"""
    # 获取或创建会话
    if session_id not in sessions:
        options = ClaudeAgentOptions(
            system_prompt="你是一个友好的助手，用中文回答问题。记住对话上下文，保持连贯性。",
            max_turns=10,
        )
        sessions[session_id] = ClaudeSDKClient(options=options)
        await sessions[session_id].__aenter__()

    client = sessions[session_id]
    
    yield sse_event("session", session_id=session_id, message="会话已连接")

    try:
        await client.query(prompt)
        
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        yield sse_event("text", content=block.text)
                    elif isinstance(block, ThinkingBlock):
                        yield sse_event("thinking", content=block.thinking)
            
            elif isinstance(message, ResultMessage):
                yield sse_event("result",
                    total_cost=message.total_cost_usd,
                    usage=message.usage
                )

    except Exception as e:
        yield sse_event("error", message=str(e))
        # 清理失败的会话
        if session_id in sessions:
            try:
                await sessions[session_id].__aexit__(None, None, None)
            except:
                pass
            del sessions[session_id]

    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    """单轮对话 API"""
    return StreamingResponse(
        stream_query(request.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversation")
async def conversation(request: ChatRequest):
    """多轮对话 API"""
    import uuid
    session_id = request.session_id or str(uuid.uuid4())
    
    return StreamingResponse(
        stream_conversation(session_id, request.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete("/session/{session_id}")
async def end_session(session_id: str):
    """结束会话"""
    if session_id in sessions:
        try:
            await sessions[session_id].__aexit__(None, None, None)
        except:
            pass
        del sessions[session_id]
        return {"status": "ok", "message": "会话已结束"}
    raise HTTPException(status_code=404, detail="会话不存在")


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "基础查询和多轮对话",
        "description": "演示 Claude Agent SDK 的 query() 和 ClaudeSDKClient 核心能力",
        "features": [
            "query() 单轮查询",
            "ClaudeSDKClient 多轮对话",
            "消息类型处理 (UserMessage, AssistantMessage, ResultMessage)",
            "流式响应",
        ],
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "单轮对话"},
            {"method": "POST", "path": "/conversation", "description": "多轮对话"},
            {"method": "DELETE", "path": "/session/{id}", "description": "结束会话"},
        ]
    }
