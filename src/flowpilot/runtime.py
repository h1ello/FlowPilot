"""Bounded background execution and private process metrics."""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event
from time import monotonic

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from flowpilot.delivery import recover


class Runtime:
    def __init__(self, root: Path, team: bool, workspace):
        self.root = root
        self.team = team
        self.workspace = workspace
        self.registry = CollectorRegistry()
        self.http = Histogram(
            "flowpilot_http_seconds",
            "HTTP handler latency",
            ["code"],
            registry=self.registry,
        )
        self.jobs = Counter(
            "flowpilot_jobs", "Finished queue tasks", ["status"], registry=self.registry
        )
        self.errors = Counter(
            "flowpilot_worker_errors", "Worker exceptions", registry=self.registry
        )
        self.depth = Gauge(
            "flowpilot_queue", "Waiting tasks across workspaces", registry=self.registry
        )
        self.active = Gauge(
            "flowpilot_active", "Requests in progress", registry=self.registry
        )
        self.inflight = 0

    def stores(self):
        if not self.team:
            yield self.workspace("local")
            return
        for path in sorted((self.root / "tenants").glob("org-*/tickets.db")):
            if not path.parent.is_symlink() and not path.is_symlink():
                try:
                    yield self.workspace(path.parent.name[4:])
                except (ValueError, sqlite3.Error, OSError):
                    self.errors.inc()

    def check(self):
        target = self.root / ("members.db" if self.team else "tickets.db")
        if not target.is_file():
            return False
        try:
            db = sqlite3.connect(target, timeout=1)
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "SELECT 1 FROM members LIMIT 1"
                    if self.team
                    else "SELECT 1 FROM tickets LIMIT 1"
                )
                return True
            finally:
                db.close()
        except sqlite3.Error:
            return False

    def worker(self, stop: Event, index: int):
        maintenance = 0
        while not stop.is_set():
            busy = False
            refresh = index == 0 and monotonic() >= maintenance
            depth = 0
            for store in self.stores():
                if stop.is_set():
                    return
                try:
                    if refresh:
                        recover(store)
                    if index == 0:
                        with store.db() as db:
                            depth += db.execute(
                                "SELECT count(*) FROM runs WHERE status='queued'"
                            ).fetchone()[0]
                    result = store.work_one()
                    if result:
                        busy = True
                        self.jobs.labels(result["status"]).inc()
                except Exception as exc:
                    self.errors.inc()
                    logging.error("Worker operation failed (%s)", type(exc).__name__)
            if index == 0:
                self.depth.set(depth)
                if refresh:
                    maintenance = monotonic() + 60
            if not busy:
                stop.wait(0.5)

    @asynccontextmanager
    async def lifespan(self, app):
        if not self.team:
            self.workspace("local")
        stop = Event()
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(self.worker, stop, i) for i in range(2)]
            app.state.workers = tasks
            try:
                yield
            finally:
                stop.set()
