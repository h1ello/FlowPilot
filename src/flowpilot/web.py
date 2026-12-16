"""Local-only ticket review and evaluation endpoints."""

import json
import secrets
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, Field, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from flowpilot.agent import ToolError
from flowpilot.evaluation import timed_report
from flowpilot.store import Conflict, Store

UI = Path(__file__).with_name("ui")


class Ticket(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class Run(BaseModel):
    mode: Literal["offline", "live"] = "offline"
    confirm_cost: StrictBool = False


class Decision(BaseModel):
    action: Literal["approve", "reject", "escalate"]


def create_app(root: Path) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = Store(root)
    token = secrets.token_urlsafe(32)
    template = Environment(loader=FileSystemLoader(UI), autoescape=True).get_template(
        "index.html"
    )
    app.mount("/assets", StaticFiles(directory=UI), name="assets")

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method not in ("HEAD", "GET"):
            if request.headers.get("origin") != str(request.base_url).rstrip(
                "/"
            ) or not secrets.compare_digest(
                request.headers.get("x-csrf-token", "").encode(), token.encode()
            ):
                return JSONResponse({"detail": "来源校验失败，请刷新页面"}, 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": "记录已处理，请刷新页面"}, 409)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "未找到记录"}, 404)

    @app.exception_handler(ToolError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "工具暂时不可用，请稍后重试"}, 503)

    @app.get("/", response_class=HTMLResponse)
    def home():
        return template.render(token=token)

    @app.post("/api/tickets", status_code=201)
    def create(ticket: Ticket):
        if not ticket.body.strip():
            raise HTTPException(422, "工单内容不能为空")
        return store.tickets(store.create(ticket.body))[0]

    @app.get("/api/tickets")
    def tickets():
        return store.tickets()

    @app.get("/api/tickets/{ticket}")
    def detail(ticket: int):
        rows = store.tickets(ticket)
        if not rows:
            raise KeyError(ticket)
        return rows[0]

    @app.post("/api/tickets/{ticket}/run")
    def run(ticket: int, options: Run):
        if options.mode == "live" and not options.confirm_cost:
            raise HTTPException(422, "请确认真实模型调用费用")
        return store.start(ticket, options.mode == "live")

    @app.get("/api/runs/{run_id}")
    def execution(run_id: str):
        return store.get(run_id)

    @app.post("/api/runs/{run_id}/decision")
    def decide(run_id: str, decision: Decision):
        return store.decide(run_id, decision.action)

    @app.post("/api/evaluations")
    def evaluate_now():
        report = timed_report()
        with store.db() as db:
            key = db.execute(
                "INSERT INTO evaluations(report) VALUES(?)", (json.dumps(report),)
            ).lastrowid
        return {"id": key, **report}

    @app.get("/api/evaluations/{key}")
    def evaluation(key: int):
        with store.db() as db:
            row = db.execute(
                "SELECT report FROM evaluations WHERE id=?", (key,)
            ).fetchone()
        if not row:
            raise KeyError(key)
        return {"id": key, **json.loads(row[0])}

    @app.get("/api/metrics")
    def metrics():
        with store.db() as db:
            rows = db.execute("SELECT status,elapsed_ms,usage FROM runs").fetchall()
            latest = db.execute("SELECT MAX(id) FROM evaluations").fetchone()[0]
        times = [r["elapsed_ms"] for r in rows if r["elapsed_ms"] is not None]
        counts = [
            (m["usage"] or {}).get("total_tokens")
            for r in rows
            for m in json.loads(r["usage"])
        ]
        return {
            "last_eval": latest,
            "avg_ms": round(sum(times) / len(times)) if times else None,
            "tokens": sum(counts) if counts and None not in counts else None,
            "success": sum(r["status"] in {"pending", "rejected", "sent"} for r in rows)
            / len(times)
            if times
            else None,
        }

    return app
