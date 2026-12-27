"""Separate graph checkpoints from approval transactions."""

import json
import sqlite3
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path
from time import perf_counter, time
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver

from flowpilot.agent import StepLimitError
from flowpilot.delivery import dispatch
from flowpilot.llm.client import LLMClient
from flowpilot.privacy import clean, redact
from flowpilot.status import create_escalation
from flowpilot.support import DemoModel, TicketRun

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets(
 id INTEGER PRIMARY KEY, body TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS feishu_inbox(
 digest TEXT PRIMARY KEY, ticket INTEGER UNIQUE REFERENCES tickets(id)
 ON DELETE SET NULL, route TEXT);
CREATE TABLE IF NOT EXISTS sequence(
 name TEXT PRIMARY KEY, last_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY, ticket INTEGER UNIQUE REFERENCES tickets(id), mode TEXT,
 status TEXT, draft TEXT DEFAULT '', trace TEXT DEFAULT '[]', usage TEXT DEFAULT '[]',
 elapsed_ms INTEGER, error TEXT, started TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS runs_status ON runs(status);
CREATE TABLE IF NOT EXISTS decisions(
 run TEXT PRIMARY KEY REFERENCES runs(id), action TEXT,
 decided TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS outbox(
 run TEXT PRIMARY KEY REFERENCES runs(id), kind TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS dispatch(
 run TEXT PRIMARY KEY REFERENCES outbox(run), lease TEXT, expires REAL DEFAULT 0,
 attempts INTEGER DEFAULT 0, completed TEXT);
CREATE TABLE IF NOT EXISTS evaluations(
 id INTEGER PRIMARY KEY, report TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS notices(
 run TEXT PRIMARY KEY REFERENCES runs(id), reviewer TEXT,nonce TEXT UNIQUE,
 destination TEXT,status TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
"""


QUEUE_LIMIT = 128


class QueueFull(Exception):
    """The tenant queue is at capacity."""


class Conflict(Exception):
    """The ticket or review has already been processed."""


def safe_json(data: object) -> str:
    return json.dumps(clean(data), ensure_ascii=False)


class Store:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT OR IGNORE INTO sequence
                        SELECT 'tickets',coalesce(max(id),0) FROM tickets""")
            if "reviewer" not in {
                r["name"] for r in db.execute("PRAGMA table_info(decisions)")
            }:
                db.execute("ALTER TABLE decisions ADD COLUMN reviewer TEXT")
            if "lease_until" not in {
                r["name"] for r in db.execute("PRAGMA table_info(runs)")
            }:
                db.execute("ALTER TABLE runs ADD COLUMN lease_until REAL")
                db.execute("UPDATE runs SET lease_until=0 WHERE status='running'")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.root / "tickets.db", timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    @contextmanager
    def graph(self, run_id: str, model):
        with closing(
            sqlite3.connect(
                self.root / "checkpoints.db", check_same_thread=False, timeout=10
            )
        ) as db:
            yield TicketRun(model, checkpointer=SqliteSaver(db), thread_id=run_id)

    def create(self, body: str) -> int:
        with self.db() as db:
            return self._insert_ticket(db, body)

    @staticmethod
    def _insert_ticket(db: sqlite3.Connection, body: str) -> int:
        if not 1 <= len(body.strip()) <= 500:
            raise ValueError("Invalid ticket length.")
        db.execute("UPDATE sequence SET last_id=last_id+1 WHERE name='tickets'")
        return db.execute(
            "INSERT INTO tickets(id,body) SELECT last_id,? FROM sequence "
            "WHERE name='tickets'",
            (redact(body.strip()),),
        ).lastrowid

    def import_feishu(self, body: str, digest: str, route: str) -> int | None:
        with self.db() as db:
            db.execute("PRAGMA busy_timeout=1200")
            if not db.execute(
                "INSERT OR IGNORE INTO feishu_inbox(digest) VALUES(?)", (digest,)
            ).rowcount:
                return None
            ticket = self._insert_ticket(db, body)
            db.execute(
                "UPDATE feishu_inbox SET ticket=?,route=? WHERE digest=?",
                (ticket, route, digest),
            )
            return ticket

    def tickets(self, ticket: int | None = None) -> list[dict]:
        with self.db() as db:
            rows = db.execute(
                """
                SELECT t.*,i.ticket IS NOT NULL AS from_feishu,r.id run_id,
                coalesce(r.status,'new') status,
                r.mode,r.elapsed_ms,d.action,d.decided
                FROM tickets t LEFT JOIN runs r ON r.ticket=t.id
                LEFT JOIN feishu_inbox i ON i.ticket=t.id
                LEFT JOIN decisions d ON d.run=r.id
                WHERE ? IS NULL OR t.id=? ORDER BY t.id DESC
            """,
                (ticket, ticket),
            )
            return [dict(row) for row in rows]

    def get(self, run_id: str) -> dict:
        with self.db() as db:
            row = db.execute(
                """
                SELECT r.*, t.body, d.action, d.decided, d.reviewer, o.kind,
                    j.completed delivered, j.attempts,
                    n.status notice,n.destination,n.reviewer notified_by FROM runs r
                JOIN tickets t ON r.ticket=t.id
                LEFT JOIN decisions d ON d.run=r.id LEFT JOIN outbox o ON o.run=r.id
                LEFT JOIN dispatch j ON j.run=r.id
                LEFT JOIN notices n ON n.run=r.id
                WHERE r.id=?
            """,
                (run_id,),
            ).fetchone()
            if not row:
                raise KeyError(run_id)
            return {
                **row,
                "usage": json.loads(row["usage"]),
                "trace": json.loads(row["trace"]),
            }

    def start(self, ticket: int, live: bool = False, *, queued: bool = False) -> dict:
        rows = self.tickets(ticket)
        if not rows:
            raise KeyError(ticket)
        run_id = uuid4().hex
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                queued
                and db.execute(
                    "SELECT count(*) FROM runs WHERE status='queued'"
                ).fetchone()[0]
                >= QUEUE_LIMIT
            ):
                raise QueueFull
            if not db.execute(
                "INSERT OR IGNORE INTO runs(id,ticket,mode,status,lease_until) "
                "VALUES(?,?,?,?,?)",
                (
                    run_id,
                    ticket,
                    "live" if live else "offline",
                    "queued" if queued else "running",
                    None if queued else time() + 900,
                ),
            ).rowcount:
                raise Conflict
        if queued:
            return self.get(run_id)
        return self._execute(run_id, rows[0]["body"], live)

    def work_one(self) -> dict | None:
        with self.db() as db:
            row = db.execute(
                "SELECT r.id,r.mode,t.body FROM runs r JOIN tickets t ON t.id=r.ticket "
                "WHERE r.status='queued' ORDER BY r.rowid LIMIT 1"
            ).fetchone()
            if (
                not row
                or not db.execute(
                    "UPDATE runs SET status='running',lease_until=? "
                    "WHERE id=? AND status='queued'",
                    (time() + 900, row["id"]),
                ).rowcount
            ):
                return None
        return self._execute(row["id"], row["body"], row["mode"] == "live")

    def _execute(self, run_id: str, body: str, live: bool) -> dict:
        start = perf_counter()
        model = None
        error = None
        state = {}
        try:
            with LLMClient.live() if live else nullcontext(DemoModel()) as model:
                with self.graph(run_id, model) as graph:
                    state = graph.start(body)
            status = state["status"]
        except Exception as exc:
            error = type(exc).__name__
            status = "limit" if isinstance(exc, StepLimitError) else "failed"
        elapsed = round((perf_counter() - start) * 1000)
        with self.db() as db:
            db.execute(
                """
                UPDATE runs SET status=?,draft=?,trace=?,usage=?,
                    elapsed_ms=?,error=?,lease_until=NULL
                    WHERE id=? AND status='running'
            """,
                (
                    status,
                    redact(state.get("draft", "")),
                    safe_json(state.get("messages", [])[1:]),
                    safe_json(getattr(model, "metrics", [])),
                    elapsed,
                    error,
                    run_id,
                ),
            )
        return self.get(run_id)

    def decide(self, run_id: str, action: str, *, reviewer: str = "demo") -> dict:
        if action not in {"approve", "reject", "escalate"}:
            raise ValueError("Invalid decision.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT r.*,t.body FROM runs r JOIN tickets t "
                "ON t.id=r.ticket WHERE r.id=?",
                (run_id,),
            ).fetchone()
            if not row:
                raise KeyError(run_id)
            if row["status"] != "pending":
                raise Conflict
            reference = create_escalation(run_id) if action == "escalate" else ""
            with self.graph(run_id, DemoModel()) as graph:
                state = graph.snapshot()
                if state["status"] == "pending":
                    state = graph.decide(action == "approve")
                expected = "sent" if action == "approve" else "rejected"
                if (
                    state["status"] != expected
                    or redact(state["draft"]) != row["draft"]
                ):
                    raise Conflict
            db.execute(
                "INSERT INTO decisions(run,action,reviewer) VALUES(?,?,?)",
                (run_id, action, reviewer),
            )
            if action != "reject":
                db.execute(
                    "INSERT INTO outbox VALUES(?,?,?)",
                    (
                        run_id,
                        action,
                        row["draft"]
                        if action == "approve"
                        else reference + " " + row["body"],
                    ),
                )
                db.execute("INSERT INTO dispatch(run) VALUES(?)", (run_id,))
            db.execute(
                "UPDATE runs SET status=? WHERE id=?",
                ("escalated" if action == "escalate" else expected, run_id),
            )
        if action != "reject":
            try:
                dispatch(self, run_id)
            except sqlite3.OperationalError:
                # The approval is durable. Recovery will retry the same outbox key.
                pass
        return self.get(run_id)
