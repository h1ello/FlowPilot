import json
from unittest.mock import Mock

import pytest

from flowpilot.agent import StepLimitError, Tool, ToolError, run_agent
from flowpilot.llm.exceptions import InvalidResponseError


def request(name="lookup", args='{"id": "A"}'):
    return {
        "role": "assistant",
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": name, "arguments": args},
            }
        ],
    }


def test_round_trip():
    model = Mock()
    model.tool_turn.side_effect = [request(), {"role": "assistant", "content": "Done"}]
    history = run_agent(model, "Find A", [Tool("lookup", "Find item", "id", str.lower)])
    assert history[2]["tool_call_id"] == "c1"
    assert json.loads(history[2]["content"]) == {"result": "a"}
    assert history[-1]["content"] == "Done"


@pytest.mark.parametrize(
    "turn",
    [
        request("send"),
        request(args="{"),
        request(args='{"id":0}'),
        request(args='{"id":"A","x":1}'),
        request(args='{"id":" "}'),
    ],
)
def test_invalid_calls_do_not_execute(turn):
    model, fn = Mock(), Mock()
    model.tool_turn.side_effect = [turn, {"role": "assistant", "content": "Stop"}]
    history = run_agent(model, "Find A", [Tool("lookup", "Find item", "id", fn)])
    fn.assert_not_called()
    assert "error" in json.loads(history[2]["content"])


def test_tool_failure_is_sanitized():
    model = Mock()
    model.tool_turn.side_effect = [request(), {"role": "assistant", "content": "Stop"}]
    fn = Mock(side_effect=ToolError("private details"))
    history = run_agent(model, "Find A", [Tool("lookup", "Find item", "id", fn)])
    assert json.loads(history[2]["content"]) == {"error": "Tool unavailable."}


def test_limit_and_duplicate_ids():
    model = Mock()
    model.tool_turn.return_value = request()
    with pytest.raises(StepLimitError):
        run_agent(model, "Find A", [], max_steps=2)
    assert model.tool_turn.call_count == 2
    model.tool_turn.return_value["tool_calls"] *= 2
    with pytest.raises(InvalidResponseError):
        run_agent(model, "Find A", [])


def test_third_identical_call_is_not_executed():
    model, fn = Mock(), Mock(return_value="ok")
    model.tool_turn.return_value = request()
    with pytest.raises(StepLimitError, match="Repeated"):
        run_agent(model, "Find A", [Tool("lookup", "Find item", "id", fn)])
    assert fn.call_count == 2
