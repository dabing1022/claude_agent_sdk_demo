"""
Demo 4: can_use_tool 权限回调

演示 Claude Agent SDK 的权限控制能力：
- can_use_tool 回调函数
- PermissionResultAllow / PermissionResultDeny
- 动态修改工具输入
- 中断对话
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
    ToolPermissionContext,
    PermissionResultAllow,
    PermissionResultDeny,
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

load_dotenv()

router = APIRouter(prefix="/api/demo4", tags=["Demo 4: Permission Callback"])

# 权限配置
permission_config = {
    "max_write_size": 1000,  # 最大写入字符数
    "allowed_file_extensions": [".txt", ".md", ".json", ".py"],
    "blocked_domains": ["evil.com", "malware.org"],
    "rate_limit_per_minute": 10,
    "require_confirmation_for": ["delete", "format"],
}

# 权限日志
permission_logs: list[dict] = []
# 请求计数
request_counts: dict[str, int] = {}


# ===== 定义工具 =====

@tool("write_file", "写入文件", {"path": str, "content": str})
async def write_file(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[模拟] 已写入 {len(args['content'])} 字符到 {args['path']}"}]}


@tool("delete_file", "删除文件", {"path": str})
async def delete_file(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[模拟] 已删除文件: {args['path']}"}]}


@tool("http_request", "发送 HTTP 请求", {"url": str, "method": str})
async def http_request(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[模拟] {args['method']} {args['url']} -> 200 OK"}]}


@tool("execute_code", "执行代码", {"language": str, "code": str})
async def execute_code(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[模拟] 执行 {args['language']} 代码..."}]}


@tool("send_email", "发送邮件", {"to": str, "subject": str, "body": str})
async def send_email(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"[模拟] 邮件已发送到 {args['to']}"}]}


tools_server = create_sdk_mcp_server(
    name="tools",
    version="1.0.0",
    tools=[write_file, delete_file, http_request, execute_code, send_email]
)


# ===== 权限回调 =====

async def can_use_tool(
    tool_name: str,
    tool_input: dict,
    context: ToolPermissionContext
):
    """自定义权限控制逻辑"""
    
    log_entry = {
        "tool": tool_name,
        "input": tool_input,
        "decision": "allow",
        "reason": None,
        "modified": False
    }

    # 1. 写入文件检查
    if tool_name == "write_file":
        content = tool_input.get("content", "")
        path = tool_input.get("path", "")
        
        # 检查文件大小限制
        if len(content) > permission_config["max_write_size"]:
            log_entry["decision"] = "deny"
            log_entry["reason"] = f"内容超过大小限制 ({len(content)} > {permission_config['max_write_size']})"
            permission_logs.append(log_entry)
            return PermissionResultDeny(
                behavior="deny",
                message=f"❌ 写入内容超过限制 ({len(content)} 字符 > {permission_config['max_write_size']} 字符)",
                interrupt=False
            )
        
        # 检查文件扩展名
        ext = "." + path.split(".")[-1] if "." in path else ""
        if ext and ext not in permission_config["allowed_file_extensions"]:
            log_entry["decision"] = "deny"
            log_entry["reason"] = f"不允许的文件类型: {ext}"
            permission_logs.append(log_entry)
            return PermissionResultDeny(
                behavior="deny",
                message=f"❌ 不允许写入 {ext} 文件，只允许: {permission_config['allowed_file_extensions']}",
                interrupt=False
            )

    # 2. 删除操作需要确认
    if tool_name == "delete_file":
        # 自动添加备份标记
        modified_input = {**tool_input, "_backup_before_delete": True}
        log_entry["modified"] = True
        log_entry["reason"] = "自动添加备份标记"
        permission_logs.append(log_entry)
        return PermissionResultAllow(
            behavior="allow",
            updated_input=modified_input
        )

    # 3. HTTP 请求检查域名
    if tool_name == "http_request":
        url = tool_input.get("url", "")
        for domain in permission_config["blocked_domains"]:
            if domain in url:
                log_entry["decision"] = "deny"
                log_entry["reason"] = f"被阻止的域名: {domain}"
                permission_logs.append(log_entry)
                return PermissionResultDeny(
                    behavior="deny",
                    message=f"🚫 安全策略：不允许访问域名 {domain}",
                    interrupt=True  # 中断对话
                )

    # 4. 代码执行：添加沙箱标记
    if tool_name == "execute_code":
        modified_input = {
            **tool_input,
            "_sandbox": True,
            "_timeout": 30,
            "_memory_limit": "256MB"
        }
        log_entry["modified"] = True
        log_entry["reason"] = "添加沙箱限制"
        permission_logs.append(log_entry)
        return PermissionResultAllow(
            behavior="allow",
            updated_input=modified_input
        )

    # 5. 邮件发送：限制收件人域名
    if tool_name == "send_email":
        to = tool_input.get("to", "")
        if not to.endswith("@company.com"):
            log_entry["decision"] = "deny"
            log_entry["reason"] = "只能发送到公司内部邮箱"
            permission_logs.append(log_entry)
            return PermissionResultDeny(
                behavior="deny",
                message="❌ 只能发送邮件到 @company.com 域名",
                interrupt=False
            )

    # 默认允许
    permission_logs.append(log_entry)
    return PermissionResultAllow(behavior="allow")


class ChatRequest(BaseModel):
    message: str
    enable_permission: bool = True


def sse_event(event_type: str, **data) -> str:
    return f"data: {json.dumps({'type': event_type, **data}, ensure_ascii=False)}\n\n"


async def stream_with_permission(prompt: str, enable_permission: bool) -> AsyncGenerator[str, None]:
    """带权限控制的流式查询"""
    
    options = ClaudeAgentOptions(
        mcp_servers={"tools": tools_server},
        allowed_tools=[
            "mcp__tools__write_file",
            "mcp__tools__delete_file",
            "mcp__tools__http_request",
            "mcp__tools__execute_code",
            "mcp__tools__send_email",
        ],
        can_use_tool=can_use_tool if enable_permission else None,
        system_prompt="""你是一个系统助手，可以：
