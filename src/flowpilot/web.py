"""Local-only ticket review and evaluation endpoints."""

import hmac
import json
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, Field, StrictBool
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from flowpilot.agent import ToolError
from flowpilot.connectors import Business, ConnectorError, settings
from flowpilot.delivery import recover
from flowpilot.evaluation import timed_report
from flowpilot.identity import Principal, authenticate, tenant_dir
from flowpilot.store import Conflict, Store

UI = Path(__file__).with_name("ui")


class Ticket(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class Run(BaseModel):
    mode: Literal["offline", "live"] = "offline"
    confirm_cost: StrictBool = False


class Decision(BaseModel):
    action: Literal["approve", "reject", "escalate"]


class Notice(BaseModel):
    confirm: StrictBool
    chat_id: str


def create_app(root: Path, *, team: bool = False) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    team = team or (root / "members.db").exists()
    if team and not (root / "members.db").is_file():
        raise ValueError("Missing team registry.")
    if root.parent.name == "tenants" and root.name.startswith("org-"):
        raise ValueError("Start team mode from the parent workspace.")
    seed = secrets.token_bytes(32)
    folder = os.getenv("FLOWPILOT_CONNECTORS_DIR") if team else None

    @lru_cache(maxsize=64)
    def workspace(tenant: str) -> Store:
        store = Store(tenant_dir(root, tenant) if team else root)
        recover(store)
        return store

    template = Environment(loader=FileSystemLoader(UI), autoescape=True).get_template(
        "index.html"
    )
    app.mount("/assets", StaticFiles(directory=UI), name="assets")

    @app.middleware("http")
    async def protect(request: Request, call_next):
        member = Principal("local", "demo", "reviewer")
        if team:
            member = await run_in_threadpool(
                authenticate, root, request.headers.get("authorization", "")
            )
            if member is None:
                return JSONResponse(
                    {"detail": "请登录团队工作区"},
                    401,
                    headers={
                        "WWW-Authenticate": 'Basic realm="FlowPilot", charset="UTF-8"',
                        "Cache-Control": "no-store",
                    },
                )
        token = hmac.digest(
            seed, f"{member.tenant}:{member.name}:{member.role}".encode(), "sha256"
        ).hex()
        request.state.member = member
        request.state.token = token
        request.state.store = await run_in_threadpool(workspace, member.tenant)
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

    @app.exception_handler(ConnectorError)
    async def connector_error(request, exc):
        return JSONResponse(
            {"detail": "企业接口未确认操作，请核对配置和服务端记录"}, 502
        )

    def business(request: Request) -> Business:
        if not team or request.state.member.role != "reviewer":
            raise HTTPException(403, "需要团队审批员身份")
        return Business(
            settings(Path(folder) if folder else None, request.state.member.tenant)
        )

    @app.get("/api/connectors")
    def connectors(request: Request):
        config = business(request).config
        return {
            "odoo": bool(config.odoo),
            "feishu": (
                {"label": config.feishu.label, "chat_id": config.feishu.chat_id}
                if config.feishu
                else None
            ),
        }

    @app.post("/api/tickets/{ticket}/odoo/{reference}")
    def lookup(request: Request, ticket: int, reference: str):
        adapter = business(request)
        return adapter.lookup(detail(request, ticket)["body"], reference)

    @app.post("/api/runs/{run_id}/feishu")
    def notify(request: Request, run_id: str, notice: Notice):
        if not notice.confirm:
            raise HTTPException(422, "需要明确确认发送")
        return business(request).notify(
            request.state.store, run_id, request.state.member.name, notice.chat_id
        )

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "未找到记录"}, 404)

    @app.exception_handler(ToolError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "工具暂时不可用，请稍后重试"}, 503)

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return template.render(
            token=request.state.token, member=request.state.member, team=team
        )

    @app.post("/api/tickets", status_code=201)
    def create(request: Request, ticket: Ticket):
        store = request.state.store
        if not ticket.body.strip():
            raise HTTPException(422, "工单内容不能为空")
        return store.tickets(store.create(ticket.body))[0]

    @app.get("/api/tickets")
    def tickets(request: Request):
        store = request.state.store
        return store.tickets()

    @app.get("/api/tickets/{ticket}")
    def detail(request: Request, ticket: int):
        store = request.state.store
        rows = store.tickets(ticket)
        if not rows:
            raise KeyError(ticket)
        return rows[0]

    @app.post("/api/tickets/{ticket}/run")
    def run(request: Request, ticket: int, options: Run):
        store = request.state.store
        if options.mode == "live" and not options.confirm_cost:
            raise HTTPException(422, "请确认真实模型调用费用")
        return store.start(ticket, options.mode == "live")

    @app.get("/api/runs/{run_id}")
    def execution(request: Request, run_id: str):
        store = request.state.store
        return store.get(run_id)

    @app.post("/api/runs/{run_id}/decision")
    def decide(request: Request, run_id: str, decision: Decision):
        store = request.state.store
        if request.state.member.role != "reviewer":
            raise HTTPException(403, "需要审批员身份")
        return store.decide(run_id, decision.action, reviewer=request.state.member.name)

    @app.post("/api/evaluations")
    def evaluate_now(request: Request):
        store = request.state.store
        report = timed_report()
        with store.db() as db:
            key = db.execute(
                "INSERT INTO evaluations(report) VALUES(?)", (json.dumps(report),)
            ).lastrowid
        return {"id": key, **report}

    @app.get("/api/evaluations/{key}")
    def evaluation(request: Request, key: int):
        store = request.state.store
        with store.db() as db:
            row = db.execute(
                "SELECT report FROM evaluations WHERE id=?", (key,)
            ).fetchone()
        if not row:
            raise KeyError(key)
        return {"id": key, **json.loads(row[0])}

    @app.get("/api/metrics")
    def metrics(request: Request):
        store = request.state.store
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
