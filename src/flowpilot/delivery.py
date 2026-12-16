"""Durable leased dispatch to an independent, idempotent local receiver."""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from time import time
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from flowpilot.store import Store


@dataclass(frozen=True)
class Job:
    run: str
    kind: str
    body: str
    lease: str


def claim(store: "Store", *, run_id: str | None = None) -> Job | None:
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time()
        row = db.execute(
            """
            SELECT o.* FROM outbox o JOIN dispatch d ON o.run=d.run
            JOIN decisions a ON a.run=o.run AND a.action=o.kind
            WHERE d.completed IS NULL AND d.expires<=? AND (? IS NULL OR o.run=?)
            ORDER BY d.expires, o.rowid LIMIT 1
        """,
            (now, run_id, run_id),
        ).fetchone()
        if not row:
            return None
        lease = uuid4().hex
        db.execute(
            """UPDATE dispatch SET lease=?, expires=?, attempts=attempts+1
                      WHERE run=?""",
            (lease, now + 60, row["run"]),
        )
        return Job(**row, lease=lease)


def receive(root: Path, job: Job) -> None:
    """Apply at most one effect per key, rejecting key reuse with changed content."""
    digest = hashlib.sha256(json.dumps([job.kind, job.body]).encode()).hexdigest()
    with closing(sqlite3.connect(root / "receiver.db", timeout=10)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS receipts(
            run TEXT PRIMARY KEY,kind TEXT,digest TEXT,
            received TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute(
            "INSERT OR IGNORE INTO receipts(run,kind,digest) VALUES(?,?,?)",
            (job.run, job.kind, digest),
        )
        previous = db.execute(
            "SELECT digest FROM receipts WHERE run=?", (job.run,)
        ).fetchone()
        if previous[0] is not None and previous[0] != digest:
            raise ValueError("Idempotency key has a different payload.")


def finish(store: "Store", job: Job) -> bool:
    with store.db() as db:
        return bool(
            db.execute(
                """
            UPDATE dispatch SET completed=CURRENT_TIMESTAMP,lease=NULL
            WHERE run=? AND lease=? AND expires>? AND completed IS NULL
        """,
                (job.run, job.lease, time()),
            ).rowcount
        )


def dispatch(store: "Store", run_id: str | None = None) -> bool:
    job = claim(store, run_id=run_id)
    if not job:
        return False
    receive(store.root, job)
    return finish(store, job)


def recover(store: "Store") -> dict:
    """Reconcile abandoned model turns without repeating billable requests."""
    recovered = failed = completed = 0
    from flowpilot.support import DemoModel

    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        expired = db.execute(
            """SELECT id FROM runs WHERE status='running'
            AND lease_until <= ?""",
            (time(),),
        ).fetchall()
        for row in expired:
            with store.graph(row["id"], DemoModel()) as graph:
                state = graph.snapshot()
                if state.get("status") == "pending" and graph.awaiting_review():
                    db.execute(
                        """UPDATE runs SET status='pending',draft=?,trace=?,
                        lease_until=NULL WHERE id=?""",
                        (state["draft"], json.dumps(state["messages"][1:]), row["id"]),
                    )
                    recovered += 1
                else:
                    db.execute(
                        """UPDATE runs SET status='failed',error='Interrupted',
                        lease_until=NULL WHERE id=?""",
                        (row["id"],),
                    )
                    failed += 1
    while dispatch(store):
        completed += 1
    return {
        "restored_reviews": recovered,
        "interrupted": failed,
        "delivered": completed,
    }
