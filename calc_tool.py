def calculator(expr: str) -> str:
    """Evaluate a simple math expression and return the result as a string."""
    # Only allow digits, spaces, and basic math symbols
    allowed = "0123456789+-*/(). "
    if not all(ch in allowed for ch in expr):
        return "Error: only basic math characters are allowed."
    try:
        return str(eval(expr))
    except Exception as e:
        return f"Error: {e}"


TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "calculator",
        "description": "Evaluate a basic arithmetic expression (e.g., '(23*7+11)/4')",
        "parameters": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "The arithmetic expression to evaluate.",
                }
            },
            "required": ["expr"]
        },
    },
}

