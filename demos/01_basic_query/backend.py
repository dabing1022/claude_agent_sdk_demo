"""
Demo 1: 基础查询和多轮对话 (Basic Query & Multi-turn Conversation)

演示 Claude Agent SDK 的核心能力：
- query() 函数进行基础查询
- ClaudeSDKClient 进行有状态的多轮对话
- 处理各种消息类型
"""

import json
import os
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
    """流式查询 - 单轮对话
    
    注意: Claude Agent SDK 通过 Claude Code CLI 工作，需要真正的 Anthropic API Key。
    不支持 OpenAI 兼容接口（如 DeepSeek）。
    
    环境变量配置方式：
    1. 设置 ANTHROPIC_API_KEY（必须是 Anthropic 官方 API Key）
    2. 可选：设置 ANTHROPIC_MODEL 指定模型
    3. 或者：配置 ~/.claude/settings.json
    """
    # 构建 env 字典 - 传递所有相关的环境变量以便调试
    env_vars = {}
    env_keys = [
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_MODEL",
    ]
    for key in env_keys:
        value = os.getenv(key)
        if value:
            env_vars[key] = value
    
    # 详细的 Debug 信息
    print("=" * 60)
    print("[Claude Agent SDK] 环境变量配置:")
    for key in env_keys:
        val = env_vars.get(key)
        if val:
            # 隐藏敏感信息
            if "KEY" in key or "TOKEN" in key:
                display_val = val[:10] + "..." if len(val) > 10 else val
            else:
                display_val = val
            print(f"  {key}: {display_val}")
        else:
            print(f"  {key}: <未设置>")
    print("=" * 60)
    
    api_key_set = bool(env_vars.get("ANTHROPIC_API_KEY") or env_vars.get("ANTHROPIC_AUTH_TOKEN"))
    base_url = env_vars.get("ANTHROPIC_BASE_URL")
    
    if base_url and "anthropic.com" not in base_url:
        print(f"[WARNING] ANTHROPIC_BASE_URL 设置为非官方 API: {base_url}")
        print("[WARNING] Claude Agent SDK 可能不支持此 API，建议使用官方 Anthropic API")
    
    if not api_key_set:
        yield sse_event("error", message="未设置 ANTHROPIC_API_KEY 或 ANTHROPIC_AUTH_TOKEN。")
        yield "data: [DONE]\n\n"
        return
    
    # stderr 回调函数 - 捕获 CLI 的所有输出
    stderr_logs = []
    def stderr_callback(msg: str):
        stderr_logs.append(msg)
        print(f"[CLI STDERR] {msg}")
    
    options = ClaudeAgentOptions(
        system_prompt="你是一个友好的助手，用中文回答问题。保持回答简洁有帮助。",
        max_turns=5,
        env=env_vars,
        stderr=stderr_callback,
        # 启用调试模式获取更多日志
        extra_args={"debug-to-stderr": None},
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

    except BaseException as e:
        # 处理 ExceptionGroup（Python 3.11+ TaskGroup 异常）
        error_msg = str(e)
        error_type = type(e).__name__
        
        if hasattr(e, 'exceptions'):
            sub_errors = [str(sub_e) for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        
        # 特殊处理 ProcessTransport 错误
        if "ProcessTransport" in error_msg or "not ready for writing" in error_msg:
            error_msg = "CLI 进程通信错误，请稍后重试。这可能是由于进程初始化未完成或意外终止。"
        
        print(f"[ERROR] 异常类型: {error_type}")
        print(f"[ERROR] 异常信息: {error_msg}")
        
        # 如果有 stderr 日志，也输出
        if stderr_logs:
            print(f"[ERROR] CLI stderr 日志共 {len(stderr_logs)} 条:")
            for log in stderr_logs[-10:]:  # 只显示最后10条
                print(f"  > {log}")
        
        # 提供更详细的错误信息
        if "authentication" in error_msg.lower() or "401" in error_msg or "403" in error_msg:
            error_msg += " (认证失败，请检查 API Key 是否正确)"
        elif "timeout" in error_msg.lower() or "connection" in error_msg.lower():
            error_msg += " (连接超时，可能是 API 地址不正确或网络问题)"
        
        yield sse_event("error", message=error_msg, stderr_logs=stderr_logs[-5:] if stderr_logs else [])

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

    except BaseException as e:
        # 处理 ExceptionGroup（Python 3.11+ TaskGroup 异常）
        error_msg = str(e)
        error_type = type(e).__name__
        
        if hasattr(e, 'exceptions'):
            sub_errors = [str(sub_e) for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        
        # 特殊处理 ProcessTransport 错误
        if "ProcessTransport" in error_msg or "not ready for writing" in error_msg:
            error_msg = "CLI 进程通信错误，请稍后重试。"
        
        print(f"[ERROR] {error_type}: {error_msg}")
        yield sse_event("error", message=error_msg, error_type=error_type)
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
