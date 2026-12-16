"""Allowlist one read-only operation on the bundled local MCP server."""

import asyncio
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from flowpilot.agent import ToolError


async def _lookup(service: str) -> str:
    with TemporaryDirectory() as workdir:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-X", "utf8", "-m", "flowpilot.mcp_server"],
            env={"PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            cwd=workdir,
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            available = await session.list_tools()
            if not any(tool.name == "service_status" for tool in available.tools):
                raise ToolError("Status tool missing.")
            reply = await session.call_tool("service_status", {"service": service})
            if (
                reply.isError
                or not reply.content
                or not isinstance(reply.content[0], TextContent)
            ):
                raise ToolError("Invalid status reply.")
            return reply.content[0].text


def service_status(service: str) -> str:
    try:
        return asyncio.run(asyncio.wait_for(_lookup(service), timeout=20))
    except Exception:
        # SDK transport failures can also arrive as nested exception groups.
        raise ToolError("Local status lookup failed.") from None
