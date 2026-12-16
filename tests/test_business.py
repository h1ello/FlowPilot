import pytest

from flowpilot.agent import ToolError
from flowpilot.status import lookup
from flowpilot.support import DemoModel, TicketRun


def test_local_discovery():
    assert "[KB-202]" in lookup("search_knowledge", "invoice")
    with pytest.raises(ToolError):
        lookup("create_escalation", "id")


@pytest.mark.parametrize(
    ("ticket", "source"),
    [
        ("查询订单 ORD-1001", "[ORD-1001]"),
        ("账号状态 ACC-101", "[ACC-101]"),
    ],
)
def test_record(ticket, source):
    state = TicketRun(DemoModel()).start(ticket)
    assert state["status"] == "pending" and source in state["draft"]
