import re
from pathlib import Path
from permissions import check_path_allowed

MAX_READ_BTYES = 20 * 1024

def list_files(path: str = "./sandbox") -> list[str]:
    """List all files recursively inside a directory"""
    root = check_path_allowed(path, action="list_files")
    if not root.exists():
        return [f"Error: path '{path}' does not exists."]
    if not root.is_dir():
        return [f"Error: '{path}' is not a directory."]
    return sorted(str(p) for p in root.rglob("*") if p.is_file())


def read_file(path: str) -> str:
    """Read a text file, truncating at 20 KB with a clear marker."""
    file_path = check_path_allowed(path, action="read_file")
    if not file_path.exists():
        return f"Error: file '{path}' does not exist."
    if not file_path.is_file():
        return f"Error: '{path}' is not a file."

    data = file_path.read_bytes()
    if len(data) > MAX_READ_BTYES:
        text = data[:MAX_READ_BTYES].decode("utf-8", errors="replace")
        return text + f"\n\n[TRUNCATED: file exceeds {MAX_READ_BTYES} bytes]"

    return data.decode("utf-8", errors="replace")

def grep_search(pattern: str, root: str = "./sandbox") -> list[dict]:
    """Search files under root for a regex/search pattern. Returns {file, line, text}."""
    root_path = check_path_allowed(root, action="grep_search")
    if not root_path.exists():
        return [{"error": f"root '{root}' does not exist."}]

    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        return [{"error": f"invalid regex '{pattern}': {e}"}]

    matches = []
    for p in sorted(root_path.rglob("*")):
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                matches.append({
                    "file": str(p),
                    "line": line_no,
                    "text": line.strip(),
                })
    return matches

def write_files(path: str, content:str) -> str:
    """Write text content to a file, creating parent directories if needed."""
    file_path = check_path_allowed(path, action="write_file")
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to '{path}'."

LIST_FILES_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_files",
        "description": "List all files recursively inside a directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path to list (e.g., './sandbox').",
                }
            },
            "required": ["path"],
        },
    },
}


READ_FILE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read the contents of a text file (capped at 20 KB).",
        "parameters": {
            "type": "string",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to read.",
                }
            },
            "required": ["path"],
        },
    },
}


GREP_SEARCH_SCHEMA = {
    "type": "function",
    "function": {
        "name": "grep_search",
        "description": "Search files under a root directory for a pattern and return matching lines with files and line number.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Text or regex pattern to search for (case-insensitive).",
                },
                "root": {
                    "type": "string",
                    "description": "Root directory to search inside (e.g., './sandbox').",
                },
            },
            "required": ["pattern", "root"],
        },
    },
}

WRITE_FILE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write text content to a file path.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to write.",
                },
                "content": {
                    "type": "string",
                    "description": "Text content to write into the file.",
                },
            },
            "required": ["path", "content"],
        },
    },
}

