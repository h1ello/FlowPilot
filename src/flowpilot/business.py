"""Fictional business fixtures shared by MCP and deterministic evaluations."""

from flowpilot.agent import ToolError
from flowpilot.knowledge import search

ARGUMENTS = {
    "search_knowledge": "query",
    "service_status": "service",
    "lookup_order": "order_id",
    "lookup_account": "account_id",
}
RECORDS = {
    "service_status": {"login": "[INC-42] 登录服务异常，工程师正在排查。"},
    "lookup_order": {
        "ORD-1001": "[ORD-1001] 已付款，等待交付。",
        "ORD-1002": "[ORD-1002] 已完成交付。",
    },
    "lookup_account": {
        "ACC-101": "[ACC-101] 账号已停用，请管理员核实。",
        "ACC-102": "[ACC-102] 账号正常。",
    },
}


def read(name: str, value: str) -> str:
    if name == "search_knowledge":
        return search(value)
    try:
        return RECORDS[name][value]
    except KeyError:
        raise ToolError("Unknown record.") from None
