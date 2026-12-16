"""Local MCP service. A dedicated review process can mint one mock escalation."""

import asyncio
import os

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from flowpilot.business import ARGUMENTS, read
from flowpilot.knowledge import search

server = Server("flowpilot-support")
approved = os.environ.get("FLOWPILOT_APPROVED_RUN")
operations = {"create_escalation": "run_id"} if approved else ARGUMENTS


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=name,
            description=f"Simulated support operation: {name}",
            inputSchema={
                "type": "object",
                "properties": {
                    key: {"type": "string", "minLength": 1, "maxLength": 500}
                },
                "required": [key],
                "additionalProperties": False,
            },
        )
        for name, key in operations.items()
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    key = operations.get(name)
    if not key or set(arguments) != {key}:
        raise ValueError("Unsupported operation.")
    value = arguments[key]
    if name == "create_escalation":
        if not approved or value != approved:
            raise ValueError("Approval required.")
        result = f"ESC-{value}"
    else:
        result = read(name, value)
    return [types.TextContent(type="text", text=result)]


async def main() -> None:
    if os.environ.get("FLOWPILOT_WARM_SEARCH") == "1":
        search("")
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
