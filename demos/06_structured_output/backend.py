"""
Demo 6: 结构化输出 (Structured Outputs)

演示 Claude Agent SDK 的结构化输出能力：
- JSON Schema 定义输出格式
- 强类型响应
- 数据提取和解析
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
    AssistantMessage,
    ResultMessage,
    TextBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo6", tags=["Demo 6: Structured Output"])


# 预定义的 JSON Schema
SCHEMAS = {
    "person": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "人物姓名"},
                "age": {"type": "integer", "description": "年龄"},
                "occupation": {"type": "string", "description": "职业"},
                "skills": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "技能列表"
                },
                "contact": {
                    "type": "object",
                    "properties": {
                        "email": {"type": "string"},
                        "phone": {"type": "string"}
                    }
                }
            },
            "required": ["name", "age", "occupation"]
        }
    },
    "product": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "产品名称"},
                "category": {"type": "string", "description": "产品类别"},
                "price": {"type": "number", "description": "价格"},
                "currency": {"type": "string", "enum": ["CNY", "USD", "EUR"]},
                "features": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "产品特性"
                },
                "specifications": {
                    "type": "object",
                    "additionalProperties": {"type": "string"}
                },
                "inStock": {"type": "boolean"},
                "rating": {"type": "number", "minimum": 0, "maximum": 5}
            },
            "required": ["name", "category", "price"]
        }
    },
    "article_summary": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "文章标题"},
                "summary": {"type": "string", "description": "摘要"},
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "关键词"
                },
                "sentiment": {
                    "type": "string",
                    "enum": ["positive", "negative", "neutral"],
                    "description": "情感倾向"
                },
                "topics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "主题分类"
                },
                "readingTime": {"type": "integer", "description": "预计阅读时间(分钟)"}
            },
            "required": ["title", "summary", "keywords", "sentiment"]
        }
    },
    "code_review": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "overallScore": {"type": "integer", "minimum": 1, "maximum": 10},
                "issues": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "severity": {"type": "string", "enum": ["critical", "major", "minor", "suggestion"]},
                            "line": {"type": "integer"},
                            "description": {"type": "string"},
                            "suggestion": {"type": "string"}
                        }
                    }
                },
                "strengths": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "improvements": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "securityConcerns": {"type": "boolean"},
                "performanceOptimizations": {
                    "type": "array",
                    "items": {"type": "string"}
                }
            },
            "required": ["overallScore", "issues", "strengths"]
        }
    },
    "task_extraction": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                            "dueDate": {"type": "string", "format": "date"},
                            "assignee": {"type": "string"},
                            "status": {"type": "string", "enum": ["todo", "in_progress", "done"]}
                        },
                        "required": ["title", "priority"]
                    }
                },
                "totalCount": {"type": "integer"},
                "highPriorityCount": {"type": "integer"}
            },
            "required": ["tasks", "totalCount"]
        }
    }
}


class ChatRequest(BaseModel):
    message: str
    schema_type: str = "person"
    custom_schema: dict | None = None


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_structured(
    prompt: str,
    schema_type: str,
    custom_schema: dict | None
) -> AsyncGenerator[str, None]:
    """结构化输出的流式查询"""
    
    # 获取 schema
    output_format = custom_schema or SCHEMAS.get(schema_type, SCHEMAS["person"])
    
    options = ClaudeAgentOptions(
        output_format=output_format,
        system_prompt=f"""你是一个数据提取助手。根据用户的输入，提取相关信息并以指定的 JSON 格式返回。
确保输出严格符合 schema 定义。如果某些字段无法从输入中提取，可以合理推断或使用默认值。

当前使用的 Schema 类型: {schema_type}""",
        max_turns=5,
    )

    yield sse_event("start", 
        schema_type=schema_type,
        schema=output_format.get("schema", {})
    )

    try:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        yield sse_event("text", content=block.text)

            elif isinstance(message, ResultMessage):
                yield sse_event("result",
                    total_cost=message.total_cost_usd,
                    usage=message.usage,
                    structured_output=message.structured_output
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
    """结构化输出对话 API"""
    return StreamingResponse(
        stream_structured(request.message, request.schema_type, request.custom_schema),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/schemas")
async def get_schemas():
    """获取可用的 Schema 列表"""
    return {
        "schemas": {
            name: {
                "description": _get_schema_description(name),
                "schema": schema["schema"]
            }
            for name, schema in SCHEMAS.items()
        }
    }


def _get_schema_description(name: str) -> str:
    descriptions = {
        "person": "人物信息提取",
        "product": "产品信息提取",
        "article_summary": "文章摘要生成",
        "code_review": "代码审查报告",
        "task_extraction": "任务提取"
    }
    return descriptions.get(name, "未知")


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "结构化输出 (Structured Outputs)",
        "description": "演示如何使用 JSON Schema 定义输出格式，获取结构化的响应数据",
        "features": [
            "JSON Schema 定义输出格式",
            "强类型响应验证",
            "复杂嵌套对象支持",
            "数组和枚举类型支持",
            "自定义 Schema 支持",
        ],
        "available_schemas": list(SCHEMAS.keys()),
        "endpoints": [
            {"method": "POST", "path": "/chat", "description": "结构化输出对话"},
            {"method": "GET", "path": "/schemas", "description": "获取可用 Schema"},
        ]
    }
