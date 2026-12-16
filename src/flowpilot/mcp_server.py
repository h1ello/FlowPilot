"""Local, read-only MCP server for a fictional service status board."""

import asyncio

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

server = Server("flowpilot-status")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="service_status",
            description="Look up the fictional login service status.",
            inputSchema={
                "type": "object",
                "properties": {"service": {"type": "string", "enum": ["login"]}},
                "required": ["service"],
                "additionalProperties": False,
            },
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name != "service_status" or arguments != {"service": "login"}:
        raise ValueError("Unsupported status lookup.")
    return [
        types.TextContent(type="text", text="[INC-42] 登录服务异常，工程师正在排查。")
    ]


async def main() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
