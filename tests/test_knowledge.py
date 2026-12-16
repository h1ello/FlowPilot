import pytest

from flowpilot.agent import ToolError
from flowpilot.knowledge import search
from flowpilot.status import service_status


@pytest.mark.parametrize(
    ("query", "source"),
    [
        ("30 人无法登录", "[KB-101]"),
        ("INVOICE request", "[KB-202]"),
        ("重新邀请同事", "[KB-303]"),
    ],
)
def test_source(query, source):
    assert search(query).startswith(source)


def test_no_evidence():
    assert search("office furniture") == ""


def test_mcp_stdio_success_and_rejection():
    assert service_status("login").startswith("[INC-42]")
    with pytest.raises(ToolError):
        service_status("unknown")
