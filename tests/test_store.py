from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from flowpilot.store import Conflict, Store


@pytest.mark.parametrize(
    ("action", "status", "count"),
    [("approve", "sent", 1), ("reject", "rejected", 0), ("escalate", "escalated", 1)],
)
def test_reopen_and_decide(tmp_path, action, status, count):
    store = Store(tmp_path)
    ticket = store.create("invoice for user@example.org")
    run = store.start(ticket)
    assert run["status"] == "pending"
    assert "user@example.org" not in str(run)
    with pytest.raises(Conflict):
        store.start(ticket)
    reopened = Store(tmp_path)
    result = reopened.decide(run["id"], action)
    assert result["status"] == status
    with pytest.raises(Conflict):
        store.decide(run["id"], "approve")
    with store.db() as db:
        assert db.execute("select count(*) from outbox").fetchone()[0] == count


def test_concurrent_review(tmp_path):
    s = Store(tmp_path)
    run = s.start(s.create("invoice"))

    def approve(_):
        try:
            return s.decide(run["id"], "approve")["status"]
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(approve, range(2))) == ["conflict", "sent"]


def test_failure_is_sanitized(tmp_path):
    store = Store(tmp_path)
    with patch("flowpilot.store.LLMClient.live", side_effect=ValueError("secret")):
        run = store.start(store.create("invoice"), True)
    assert run["status"] == "failed" and "secret" not in str(run)


def test_checkpoint_and_trace_do_not_include_contact_or_bearer(tmp_path):
    store = Store(tmp_path)
    body = "invoice me@test.invalid Bearer private-demo-123"
    run = store.start(store.create(body))
    assert run["status"] == "pending"
    for value in (b"private-demo-123", b"me@test.invalid"):
        assert value not in str(run).encode()
        assert all(value not in path.read_bytes() for path in tmp_path.glob("*.db*"))
