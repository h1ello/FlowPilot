"""Explicit local retention with a dry-run default. Operate on one workspace."""

from flowpilot.store import Store


def prune(store: Store, days: int, *, apply: bool = False) -> dict:
    if not 1 <= days <= 36500:
        raise ValueError("Retention must be between 1 and 36500 days.")
    cutoff = f"-{days} days"
    with store.db() as db:
        if apply:
            db.execute(
                "ATTACH DATABASE ? AS graph", (str(store.root / "checkpoints.db"),)
            )
            db.execute("ATTACH DATABASE ? AS sink", (str(store.root / "receiver.db"),))
            db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute(
            """
            SELECT r.id,r.ticket FROM runs r
            LEFT JOIN decisions d ON r.id=d.run
            LEFT JOIN dispatch j ON r.id=j.run
            LEFT JOIN notices n ON r.id=n.run
            WHERE r.status IN ('sent','rejected','escalated','failed','limit')
            AND (n.run IS NULL OR (n.status IN ('delivered','failed')
                AND n.created<datetime('now',?)))
            AND (j.run IS NULL OR j.completed IS NOT NULL)
            AND max(r.started,coalesce(d.decided,r.started),
                    coalesce(j.completed,r.started))<datetime('now',?)
        """,
            (cutoff, cutoff),
        ).fetchall()
        evaluations = db.execute(
            "SELECT count(*) FROM evaluations WHERE created<datetime('now',?)",
            (cutoff,),
        ).fetchone()[0]
        if apply:
            graph_tables = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM graph.sqlite_master WHERE type='table'"
                )
            }
            receipts = db.execute(
                "SELECT 1 FROM sink.sqlite_master WHERE name='receipts'"
            ).fetchone()
            for row in rows:
                args = (row["id"],)
                for table in ("writes", "checkpoints"):
                    if table in graph_tables:
                        db.execute(f"DELETE FROM graph.{table} WHERE thread_id=?", args)
                if receipts:
                    # Retain only the random deduplication key, never the message.
                    db.execute(
                        """UPDATE sink.receipts SET digest=NULL,kind=NULL,
                               received=NULL WHERE run=?""",
                        args,
                    )
                for table in ("notices", "dispatch", "outbox", "decisions"):
                    db.execute(f"DELETE FROM {table} WHERE run=?", args)
                db.execute("DELETE FROM runs WHERE id=?", args)
                db.execute("DELETE FROM tickets WHERE id=?", (row["ticket"],))
            db.execute(
                "DELETE FROM integration_events WHERE created<datetime('now',?)",
                (cutoff,),
            )
            db.execute(
                "DELETE FROM evaluations WHERE created<datetime('now',?)", (cutoff,)
            )
        return {"applied": apply, "tickets": len(rows), "evaluations": evaluations}
