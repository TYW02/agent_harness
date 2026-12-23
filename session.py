from __future__ import annotations
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


SESSIONS_DIR = Path("sessions")

def estimate_tokens(messages: list[dict]) -> int:
    """Rough token estimate (~4 characters per token) for budgeting and compaction."""
    total_chars = sum(len(json.dumps(m)) for m in messages)
    return total_chars // 4

def create_session(session_id: str | None = None) -> dict:
    """Create a fresh session dictionary."""
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": session_id or uuid.uuid4().hex[:8],
        "created_at": now,
        "updated_at": now,
        "messages": [],
        "metadata": {"files_touched": []},
    }

def load_session(session_id: str) -> dict:
    """Load an existing session from disk, or create a new one if it doesn't exist."""
    path = SESSIONS_DIR / f"{session_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return create_session(session_id)


def save_session(session: dict) -> Path:
    """Persist session state to sessions/<id>.json."""
    SESSIONS_DIR.mkdir(exist_ok=True)
    session["updated_at"] = datetime.now(timezone.utc).isoformat()
    out_path = SESSIONS_DIR / f"{session['id']}.json"
    out_path.write_text(json.dumps(session, indent=2), encoding="utf-8")
    return out_path

def compact_messages(
        messages: list[dict],
        client,
        model: str = "gemini-3.8-flash",
        keep_last: int = 4,
        max_tokens: int = 2000,
) -> list[dict]:
    """
    If estimated tokens exceed max_tokens, summarize older turns into a single 
    system note and keep the original system prompt + the last clean turns.
    """
    if estimate_tokens(messages) <= max_tokens:
        return messages

    # Need at least system + something older + keep_last
    if len(messages) <= keep_last + 2:
        return messages

    system_msg = messages[0]
    cut_index = len(messages) - keep_last

    while cut_index < len(messages) and messages[cut_index].get("role") != "user":
        cut_index += 1

    if cut_index <= 1:
        return messages

    old_chunk = messages[1: cut_index]
    recent_chunk = messages[cut_index:]

    summary_prompt = (
        "Summarize the following earlier conversation turns concisely. "
        "Preserve key facts, file paths read, tool results, and decisions made:\n\n"
        f"{json.dumps(old_chunk, indent=2)}"
    )

    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        messages=[{"role": "user", "content": summary_prompt}],
    )
    sumamry_text = resp.choices[0].message.content or "Earlier context summarized."

    summary_msg = {
        "role": "system",
        "content": f"[COMPACTED SUMMARY OF EARLIER TURNS]\n{sumamry_text}",
    }
    return [system_msg, summary_msg] + recent_chunk