from unittest.mock import Mock

import pytest

from flowpilot.agent import ToolError
from flowpilot.support import DemoModel, TicketRun


@pytest.mark.parametrize("approve", [True, False])
def test_approval_and_resume(approve):
    lookup = Mock(return_value="[INC-42] Outage")
    run = TicketRun(DemoModel(), status_lookup=lookup)
    state = run.start("30 人无法登录")
    assert state["status"] == "pending" and state["__interrupt__"]
    assert "[KB-101]" in state["draft"] and "[INC-42]" in state["draft"]
    assert run.outbox == []
    with pytest.raises(ValueError):
        run.decide("yes")
    final = run.decide(approve)
    assert final["status"] == ("sent" if approve else "rejected")
    assert run.outbox == ([state["draft"]] if approve else [])
    lookup.assert_called_once_with("login")
    with pytest.raises(RuntimeError):
        run.decide(True)
    with pytest.raises(RuntimeError):
        run.start("invoice")


def test_missing_evidence_or_failed_status():
    run = TicketRun(DemoModel())
    assert run.start("buy furniture")["status"] == "escalated"
    with pytest.raises(RuntimeError):
        run.decide(True)
    lookup = Mock(side_effect=ToolError())
    run = TicketRun(DemoModel(), status_lookup=lookup)
    assert run.start("login")["status"] == "escalated"
    assert not run.outbox


def test_limit():
    run = TicketRun(DemoModel(), max_steps=1)
    assert run.start("invoice")["status"] == "limit"
    assert not run.outbox


def test_unverified_citation():
    model = Mock()
    model.tool_turn.side_effect = [
        DemoModel().tool_turn(
            [{"role": "system"}, {"role": "user", "content": "invoice"}], []
        ),
        {"role": "assistant", "content": "Invented [KB-999]"},
    ]
    run = TicketRun(model)
    assert run.start("invoice")["status"] == "escalated"
    assert not run.outbox
