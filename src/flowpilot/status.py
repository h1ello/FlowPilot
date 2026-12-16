"""Allowlist operations on the bundled local MCP server."""

import asyncio
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from flowpilot.agent import ToolError
from flowpilot.business import ARGUMENTS


async def _lookup(name: str, key: str, value: str) -> str:
    with TemporaryDirectory() as workdir:
        env = {
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "FLOWPILOT_RETRIEVAL": os.getenv("FLOWPILOT_RETRIEVAL", "hybrid"),
        }
        if name == "search_knowledge":
            env["FLOWPILOT_WARM_SEARCH"] = "1"
        if name == "create_escalation":
            env["FLOWPILOT_APPROVED_RUN"] = value
        params = StdioServerParameters(
            command=sys.executable,
            args=["-X", "utf8", "-m", "flowpilot.mcp_server"],
            env=env,
            cwd=workdir,
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            available = await session.list_tools()
            if not any(tool.name == name for tool in available.tools):
                raise ToolError("Status tool missing.")
            reply = await session.call_tool(name, {key: value})
            if (
                reply.isError
                or not reply.content
                or not isinstance(reply.content[0], TextContent)
            ):
                raise ToolError("Invalid status reply.")
            return reply.content[0].text


def _invoke(name: str, key: str, value: str) -> str:
    try:
        return asyncio.run(asyncio.wait_for(_lookup(name, key, value), timeout=20))
    except Exception:
        # SDK transport failures can also arrive as nested exception groups.
        raise ToolError("Local status lookup failed.") from None


def lookup(name: str, value: str) -> str:
    if name not in ARGUMENTS:
        raise ToolError("Unsupported operation.")
    return _invoke(name, ARGUMENTS[name], value)


def service_status(service: str) -> str:
    return lookup("service_status", service)


def create_escalation(approved_run: str) -> str:
    return _invoke("create_escalation", "run_id", approved_run)