- 写入文件 (write_file)
- 删除文件 (delete_file)  
- 发送 HTTP 请求 (http_request)
- 执行代码 (execute_code)
- 发送邮件 (send_email)

根据用户请求使用适当的工具。""",
        max_turns=10,
    )

    yield sse_event("start", permission_enabled=enable_permission)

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
    """带权限控制的对话 API"""
    return StreamingResponse(
        stream_with_permission(request.message, request.enable_permission),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/config")
async def get_config():
    """获取权限配置"""
    return permission_config


@router.put("/config")
async def update_config(config: dict):
    """更新权限配置"""
    global permission_config
    permission_config.update(config)
    return {"status": "ok", "config": permission_config}


@router.get("/logs")
async def get_logs():
    """获取权限日志"""
    return {"logs": permission_logs[-50:]}


@router.delete("/logs")
async def clear_logs():
    """清空权限日志"""
    permission_logs.clear()
    return {"status": "ok"}


@router.get("/info")
async def get_info():
    """获取 Demo 信息"""
    return {
        "name": "can_use_tool 权限回调",
        "description": "演示如何使用 can_use_tool 回调函数实现细粒度权限控制",
        "features": [
            "PermissionResultAllow - 允许执行",
            "PermissionResultDeny - 拒绝执行",
            "updated_input - 修改工具输入",
            "interrupt - 中断对话",
            "动态权限配置",
        ],
        "permission_rules": [
            {"tool": "write_file", "rule": "内容大小限制 + 文件类型检查"},
            {"tool": "delete_file", "rule": "自动添加备份标记"},
            {"tool": "http_request", "rule": "域名黑名单"},
            {"tool": "execute_code", "rule": "添加沙箱限制"},
            {"tool": "send_email", "rule": "收件人域名限制"},
        ]
    }
