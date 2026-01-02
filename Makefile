.PHONY: help install serve main dev frontend clean lint format

# 默认目标
.DEFAULT_GOAL := help

# 颜色定义
CYAN := \033[36m
GREEN := \033[32m
YELLOW := \033[33m
RESET := \033[0m

## help: 显示帮助信息
help:
	@echo ""
	@echo "$(CYAN)Claude Agent SDK Demos$(RESET)"
	@echo ""
	@echo "$(GREEN)可用命令:$(RESET)"
	@echo "  $(YELLOW)make install$(RESET)    安装项目依赖"
	@echo "  $(YELLOW)make serve$(RESET)      启动 Demo 服务 (server.py, 端口 8000)"
	@echo "  $(YELLOW)make main$(RESET)       启动原始后端 (main.py, 端口 8000)"
	@echo "  $(YELLOW)make frontend$(RESET)   启动原始前端 (Vite, 端口 5173)"
	@echo "  $(YELLOW)make dev$(RESET)        开发模式启动 (热重载)"
	@echo "  $(YELLOW)make clean$(RESET)      清理缓存文件"
	@echo "  $(YELLOW)make lint$(RESET)       运行代码检查"
	@echo ""
	@echo "$(GREEN)Demo 列表:$(RESET)"
	@echo "  1. 基础查询和多轮对话"
	@echo "  2. 自定义工具 (MCP Server)"
	@echo "  3. Hooks 钩子"
	@echo "  4. 权限控制 (can_use_tool)"
	@echo "  5. 流式消息处理"
	@echo "  6. 结构化输出"
	@echo "  7. 子代理"
	@echo ""

## install: 安装项目依赖
install:
	@echo "$(CYAN)正在安装依赖...$(RESET)"
	uv sync
	@echo "$(GREEN)✓ 依赖安装完成$(RESET)"

## serve: 启动 Demo 服务 (server.py)
serve:
	@echo "$(CYAN)启动 Claude Agent SDK Demos...$(RESET)"
	@echo "$(GREEN)访问 http://localhost:8000$(RESET)"
	uv run python server.py

## main: 启动原始后端 (main.py)
main:
	@echo "$(CYAN)启动原始后端 (main.py)...$(RESET)"
	@echo "$(GREEN)API: http://localhost:8000$(RESET)"
	@echo "$(YELLOW)提示: 在另一个终端运行 'make frontend' 启动前端$(RESET)"
	uv run python main.py

## frontend: 启动原始前端 (Vite)
frontend:
	@echo "$(CYAN)启动原始前端 (Vite)...$(RESET)"
	@echo "$(GREEN)访问 http://localhost:5173$(RESET)"
	cd frontend && pnpm dev

## dev: 开发模式启动 (热重载)
dev:
	@echo "$(CYAN)开发模式启动...$(RESET)"
	@echo "$(GREEN)访问 http://localhost:8000$(RESET)"
	uv run uvicorn server:app --reload --host 0.0.0.0 --port 8000

## clean: 清理缓存文件
clean:
	@echo "$(CYAN)清理缓存文件...$(RESET)"
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	@echo "$(GREEN)✓ 清理完成$(RESET)"

## lint: 运行代码检查
lint:
	@echo "$(CYAN)运行代码检查...$(RESET)"
	uv run ruff check .
	@echo "$(GREEN)✓ 检查完成$(RESET)"

## format: 格式化代码
format:
	@echo "$(CYAN)格式化代码...$(RESET)"
	uv run ruff format .
	@echo "$(GREEN)✓ 格式化完成$(RESET)"
