import json
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_ROOTS = [Path("./sandbox").resolve()]
AUDIT_LOG_PATH = Path("runs/permissions.log")

def _log_decision(action: str, raw_path: str, allowed: bool, reason: str) -> None:
    """Append every permission check to runs/permission.log as a JSON line."""
    AUDIT_LOG_PATH.parent.mkdir(exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "path": raw_path,
        "decision": "ALLOW" if allowed else "DENY",
        "reason": reason,
    }
    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

def check_path_allowed(raw_path: str, action: str = "read") -> Path:
    """
    Resolve raw_path and verify it sits inside ALLOWED_ROOTS.
    Logs the decision and raises PermissionError if outside.
    """
    target = Path(raw_path).resolve()

    for root in ALLOWED_ROOTS:
        if target.is_relative_to(root):
            _log_decision(action, raw_path, True, f"inside allowed root {root}")
            return target
    reason = f"path '{target}' is outside allowed roots {[str(r) for r in ALLOWED_ROOTS]}"
    _log_decision(action, raw_path, False, reason)
    raise PermissionError(reason)