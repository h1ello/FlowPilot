import sys

import pytest

from flowpilot.__main__ import main


@pytest.mark.parametrize(
    ("ticket", "decision", "status", "count"),
    [
        ("invoice", "approve", "sent", 1),
        ("invoice", "reject", "rejected", 0),
        ("office furniture", "approve", "escalated", 0),
    ],
)
def test_demo_cli(monkeypatch, capsys, ticket, decision, status, count):
    monkeypatch.setattr(
        sys, "argv", ["flowpilot", "demo", "--ticket", ticket, "--decision", decision]
    )
    main()
    output = capsys.readouterr().out
    assert f"Status: {status}" in output
    assert f"Simulated outbox: {count}" in output


def test_live_preapproval_is_blocked_before_loading_config(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["flowpilot", "demo", "--live", "--decision", "approve"]
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
