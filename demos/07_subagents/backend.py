"""
Demo 7: 子代理 (Sub-agents)

演示 Claude Agent SDK 的子代理能力：
- 定义专门化的子代理
- 代理之间的任务委派
- 多代理协作
"""

import json
import os
from typing import Any, AsyncGenerator
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AgentDefinition,
    tool,
    create_sdk_mcp_server,
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo7", tags=["Demo 7: Sub-agents"])


# ===== 子代理工具 =====

@tool("search_web", "搜索网络信息", {"query": str})
async def search_web(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[搜索结果] 关于 '{args['query']}' 的信息..."}]}


@tool("analyze_data", "分析数据", {"data": str, "analysis_type": str})
async def analyze_data(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[分析结果] {args['analysis_type']} 分析完成"}]}


@tool("generate_report", "生成报告", {"topic": str, "format": str})
async def generate_report(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[报告] {args['topic']} ({args['format']} 格式)"}]}


@tool("translate_text", "翻译文本", {"text": str, "target_lang": str})
async def translate_text(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[翻译] -> {args['target_lang']}: {args['text']}"}]}


@tool("review_code", "代码审查", {"code": str, "language": str})
async def review_code(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[代码审查] {args['language']} 代码审查完成"}]}


@tool("optimize_code", "优化代码", {"code": str, "optimization_goal": str})
async def optimize_code(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[优化] 针对 {args['optimization_goal']} 优化完成"}]}


tools_server = create_sdk_mcp_server(
    name="tools",
    version="1.0.0",
    tools=[search_web, analyze_data, generate_report, translate_text, review_code, optimize_code]
)


# ===== 子代理定义 =====

AGENTS: dict[str, AgentDefinition] = {
    "researcher": AgentDefinition(
        description="研究员代理 - 负责搜索和收集信息",
        prompt="""你是一个专业的研究员。你的职责是：
1. 搜索和收集相关信息
2. 整理和验证数据
3. 提供准确的研究结果

使用 search_web 工具进行搜索，使用 analyze_data 进行数据分析。
保持客观和准确，引用来源。""",
        tools=["mcp__tools__search_web", "mcp__tools__analyze_data"],
        model="sonnet"
    ),
    "writer": AgentDefinition(
        description="写作代理 - 负责生成报告和文档",
        prompt="""你是一个专业的技术写作者。你的职责是：
1. 根据提供的信息撰写清晰的文档
2. 生成结构化的报告
3. 确保内容准确且易于理解

使用 generate_report 工具生成报告。
保持专业、清晰的写作风格。""",
        tools=["mcp__tools__generate_report"],
        model="sonnet"
    ),
    "translator": AgentDefinition(
        description="翻译代理 - 负责多语言翻译",
        prompt="""你是一个专业的翻译专家。你的职责是：
1. 准确翻译文本到目标语言
2. 保持原文的语气和风格
3. 处理专业术语和习语

使用 translate_text 工具进行翻译。
确保翻译准确且自然。""",
        tools=["mcp__tools__translate_text"],
        model="sonnet"
    ),
    "code_reviewer": AgentDefinition(
        description="代码审查代理 - 负责代码质量审查",
        prompt="""你是一个资深的代码审查专家。你的职责是：
1. 审查代码质量和风格
2. 发现潜在的 bug 和安全问题
3. 提供改进建议

使用 review_code 和 optimize_code 工具。
提供具体、可操作的反馈。""",
        tools=["mcp__tools__review_code", "mcp__tools__optimize_code"],
        model="sonnet"
    )
}


class ChatRequest(BaseModel):
    message: str
    agents: list[str] | None = None  # 启用的代理列表，None 表示全部


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_with_agents(
    prompt: str,
    enabled_agents: list[str] | None
) -> AsyncGenerator[str, None]:
    """带子代理的流式查询"""
    
    # 构建 env 字典
    env_vars = {}
    for key in ["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_MODEL"]:
        value = os.getenv(key)
        if value:
            env_vars[key] = value
    
    # stderr 回调函数
    stderr_logs = []
    def stderr_callback(msg: str):
        stderr_logs.append(msg)
        print(f"[CLI STDERR] {msg}")
    
    # 过滤启用的代理
    agents_config: dict[str, AgentDefinition] = {}
    if enabled_agents:
        agents_config = {k: v for k, v in AGENTS.items() if k in enabled_agents}
    else:
        agents_config = AGENTS

    # 收集所有代理的工具
    all_tools = set()
    for agent in agents_config.values():
        if agent.tools:
            all_tools.update(agent.tools)

    options = ClaudeAgentOptions(
        mcp_servers={"tools": tools_server},
        allowed_tools=list(all_tools),
        agents=agents_config,
        system_prompt="""你是一个任务协调者。根据用户的请求，你可以：
1. 直接回答简单问题
2. 委派任务给专门的子代理

可用的子代理：
- researcher: 搜索和研究信息
- writer: 撰写报告和文档
- translator: 翻译文本
- code_reviewer: 审查和优化代码

分析用户需求，选择合适的代理来完成任务。""",
        max_turns=15,
        env=env_vars,
        stderr=stderr_callback,
        extra_args={"debug-to-stderr": None},
    )

    yield sse_event("start", 
        enabled_agents=list(agents_config.keys()),
        available_tools=list(all_tools)
    )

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
        error_type = type(e).__name__
        
        if hasattr(e, 'exceptions'):
            sub_errors = [str(sub_e) for sub_e in e.exceptions]
            error_msg = "; ".join(sub_errors)
        
        # 特殊处理 ProcessTransport 错误
        if "ProcessTransport" in error_msg or "not ready for writing" in error_msg:
            error_msg = "CLI 进程通信错误。使用 MCP Server 和子代理功能需要稳定的进程通信，建议使用官方 Anthropic API。"
        
        print(f"[ERROR] {error_type}: {error_msg}")
        if stderr_logs:
            print("[ERROR] 最后 5 条 CLI 日志:")
            for log in stderr_logs[-5:]:
                print(f"  > {log}")
        
        yield sse_event("error", message=error_msg)

    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    """带子代理的对话 API"""
    return StreamingResponse(
        stream_with_agents(request.message, request.agents),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/agents")
async def get_agents():
    """获取可用代理列表"""
    return {
        "agents": {
            name: {
                "description": agent.description,
                "tools": agent.tools or [],
                "model": agent.model or "default"
            }
            for name, agent in AGENTS.items()
        }
    }


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "子代理 (Sub-agents)",
        "description": "演示如何定义和使用专门化的子代理进行任务委派和协作",
        "features": [
            "agents 配置定义子代理",
            "代理专门化 (description, prompt, tools)",
            "模型选择 (model)",
            "任务委派和协作",
            "多代理工作流",
        ],
        "available_agents": list(AGENTS.keys()),
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "带子代理的对话"},
            {"method": "GET", "path": "/agents", "description": "获取代理列表"},
        ]
    }
