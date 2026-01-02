"""
Claude Agent SDK Demo Server

统一的服务器入口，整合所有 demo 的路由
"""

import importlib.util
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from dotenv import load_dotenv

load_dotenv()

# 创建 FastAPI 应用
app = FastAPI(
    title="Claude Agent SDK Demos",
    description="演示 Claude Agent SDK 的各种能力",
    version="1.0.0"
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 动态导入各个 demo 的路由

def load_demo_router(demo_path: str, name: str):
    """动态加载 demo 路由"""
    spec = importlib.util.spec_from_file_location(name, demo_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module.router

demos_dir = Path(__file__).parent / "demos"

demo1_router = load_demo_router(demos_dir / "01_basic_query" / "backend.py", "demo1")
demo2_router = load_demo_router(demos_dir / "02_custom_tools" / "backend.py", "demo2")
demo3_router = load_demo_router(demos_dir / "03_hooks" / "backend.py", "demo3")
demo4_router = load_demo_router(demos_dir / "04_permission" / "backend.py", "demo4")
demo5_router = load_demo_router(demos_dir / "05_streaming" / "backend.py", "demo5")
demo6_router = load_demo_router(demos_dir / "06_structured_output" / "backend.py", "demo6")
demo7_router = load_demo_router(demos_dir / "07_subagents" / "backend.py", "demo7")

# 注册路由
app.include_router(demo1_router)
app.include_router(demo2_router)
app.include_router(demo3_router)
app.include_router(demo4_router)
app.include_router(demo5_router)
app.include_router(demo6_router)
app.include_router(demo7_router)


# Demo 信息
DEMOS = [
    {
        "id": 1,
        "name": "基础查询和多轮对话",
        "description": "query() 和 ClaudeSDKClient 核心能力",
        "icon": "🚀",
        "path": "/demo/1",
        "api": "/api/demo1",
        "color": "#58a6ff"
    },
    {
        "id": 2,
        "name": "自定义工具",
        "description": "@tool 装饰器和 MCP Server",
        "icon": "🔧",
        "path": "/demo/2",
        "api": "/api/demo2",
        "color": "#ff8f40"
    },
    {
        "id": 3,
        "name": "Hooks 钩子",
        "description": "PreToolUse / PostToolUse 钩子",
        "icon": "🪝",
        "path": "/demo/3",
        "api": "/api/demo3",
        "color": "#f7768e"
    },
    {
        "id": 4,
        "name": "权限控制",
        "description": "can_use_tool 权限回调",
        "icon": "🔐",
        "path": "/demo/4",
        "api": "/api/demo4",
        "color": "#10b981"
    },
    {
        "id": 5,
        "name": "流式消息处理",
        "description": "消息类型和内容块处理",
        "icon": "🌊",
        "path": "/demo/5",
        "api": "/api/demo5",
        "color": "#4ec9b0"
    },
    {
        "id": 6,
        "name": "结构化输出",
        "description": "JSON Schema 结构化响应",
        "icon": "📋",
        "path": "/demo/6",
        "api": "/api/demo6",
        "color": "#cba6f7"
    },
    {
        "id": 7,
        "name": "子代理",
        "description": "专门化子代理和任务委派",
        "icon": "🤖",
        "path": "/demo/7",
        "api": "/api/demo7",
        "color": "#818cf8"
    },
]


@app.get("/")
async def home():
    """主页"""
    return FileResponse(Path(__file__).parent / "demos" / "index.html")


@app.get("/demo/{demo_id}")
async def get_demo(demo_id: int):
    """获取特定 demo 的前端页面"""
    demo_paths = {
        1: "01_basic_query",
        2: "02_custom_tools",
        3: "03_hooks",
        4: "04_permission",
        5: "05_streaming",
        6: "06_structured_output",
        7: "07_subagents",
    }
    
    if demo_id not in demo_paths:
        return HTMLResponse("<h1>Demo not found</h1>", status_code=404)
    
    frontend_path = Path(__file__).parent / "demos" / demo_paths[demo_id] / "frontend.html"
    if not frontend_path.exists():
        return HTMLResponse("<h1>Frontend not found</h1>", status_code=404)
    
    return FileResponse(frontend_path)


@app.get("/api/demos")
async def list_demos():
    """获取所有 demo 列表"""
    return {"demos": DEMOS}


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "demos_count": len(DEMOS)}


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=True)
