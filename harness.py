from __future__ import annotations
import argparse
import os
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from openai import (
    OpenAI,
    RateLimitError,
    InternalServerError,
    APIConnectionError,
    APITimeoutError,
)

from file_tools import (
    list_files,
    read_file,
    grep_search,
    write_files,
    LIST_FILES_SCHEMA,
    READ_FILE_SCHEMA,
    GREP_SEARCH_SCHEMA,
    WRITE_FILE_SCHEMA
)

from session import load_session, save_session, compact_messages, estimate_tokens

from calc_tool import calculator, TOOL_SCHEMA

load_dotenv()

client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

RUNS_DIR = Path("runs")

TOOL_MAP = {
    "calculator": {"schema": TOOL_SCHEMA, "fn": calculator,},
    "list_files": {"schema": LIST_FILES_SCHEMA, "fn": list_files},
    "read_file": {"schema": READ_FILE_SCHEMA, "fn": read_file},
    "grep_search": {"schema": GREP_SEARCH_SCHEMA, "fn": grep_search},
    "write_file": {"schema": WRITE_FILE_SCHEMA, "fn": write_files},
}

TRANSIENT_ERRORS = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)

def call_model_with_retry(messages: list[dict], tools: list[dict], max_retries: int = 3):
    """Call the LLM with exponential backoff on transient errors (429/503/network)."""
    for attempt in range(1, max_retries + 1):
        try:
            return client.chat.completions.create(
                model="gemini-3.8-flash", # gemini-2.5-flash-lite
                temperature=0,
                messages=messages,
                tools=tools,
                tool_choice="auto",
            )
        except RateLimitError as e:
            if attempt == max_retries:
                raise RuntimeError(f"API failed after {max_retries} attempts: {e}")
            wait_s = 40
            print(f"[retry {attempt}/{max_retries}] rate limited (429); waiting {wait_s}s...")
            time.sleep(wait_s)
        except TRANSIENT_ERRORS as e:
            if attempt == max_retries:
                raise RuntimeError(f"API failed after {max_retries} attemps: {e}")
            wait_s = 2 ** (attempt - 1)
            print(f"[retry {attempt}/{max_retries}] transient error ({type(e).__name__}); waiting {wait_s}s...")
            time.sleep(wait_s)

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

def run_agent(
        user_input: str, 
        max_steps: int = 5,
        session_id: str | None = None,
        token_budget: int = 8000,
        timeout_s: int = 120,
        tools_used: list[str] = [],
        steps_taken = 0,
        return_metrics = False
    ) -> str:
    run_id = uuid.uuid4().hex[:8]
    timestamp = datetime.now(timezone.utc).isoformat()
    start_time = time.time()

    session = load_session(session_id) if session_id else load_session(run_id)
    messages = session["messages"]

    if not messages:
        messages.append({
            "role": "system",
            "content": (
                "You are a helpful local file research assistant. "
                "Use your tools to inspect files before answering, and cite file paths and line numbers when relevant."
            ),
        })

    messages.append({"role": "user", "content": user_input})

    call_counts: dict[tuple[str, str], int] = {}

    for step in range(1, max_steps + 1):
        steps_taken = step
        elapsed = time.time() - start_time
        if elapsed > timeout_s:
            msg_out = f"Stopped: run exceeded timeout of {timeout_s}s (elapsed {elapsed:.1f}s)."
            save_trace(run_id, timestamp, messages)
            save_session(session)
            if return_metrics:
                return {
                    "run_id": run_id,
                    "answer": msg_out,
                    "steps": steps_taken,
                    "tokens": estimate_tokens(messages),
                    "tools_used": tools_used
                }
            return msg_out

        messages = compact_messages(messages, client)
        session["messages"] = messages
        est_tokens = estimate_tokens(messages)
        if est_tokens > token_budget:
            msg_out = f"Stopped estimated token ({est_tokens}) exceeded budget ({token_budget})."
            save_trace(run_id, timestamp, messages)
            save_session(session)
            return msg_out

        print(f"\n--- Step {step}/{max_steps} (~{est_tokens} tokens) ---")

        try:
            response = call_model_with_retry(messages, get_tool_schemas())
        except RuntimeError as e:
            msg_out = f"Stopped: {e}"
            save_trace(run_id, timestamp, messages)
            save_session(session)
            if return_metrics:
                return {
                    "run_id": run_id,
                    "answer": msg_out,
                    "steps": steps_taken,
                    "tokens": estimate_tokens(messages),
                    "tools_used": tools_used,
                }
            return msg_out

        msg = response.choices[0].message


        if msg.content:
            print(f"Thought: {msg.content}")

        if not msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content or ""})
            save_trace(run_id, timestamp, messages)
            session_path = save_session(session)
            print(f"\n[session saved: {session_path}]")
            final_text =  msg.content or ""
            if return_metrics:
                return {
                    "run_id": run_id,
                    "answer": final_text,
                    "steps": steps_taken,
                    "tokens": est_tokens,
                    "tools_used": tools_used
                }
            return final_text

        messages.append(msg.model_dump(exclude_none=True))

        for tc in msg.tool_calls:
            name = tc.function.name
            tools_used.append(name)
            raw_args = tc.function.arguments

            sig = (name, raw_args)
            call_counts[sig] = call_counts.get(sig, 0) + 1
            if call_counts[sig] >= 3:
                msg_out = (
                    f"Stopped: detected loop - tool '{name}' called 3 times "
                    f"with identical arguments: {raw_args}"
                )
                save_trace(run_id, timestamp, messages)
                save_session(session)
                return msg_out 

            print(f"Action: {name}({raw_args})")
            result = execute_tool(name, raw_args)
            print(f"Observation: {result}")

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

        save_session(session)

    save_trace(run_id, timestamp, messages)
    save_session(session)
    return f"Stopped: reached max_steps ({max_steps}) without a final answer"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local file research agent harness")
    parser.add_argument("prompt", nargs="?", help="Question or task for the agent")
    parser.add_argument("--root", default="./sandbox", help="Allowed root directory")
    parser.add_argument("--session", default=None, help="Session ID to create or resume")
    parser.add_argument("--max-steps", type=int, default=8, help="Max loop iterations")
    parser.add_argument("--token-budget", type=int, default=8000, help="Token budget cap")
    parser.add_argument("--inspect", default=None, help="Inspect a saved trace by run_id")
    args = parser.parse_args()

    if args.inspect:
        inspect_trace(args.inspect)
    elif args.prompt:
        answer = run_agent(
            args.prompt,
            max_steps=args.max_steps,
            session_id=args.session,
            token_budget=args.token_budget,
        )
        print("\n=== Final Answer ===")
        print(answer)
    else:
        parser.print_help()