import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest

from flowpilot.delivery import Job, receive
from flowpilot.retention import prune
from flowpilot.store import Store


def test_prune_is_selective_and_dry_by_default(tmp_path):
    s = Store(tmp_path)
    pending = s.start(s.create("invoice"))
    queue = s.start(s.create("invoice"))
    with patch("flowpilot.store.dispatch", return_value=False):
        s.decide(queue["id"], "approve")
    run = s.start(s.create("invoice"))
    s.decide(run["id"], "approve")
    assert prune(s, 1)["tickets"] == 0
    with s.db() as db:
        db.execute("UPDATE runs SET started='2001-01-01'")
        db.execute("UPDATE decisions SET decided='2001-01-01'")
        db.execute(
            "UPDATE dispatch SET completed='2001-01-01' WHERE completed IS NOT NULL"
        )
        db.execute("INSERT INTO evaluations(created,report) VALUES('2001-01-01','{}')")
    assert prune(s, 30) == {"applied": False, "tickets": 1, "evaluations": 1}
    assert s.get(run["id"])["draft"]
    assert prune(s, 30, apply=True)["tickets"] == 1
    assert prune(s, 30, apply=True)["tickets"] == 0
    assert s.get(pending["id"])["status"] == "pending"
    assert s.get(queue["id"])["delivered"] is None
    with pytest.raises(KeyError):
        s.get(run["id"])
    with closing(sqlite3.connect(tmp_path / "checkpoints.db")) as db:
        for table in ("writes", "checkpoints"):
            assert not db.execute(
                f"SELECT 1 FROM {table} WHERE thread_id=?", (run["id"],)
            ).fetchone()
    receive(tmp_path, Job(run["id"], "approve", "stale replay", "expired"))
    with closing(sqlite3.connect(tmp_path / "receiver.db")) as db:
        assert db.execute("SELECT digest FROM receipts").fetchall() == [(None,)]
    assert s.create("invoice") > run["ticket"]
    with pytest.raises(ValueError):
        prune(s, 0, apply=True)
