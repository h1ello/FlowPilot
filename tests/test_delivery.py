import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

import pytest

from flowpilot.delivery import claim, finish, receive, recover
from flowpilot.store import Store


def queued(store):
    run = store.start(store.create("invoice"))
    with patch("flowpilot.store.dispatch", side_effect=sqlite3.OperationalError):
        return store.decide(run["id"], "approve")


def test_exclusive_leases_and_receiver_crash(tmp_path):
    store = Store(tmp_path)
    row = queued(store)
    assert row["delivered"] is None
    with ThreadPoolExecutor(2) as pool:
        jobs = list(pool.map(lambda _: claim(store), range(2)))
    assert jobs.count(None) == 1
    job = next(j for j in jobs if j)
    receive(tmp_path, job)
    with pytest.raises(ValueError):
        receive(tmp_path, replace(job, body="different"))
    assert not recover(store)["delivered"]
    with store.db() as db:
        db.execute("UPDATE dispatch SET expires=0")
    assert not finish(store, job)
    assert recover(Store(tmp_path))["delivered"] == 1
    assert not finish(store, job)
    assert store.get(row["id"])["attempts"] == 2
    assert recover(store)["delivered"] == 0
    with closing(sqlite3.connect(tmp_path / "receiver.db")) as db:
        assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1


def test_recover_abandoned_review_without_model_call(tmp_path):
    s = Store(tmp_path)
    pending = s.start(s.create("invoice"))
    ticket = s.create("login")
    with s.db() as db:
        db.execute("UPDATE runs SET status='running',lease_until=0,draft=''")
        db.execute(
            """INSERT INTO runs(id,ticket,status,mode,lease_until)
                   VALUES('orphan',?,'running','live',0)""",
            (ticket,),
        )
    with patch("flowpilot.store.LLMClient.live") as live:
        result = recover(Store(tmp_path))
        live.assert_not_called()
    assert result == {"delivered": 0, "restored_reviews": 1, "interrupted": 1}
    assert s.get("orphan")["error"] == "Interrupted"
    assert s.get(pending["id"])["draft"] == pending["draft"]
    assert s.decide(pending["id"], "approve")["delivered"]
