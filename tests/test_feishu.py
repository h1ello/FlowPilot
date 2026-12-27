import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest

from flowpilot.connectors import Business, Connections, ConnectorError, Feishu
from flowpilot.feishu import bot_identity, listen, receive
from flowpilot.store import Store


@pytest.fixture
def config():
    return Feishu(app_id="cli_test", secret="example", chat_id="oc_team", label="test")


def event():
    return {
        "schema": "2.0",
        "header": {
            "event_type": "im.message.receive_v1",
            "app_id": "cli_test",
            "event_id": "ev_1",
        },
        "event": {
            "sender": {"sender_type": "user"},
            "message": {
                "message_id": "om_42",
                "chat_type": "group",
                "chat_id": "oc_team",
                "message_type": "text",
                "content": json.dumps({"text": "@_user_1 如何申请发票？"}),
                "mentions": [{"id": {"open_id": "ou_bot"}, "key": "@_user_1"}],
            },
        },
    }


def parsed(payload):
    return json.loads(json.dumps(payload), object_hook=lambda d: SimpleNamespace(**d))


def test_real_sdk_dispatch(tmp_path, config):
    lark = pytest.importorskip("lark_oapi")
    store = Store(tmp_path)

    def handle(data):
        receive(store, config, "ou_bot", data)

    handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(handle)
        .build()
    )
    for idx in range(2):
        data = event()
        data["header"]["event_id"] = str(idx)
        handler._do_without_validation(json.dumps(data).encode())
    assert len(store.tickets()) == 1


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("chat_type", "p2p"),
        ("chat_id", "oc_else"),
        ("message_type", "image"),
        ("mentions", []),
        ("mentions", [{"id": {"open_id": "ou_else"}, "key": "@_user_1"}]),
        ("content", "bad"),
        ("content", '{"text":"hi"}'),
        ("content", '{"text":"@_user_10 hello"}'),
        ("content", '{"text":"@_user_1 "}'),
        ("content", json.dumps({"text": "@_user_1 " + "字" * 501})),
        ("message_id", None),
        ("message_id", "om_../"),
    ],
)
def test_ignore(tmp_path, config, key, value):
    data = event()
    data["event"]["message"][key] = value
    store = Store(tmp_path)
    assert receive(store, config, "ou_bot", parsed(data)) is None
    assert not store.tickets()


def test_wrong_sender_and_app(tmp_path, config):
    store = Store(tmp_path)
    data = parsed(event())
    data.event.sender.sender_type = "app"
    assert receive(store, config, "ou_bot", data) is None
    data.event.sender.sender_type = "user"
    data.header.app_id = "cli_other"
    assert receive(store, config, "ou_bot", data) is None
    assert not store.tickets()


def test_concurrent_redelivery_and_restart(tmp_path, config):
    store = Store(tmp_path)
    msg = parsed(event())
    msg.event.message.content = json.dumps({"text": "@_user_1 账号 user@example.com"})
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(
            pool.map(lambda _: receive(store, config, "ou_bot", msg), range(10))
        )
    assert results.count(1) == 1
    assert receive(Store(tmp_path), config, "ou_bot", msg) is None
    (ticket,) = store.tickets()
    assert ticket["body"] == "账号 [EMAIL]"
    assert ticket["from_feishu"] and ticket["status"] == "new"
    assert store.create("manual") == 2
    with store.db() as db:
        db.execute("DELETE FROM tickets WHERE id=1")
    assert receive(store, config, "ou_bot", msg) is None


def test_end_to_end(tmp_path, config):
    store = Store(tmp_path)
    ticket = receive(store, config, "ou_bot", parsed(event()))
    run = store.start(ticket)
    assert run["status"] == "pending"
    store.decide(run["id"], "approve")
    sent = []

    def handle(req):
        if req.url.path.endswith("/internal"):
            return httpx.Response(
                200, json={"code": 0, "tenant_access_token": "fixture"}
            )
        sent.append(json.loads(req.content))
        return httpx.Response(200, json={"code": 0})

    for target in [
        config.model_copy(update={"chat_id": "oc_else"}),
        config.model_copy(update={"app_id": "cli_else"}),
    ]:
        with pytest.raises(ConnectorError):
            Business(Connections(feishu=target), httpx.MockTransport(handle)).notify(
                store, run["id"], "reviewer", target.chat_id
            )
    assert not sent
    adapter = Business(Connections(feishu=config), httpx.MockTransport(handle))
    assert (
        adapter.notify(store, run["id"], "reviewer", config.chat_id)["status"]
        == "delivered"
    )
    assert len(sent) == 1 and sent[0]["receive_id"] == "oc_team"
    assert json.loads(sent[0]["content"])["text"] == run["draft"]


def test_identity(tmp_path, config):
    def handle(req):
        if req.url.path.endswith("/internal"):
            return httpx.Response(
                200, json={"code": 0, "tenant_access_token": "fixture"}
            )
        assert req.headers["Authorization"] == "Bearer fixture"
        return httpx.Response(200, json={"code": 0, "bot": {"open_id": "ou_bot"}})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert bot_identity(config, client) == "ou_bot"
    with pytest.raises(ValueError):
        listen(tmp_path, "east")
