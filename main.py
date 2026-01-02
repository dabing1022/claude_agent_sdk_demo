import json
import os
from typing import Any, AsyncGenerator

import anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 定义计算器工具
TOOLS = [
    {
        "name": "add",
        "description": "Add two numbers together",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "First number"},
                "b": {"type": "number", "description": "Second number"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "multiply",
        "description": "Multiply two numbers together",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "First number"},
                "b": {"type": "number", "description": "Second number"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "divide",
        "description": "Divide first number by second number",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "number", "description": "Numerator"},
                "b": {"type": "number", "description": "Denominator"},
            },
            "required": ["a", "b"],
        },
    },
]


def execute_tool(name: str, input_data: dict[str, Any]) -> str:
    """执行工具并返回结果"""
    a = input_data.get("a", 0)
    b = input_data.get("b", 0)

    if name == "add":
        result = a + b
        return f"{a} + {b} = {result}"
    elif name == "multiply":
        result = a * b
        return f"{a} × {b} = {result}"
    elif name == "divide":
        if b == 0:
            return "Error: Division by zero"
        result = a / b
        return f"{a} ÷ {b} = {result}"
    else:
        return f"Unknown tool: {name}"


class ChatRequest(BaseModel):
    message: str


async def stream_chat(prompt: str) -> AsyncGenerator[str, None]:
    client = anthropic.Anthropic()

    messages = [{"role": "user", "content": prompt}]

    # 第一次调用，可能会返回工具调用
    with client.messages.stream(
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        tools=TOOLS,
        messages=messages,
    ) as stream:
        collected_text = ""
        tool_uses = []

        for event in stream:
            if event.type == "content_block_delta":
                if hasattr(event.delta, "text"):
                    collected_text += event.delta.text
                    yield f"data: {json.dumps({'type': 'text_delta', 'content': event.delta.text})}\n\n"

            elif event.type == "content_block_start":
                if event.content_block.type == "tool_use":
                    tool_uses.append({
                        "id": event.content_block.id,
                        "name": event.content_block.name,
                        "input": {},
                    })
                    yield f"data: {json.dumps({'type': 'tool_start', 'name': event.content_block.name})}\n\n"

            elif event.type == "content_block_delta":
                if hasattr(event.delta, "partial_json") and tool_uses:
                    # 累积工具输入的 JSON
                    pass

        # 获取最终消息
        final_message = stream.get_final_message()

    # 检查是否需要执行工具
    if final_message.stop_reason == "tool_use":
        # 提取工具调用
        tool_use_blocks = [
            block for block in final_message.content if block.type == "tool_use"
        ]

        # 执行工具并收集结果
        tool_results = []
        for tool_block in tool_use_blocks:
            yield f"data: {json.dumps({'type': 'tool_use', 'name': tool_block.name, 'input': tool_block.input})}\n\n"

            result = execute_tool(tool_block.name, tool_block.input)

            yield f"data: {json.dumps({'type': 'tool_result', 'name': tool_block.name, 'result': result})}\n\n"

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tool_block.id,
                "content": result,
            })

        # 继续对话，让 Claude 基于工具结果生成回复
        messages.append({"role": "assistant", "content": final_message.content})
        messages.append({"role": "user", "content": tool_results})

        # 循环处理，直到不再需要工具调用
        while True:
            with client.messages.stream(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                tools=TOOLS,
                messages=messages,
            ) as stream:
                for event in stream:
                    if event.type == "content_block_delta":
                        if hasattr(event.delta, "text"):
                            yield f"data: {json.dumps({'type': 'text_delta', 'content': event.delta.text})}\n\n"

                final_message = stream.get_final_message()

            if final_message.stop_reason != "tool_use":
                break

            # 继续处理更多工具调用
            tool_use_blocks = [
                block for block in final_message.content if block.type == "tool_use"
            ]

            tool_results = []
            for tool_block in tool_use_blocks:
                yield f"data: {json.dumps({'type': 'tool_use', 'name': tool_block.name, 'input': tool_block.input})}\n\n"

                result = execute_tool(tool_block.name, tool_block.input)

                yield f"data: {json.dumps({'type': 'tool_result', 'name': tool_block.name, 'result': result})}\n\n"

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_block.id,
                    "content": result,
                })

            messages.append({"role": "assistant", "content": final_message.content})
            messages.append({"role": "user", "content": tool_results})

    yield "data: [DONE]\n\n"


@app.post("/api/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(
        stream_chat(request.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
