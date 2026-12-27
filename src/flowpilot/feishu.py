"""Opt-in Feishu group intake. Never invoke a model or send from an event."""

import hashlib
import json
import logging
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx

from flowpilot.connectors import ConnectorError, Feishu, settings
from flowpilot.identity import tenant_dir
from flowpilot.store import Store


def bot_identity(config: Feishu, client: httpx.Client) -> str:
    base = "https://open.feishu.cn/open-apis"
    auth = client.post(
        base + "/auth/v3/tenant_access_token/internal",
        json={"app_id": config.app_id, "app_secret": config.secret.get_secret_value()},
    )
    auth.raise_for_status()
    data = auth.json()
    token = data.get("tenant_access_token")
    if data.get("code") != 0 or not isinstance(token, str) or not token:
        raise ConnectorError("Bot authentication failed.")
    info = client.get(
        base + "/bot/v3/info", headers={"Authorization": f"Bearer {token}"}
    )
    info.raise_for_status()
    data = info.json()
    identity = data.get("bot", {}).get("open_id")
    if (
        data.get("code") != 0
        or not isinstance(identity, str)
        or not identity.startswith("ou_")
    ):
        raise ConnectorError("Bot identity unavailable.")
    return identity


def receive(store: Store, config: Feishu, bot: str, event: Any) -> int | None:
    """Accept only a human explicitly mentioning this bot in this group."""
    try:
        msg = event.event.message
        if (
            event.header.app_id != config.app_id
            or event.header.event_type != "im.message.receive_v1"
            or event.event.sender.sender_type != "user"
            or msg.chat_type != "group"
            or msg.chat_id != config.chat_id
            or msg.message_type != "text"
            or not re.fullmatch(r"om_[a-zA-Z0-9_-]{1,200}", msg.message_id)
            or not isinstance(msg.content, str)
            or len(msg.content) > 16384
        ):
            return None
        body = json.loads(msg.content)["text"]
        if not isinstance(body, str):
            return None
        keys = {
            mention.key
            for mention in msg.mentions or []
            if mention.id
            and mention.id.open_id == bot
            and re.fullmatch(r"@_user_\d+", mention.key)
        }
        if not keys:
            return None
        pattern = "|".join(re.escape(key) for key in keys)
        body, count = re.subn(rf"(?:{pattern})(?!\d)", " ", body)
        body = body.strip()
        if not count or not 1 <= len(body) <= 500 or "\x00" in body:
            return None
    except (AttributeError, TypeError, KeyError, ValueError, RecursionError):
        return None
    digest = hashlib.sha256(f"{config.app_id}:{msg.message_id}".encode()).hexdigest()
    return store.import_feishu(body, digest, config.route())


def listen(root: Path, tenant: str) -> None:
    workspace = tenant_dir(root, tenant)
    folder = os.getenv("FLOWPILOT_CONNECTORS_DIR")
    if not folder or not (root / "members.db").is_file():
        raise ValueError("Specify a team workspace and FLOWPILOT_CONNECTORS_DIR.")
    with closing(sqlite3.connect(root / "members.db")) as db:
        if not db.execute(
            "SELECT 1 FROM members WHERE tenant=? AND role='reviewer'", (tenant,)
        ).fetchone():
            raise ValueError("Tenant needs a reviewer.")
    config = settings(Path(folder), tenant).feishu
    if not config:
        raise ValueError("No Feishu configuration for this tenant.")
    import lark_oapi as lark

    with httpx.Client(timeout=10, trust_env=False) as client:
        bot = bot_identity(config, client)
    store = Store(workspace)

    def handle(event: Any) -> None:
        ticket = receive(store, config, bot, event)
        if ticket is not None:
            print(f"飞书工单 #{ticket:04d} 已创建", flush=True)

    handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(handle)
        .build()
    )
    print("机器人身份已核实，正在连接飞书…", flush=True)

    # SDK connection logs include signed URLs. Emit only fixed status strings.
    def status(record: logging.LogRecord) -> bool:
        if record.getMessage().startswith("connected to "):
            print("飞书长连接已建立，等待群内 @机器人。", flush=True)
        elif record.levelno >= logging.ERROR:
            print("连接或事件处理异常，请检查网络和工作区。", flush=True)
        return False

    logger = logging.getLogger("Lark")
    logger.addFilter(status)
    try:
        lark.ws.Client(
            config.app_id,
            config.secret.get_secret_value(),
            event_handler=handler,
            log_level=lark.LogLevel.INFO,
        ).start()
    finally:
        logger.removeFilter(status)
