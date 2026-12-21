import os
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

from calc_tool import calculator, TOOL_SCHEMA

load_dotenv()

client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

RUNS_DIR = Path("runs")

TOOL_MAP = {
    "calculator": {
        "schema": TOOL_SCHEMA,
        "fn": calculator,
    },
}

def get_tool_schemas() -> list[dict]:
    """Return the list of JSON schemas to pass to the model."""
    return [entry["schema"] for entry in TOOL_MAP.values()]

def execute_tool(name: str, raw_args: str) -> str:
    """Safely parse arguments and run a registered tool. Always return a string."""
    if name not in TOOL_MAP:
        return f"Error: unknown tool '{name}'"

    try:
        args = json.loads(raw_args)
    except json.JSONDecodeError as e:
        return f"Error: invalid JSON arguments for '{name}': {e}"

    if not isinstance(args, dict):
        return f"Error: expected JSON object arguments for '{name}', got {type(args).__name__}"

    try:
        return str(TOOL_MAP[name]["fn"](**args))
    except TypeError as e:
        return f"Error: invalid arguments for '{name}': {e}"
    except Exception as e:
        return f"Error executing '{name}': {type(e).__name__}: {e}"

def save_trace(run_id: str, timestamp: str, messages: list[dict]) -> Path:
    """Save a run's full message history to runs/<run_id>.json."""
    RUNS_DIR.mkdir(exist_ok=True)
    trace = {
        "run_id": run_id,
        "timestamp": timestamp,
        "steps": [
            {
                "role": m.get("role"),
                "content": m.get("content"),
                "tool_calls": m.get("tool_calls"),
            }
            for m in messages
        ]
    }
    out_path = RUNS_DIR / f"{run_id}.json"
    out_path.write_text(json.dumps(trace, indent=2), encoding="utf-8")
    return out_path


def inspect_trace(run_id: str) -> None:
    """Pretty-print a saved trace from runs/<run_id>.json."""
    path = RUNS_DIR / f"{run_id}.json"
    if not path.exists():
        print(f"Trace not found: {path}")
        return

    trace = json.loads(path.read_text(encoding='utf-8'))
    print(f"=== Trace: {trace['run_id']} ({trace['timestamp']}) ===")
    for i, step in enumerate(trace["steps"]):
        role = step["role"]
        content = step.get("content")
        tool_calls = step.get("tool_calls")

        if tool_calls:
            calls = ", ".join(
                f"{tc['function']['name']}({tc['function']['arguments']})"
                for tc in tool_calls
            )
            print(f"[{i}] {role}: [tool_calls] {calls}")
        else:
            print(f"[{i}] {role}: {content}")

def run_agent(user_input: str, max_steps: int = 5) -> str:
    run_id = uuid.uuid4().hex[:8]
    timestamp = datetime.now(timezone.utc).isoformat()

    messages = [
        {"role": "system", "content": "You are a helpful assistant. Use tools when doing math."},
        {"role": "user", "content": user_input},
    ]

    for step in range(1, max_steps + 1):
        print(f"\n--- Step {step}/{max_steps} ---")
        response = client.chat.completions.create(
            model="gemini-3.8-flash",
            temperature=0,
            messages=messages,
            tools=get_tool_schemas(),
            tool_choice="auto",
        )

        msg = response.choices[0].message

        if msg.content:
            print(f"Thought: {msg.content}")

        if not msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content or ""})
            trace_path = save_trace(run_id, timestamp, messages)
            print(f"\n[trace saved: {trace_path}]")
            return msg.content or ""

        messages.append(msg.model_dump(exclude_none=True))

        for tc in msg.tool_calls:
            name = tc.function.name
            raw_args = tc.function.arguments
            print(f"Action: {name}({raw_args})")

            result = execute_tool(name, raw_args)
            print(f"Observation: {result}")

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    trace_path = save_trace(run_id, timestamp, messages)
    print(f"\n[trace saved: {trace_path}]")
    return f"Stopped: reached max_steps ({max_steps}) without a final answer"

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--inspect":
        inspect_trace(sys.argv[2])
    else:
        prompt = sys.argv[1] if len(sys.argv) > 1 else "(23*7+11)/4"
        answer = run_agent(prompt)
        print("=== Final Answer ===")
        print(answer)