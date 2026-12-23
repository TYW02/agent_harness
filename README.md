# agent-harness

A minimal ReAct agent harness built from scratch (no frameworks) using the OpenAI Python SDK.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage (v0.2)

Research local files inside `./sandbox`:

```bash
python -m harness "Find where we mention permission in ./sandbox" --max-steps 8 --token-budget 8000
```
