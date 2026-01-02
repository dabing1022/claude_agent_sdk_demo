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


class ChatService:
    """聊天服务，封装与 LLM 的交互逻辑"""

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

    def __init__(self):
        self.model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        api_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
        base_url = os.getenv("ANTHROPIC_BASE_URL")
        self.client = anthropic.AsyncAnthropic(api_key=api_key, base_url=base_url)

    def _execute_tool(self, name: str, input_data: dict[str, Any]) -> str:
        a, b = input_data.get("a", 0), input_data.get("b", 0)
        match name:
            case "add":
                return f"{a} + {b} = {a + b}"
            case "multiply":
                return f"{a} × {b} = {a * b}"
            case "divide":
                return "Error: Division by zero" if b == 0 else f"{a} ÷ {b} = {a / b}"
            case _:
                return f"Unknown tool: {name}"

    @staticmethod
    def _sse(event_type: str, **data) -> str:
        return f"data: {json.dumps({'type': event_type, **data})}\n\n"

    async def stream(self, prompt: str) -> AsyncGenerator[str, None]:
        messages: list[dict] = [{"role": "user", "content": prompt}]

        while True:
            async with self.client.messages.stream(
                model=self.model, max_tokens=1024, tools=self.TOOLS, messages=messages
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_delta" and hasattr(event.delta, "text"):
                        yield self._sse("text_delta", content=event.delta.text)

                response = await stream.get_final_message()

            if response.stop_reason != "tool_use":
                break

            # 处理工具调用
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue

                yield self._sse("tool_use", name=block.name, input=block.input)
                result = self._execute_tool(block.name, block.input)
                yield self._sse("tool_result", name=block.name, result=result)

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

        yield "data: [DONE]\n\n"


# FastAPI 应用
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

chat_service = ChatService()


class ChatRequest(BaseModel):
    message: str


@app.post("/api/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(
        chat_service.stream(request.message),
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

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
