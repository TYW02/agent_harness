from types import SimpleNamespace
from unittest.mock import MagicMock
import harness

tc = SimpleNamespace(
    id="c1",
    type="function",
    function=SimpleNamespace(name="calculator", arguments='{"expr":"1+1"}'),
    model_dump=lambda: {
        "id": "c1",
        "type": "function",
        "function": {"name": "calculator", "arguments": '{"expr":"1+1"}'},
    },
)
msg = SimpleNamespace(
    role="assistant",
    content=None,
    tool_calls=[tc],
    model_dump=lambda exclude_none=True: {
        "role": "assistant",
        "tool_calls": [tc.model_dump()],
    },
)

harness.client.chat.completions.create = MagicMock(
    return_value=SimpleNamespace(choices=[SimpleNamespace(message=msg)])
)

print("LOOP:", harness.run_agent("loop test", max_steps=6))
print("BUDGET:", harness.run_agent("budget test", token_budget=5))
print("TIMEOUT:", harness.run_agent("timeout test", timeout_s=-1))