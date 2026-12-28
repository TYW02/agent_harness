# Architecture — Local File Research Agent Harness

## Loop Diagram

```text
user prompt
    │
    ▼
[session.py] load/seed messages + compact if > threshold
    │
    ▼
[harness.py] guard checks (timeout, token budget)
    │
    ▼
LLM call (with retry & exponential backoff on 429/503)
    │
    ├── no tool_calls ──► append assistant msg ──► save trace & session ──► return
    │
    ▼
[harness.py] loop detector (3 identical calls → stop)
    │
    ▼
[TOOL_MAP] execute_tool(name, raw_args)
    │
    ▼
[permissions.py] Path.resolve() + is_relative_to(./sandbox) + audit log
    │
    ▼
append tool observation ──► repeat
```
