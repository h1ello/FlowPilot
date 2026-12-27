"""Tenant-bound business adapters restricted to configured reviewers."""

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from flowpilot.store import Conflict, Store


class ConnectorError(Exception):
    """Sanitized integration failure."""


class Odoo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: str = Field(pattern=r"^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$")
    database: str = Field(pattern=r"^[a-zA-Z0-9_.-]+$")
    key: SecretStr = Field(min_length=1)


class Feishu(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_id: str = Field(pattern=r"^cli_[a-zA-Z0-9_-]+$")
    secret: SecretStr = Field(min_length=1)
    chat_id: str = Field(pattern=r"^oc_[a-zA-Z0-9_-]+$")
    label: str = Field(min_length=1, max_length=60)

    def route(self) -> str:
        return hashlib.sha256(f"{self.app_id}:{self.chat_id}".encode()).hexdigest()


class Connections(BaseModel):
    model_config = ConfigDict(extra="forbid")
    odoo: Odoo | None = None
    feishu: Feishu | None = None


def settings(folder: Path | None, tenant: str) -> Connections:
    if not folder:
        return Connections()
    path = folder / f"{tenant}.json"
    try:
        if not path.is_file():
            return Connections()
        return Connections.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise ConnectorError("Integration configuration invalid.") from None


@dataclass
class Business:
    config: Connections
    transport: httpx.BaseTransport | None = None

    def post(self, url: str, **kwargs):
        try:
            with httpx.Client(
                transport=self.transport,
                timeout=10,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(url, **kwargs)
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise ConnectorError("Provider request failed.") from None

    def lookup(self, body: str, reference: str) -> dict:
        config = self.config.odoo
        if not config or reference not in re.findall(
            r"(?<![A-Za-z0-9_-])(?:SO|CRM)-[1-9][0-9]{0,8}(?![A-Za-z0-9_-])", body
        ):
            raise ConnectorError("Reference unavailable.")
        prefix, raw = reference.split("-")
        model, field = (
            ("sale.order", "state") if prefix == "SO" else ("crm.lead", "stage_id")
        )
        data = self.post(
            f"{config.origin}/json/2/{model}/search_read",
            headers={
                "Authorization": "Bearer " + config.key.get_secret_value(),
                "X-Odoo-Database": config.database,
            },
            json={
                "domain": [["id", "=", int(raw)]],
                "fields": ["id", field],
                "limit": 1,
            },
        )
        if (
            not isinstance(data, list)
            or len(data) != 1
            or not isinstance(data[0], dict)
            or data[0].get("id") != int(raw)
        ):
            raise ConnectorError("No authorized record.")
        value = data[0].get(field)
        if field == "stage_id" and isinstance(value, list) and len(value) == 2:
            value = value[1]
        if not isinstance(value, str) or not value.strip():
            raise ConnectorError("Invalid provider record.")
        return {"reference": reference, "model": model, "status": value[:100]}

    def notify(self, store: Store, run: str, reviewer: str, expected_chat: str) -> dict:
        config = self.config.feishu
        if not config or config.chat_id != expected_chat:
            raise ConnectorError("Destination changed or unavailable.")
        item = store.get(run)
        if item["action"] != "approve" or item["status"] != "sent":
            raise Conflict
        nonce = str(uuid4())
        # Reserve before network I/O. Never replay an ambiguous acknowledgement.
        with store.db() as db:
            source = db.execute(
                "SELECT route FROM feishu_inbox WHERE ticket=?", (item["ticket"],)
            ).fetchone()
            if source and source[0] != config.route():
                raise ConnectorError("Feishu source group changed.")
            try:
                db.execute(
                    """INSERT INTO notices(run,reviewer,nonce,destination,status)
                    VALUES(?,?,?,?,'sending')""",
                    (run, reviewer, nonce, config.label),
                )
            except sqlite3.IntegrityError:
                raise Conflict from None
        base = "https://open.feishu.cn/open-apis"
        status = "failed"
        try:
            auth = self.post(
                base + "/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": config.app_id,
                    "app_secret": config.secret.get_secret_value(),
                },
            )
            if (
                not isinstance(auth, dict)
                or auth.get("code") != 0
                or not isinstance(auth.get("tenant_access_token"), str)
                or not auth["tenant_access_token"]
            ):
                raise ConnectorError("Feishu authentication failed.")
            status = "unknown"
            result = self.post(
                base + "/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": "Bearer " + auth["tenant_access_token"]},
                json={
                    "receive_id": config.chat_id,
                    "msg_type": "text",
                    "uuid": nonce,
                    "content": json.dumps({"text": item["draft"]}, ensure_ascii=False),
                },
            )
            if not isinstance(result, dict) or result.get("code") != 0:
                raise ConnectorError("Feishu did not confirm delivery.")
            status = "delivered"
        finally:
            with store.db() as db:
                db.execute("UPDATE notices SET status=? WHERE run=?", (status, run))
        return {"status": status}
