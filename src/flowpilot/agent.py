"""Bounded function calling shared by the Python loop and the support graph."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from flowpilot.llm.exceptions import InvalidResponseError


class Model(Protocol):
    def tool_turn(self, messages: list[dict], tools: list[dict]) -> dict: ...


class ToolError(Exception):
    """A read-only tool could not return a result."""


class StepLimitError(Exception):
    """The model did not finish within the allowed number of turns."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    argument: str
    run: Callable[[str], str]

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {self.argument: {"type": "string"}},
                    "required": [self.argument],
                    "additionalProperties": False,
                },
            },
        }


def observe(call: dict, tools: dict[str, Tool]) -> dict:
    """Dispatch only allowlisted single-string functions and return safe errors."""
    function = call["function"]
    tool = tools.get(function["name"])
    try:
        args = json.loads(function["arguments"])
        if not tool or not isinstance(args, dict) or set(args) != {tool.argument}:
            raise ValueError
        value = args[tool.argument]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 500:
            raise ValueError
    except (ValueError, TypeError, RecursionError):
        result = {"error": "Unknown tool or invalid arguments."}
    else:
        try:
            result = {"result": tool.run(value.strip())}
        except ToolError:
            result = {"error": "Tool unavailable."}
    return {
        "role": "tool",
        "tool_call_id": call["id"],
        "content": json.dumps(result, ensure_ascii=False),
    }


def step(model: Model, messages: list[dict], tools: dict[str, Tool]) -> list[dict]:
    reply = model.tool_turn(messages, [tool.schema() for tool in tools.values()])
    calls = reply.get("tool_calls") or []
    if not calls:
        if not isinstance(reply.get("content"), str) or not reply["content"].strip():
            raise InvalidResponseError("Empty assistant turn.")
        return [reply]
    if len(calls) > 4:
        raise InvalidResponseError("Too many tool calls in one turn.")
    seen = set()
    for call in calls:
        fn = call.get("function") if isinstance(call, dict) else None
        if (
            not isinstance(fn, dict)
            or not isinstance(fn.get("name"), str)
            or not isinstance(call.get("id"), str)
            or not call["id"]
            or call["id"] in seen
            or call.get("type") != "function"
            or not isinstance(fn.get("arguments"), str)
        ):
            raise InvalidResponseError("Malformed tool call.")
        seen.add(call["id"])

    def fingerprint(call: dict) -> tuple:
        function = call["function"]
        raw = function["arguments"]
        try:
            raw = json.dumps(json.loads(raw), sort_keys=True)
        except (ValueError, RecursionError):
            pass
        return function["name"], raw

    previous = [
        fingerprint(call) for msg in messages for call in msg.get("tool_calls", [])
    ]
    for call in calls:
        key = fingerprint(call)
        if previous.count(key) >= 2:
            raise StepLimitError("Repeated tool call.")
        previous.append(key)
    return [reply, *(observe(call, tools) for call in calls)]


def run_agent(
    model: Model, prompt: str, tools: list[Tool], *, max_steps: int = 5
) -> list[dict]:
    """Return the full conversation for inspection, including tool observations."""
    registry = {tool.name: tool for tool in tools}
    messages = [{"role": "user", "content": prompt}]
    for _ in range(max_steps):
        messages.extend(step(model, messages, registry))
        if messages[-1]["role"] == "assistant":
            return messages
    raise StepLimitError("Agent step limit reached.")
