# Claude Agent SDK + Context7 MCP Demo

A minimal Python demo that uses the Claude Agent SDK with the Context7 MCP server to fetch docs.

## Requirements

- Python 3.12.11
- `ANTHROPIC_API_KEY` set in your environment
- Optional: `CONTEXT7_API_KEY` for higher Context7 limits

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install .
```

## Run

```bash
claude-context7-demo
```

If you prefer:

```bash
python main.py
```

## Frontend demo

```bash
cd frontend
pnpm install
pnpm dev
```
