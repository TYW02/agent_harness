import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import harness


def _fake_response(content=None, tool_calls=None):
    """Build a minimal fake OpenAI chat completion response."""
    msg = SimpleNamespace(
        role="assistant",
        content=content,
        tool_calls=tool_calls,
        model_dump=lambda exclude_none=True: {
            "role": "assistant",
            "content": content,
            "tool_calls": [tc.model_dump() for tc in tool_calls] if tool_calls else None,
        },
    )
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _fake_tool_call(call_id: str, name: str, arguments: str):
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=name, arguments=arguments),
        model_dump=lambda: {
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": arguments},
        },
    )


def test_tool_errors_return_observations():
    assert "unknown tool" in harness.execute_tool("nope", "{}")
    assert "invalid JSON" in harness.execute_tool("calculator", "{bad")
    assert "invalid arguments" in harness.execute_tool("calculator", '{"wrong": "2+2"}')
    assert harness.execute_tool("calculator", '{"expr": "2+2"}') == "4"


def test_loop_terminates_after_tool_call(monkeypatch, tmp_path):
    monkeypatch.setattr(harness, "RUNS_DIR", tmp_path)

    mock_create = MagicMock(side_effect=[
        _fake_response(tool_calls=[_fake_tool_call("c1", "calculator", '{"expr": "2+2"}')]),
        _fake_response(content="The answer is 4."),
    ])
    monkeypatch.setattr(harness.client.chat.completions, "create", mock_create)

    result = harness.run_agent("what is 2+2", max_steps=5)
    assert result == "The answer is 4."
    assert mock_create.call_count == 2
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_max_steps_stops_loop(monkeypatch, tmp_path):
    monkeypatch.setattr(harness, "RUNS_DIR", tmp_path)

    # Model keeps calling calculator forever
    mock_create = MagicMock(
        return_value=_fake_response(
            tool_calls=[_fake_tool_call("c1", "calculator", '{"expr": "1+1"}')]
        )
    )
    monkeypatch.setattr(harness.client.chat.completions, "create", mock_create)

    result = harness.run_agent("loop forever", max_steps=3)
    assert "max_steps (3)" in result
    assert mock_create.call_count == 3