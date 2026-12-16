import json

import httpx
import pytest

from flowpilot.connectors import Business, Connections, ConnectorError
from flowpilot.store import Conflict, Store


@pytest.fixture
def config():
    return Connections.model_validate(
        {
            "odoo": {
                "origin": "https://odoo.invalid",
                "database": "test",
                "key": "fixture-key",
            },
            "feishu": {
                "app_id": "cli_fake",
                "secret": "fixture-key",
                "chat_id": "oc_team",
                "label": "test",
            },
        }
    )


@pytest.mark.parametrize(
    ("ref", "model", "field", "value"),
    [
        ("SO-15", "sale.order", "state", "sale"),
        ("CRM-15", "crm.lead", "stage_id", [2, "Won"]),
    ],
)
def test_odoo(config, ref, model, field, value):
    def handle(req):
        assert req.url.path == f"/json/2/{model}/search_read"
        assert req.headers["X-Odoo-Database"] == "test"
        assert req.headers["Authorization"] == "Bearer fixture-key"
        payload = json.loads(req.content)
        assert payload["domain"] == [["id", "=", 15]]
        assert payload["fields"] == ["id", field]
        return httpx.Response(200, json=[{"id": 15, field: value}])

    adapter = Business(config, httpx.MockTransport(handle))
    assert adapter.lookup("工单" + ref, ref)["status"] in ("sale", "Won")
    with pytest.raises(ConnectorError):
        adapter.lookup("SO-158", ref)
    assert "fixture-key" not in repr(adapter)


@pytest.mark.parametrize("timeout", [True, False])
def test_feishu_requires_approval_and_reserves_once(config, tmp_path, timeout):
    store = Store(tmp_path)
    run = store.start(store.create("invoice"))
    calls = []

    def handle(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(200, json={"code": 0, "tenant_access_token": "token"})
        assert req.headers["Authorization"] == "Bearer token"
        assert req.url.params["receive_id_type"] == "chat_id"
        payload = json.loads(req.content)
        assert json.loads(payload["content"])["text"] == run["draft"]
        assert payload["receive_id"] == "oc_team"
        if timeout:
            raise httpx.ReadTimeout("fixture-key")
        return httpx.Response(200, json={"code": 0})

    adapter = Business(config, httpx.MockTransport(handle))

    def send():
        return adapter.notify(store, run["id"], "test", "oc_team")

    with pytest.raises(Conflict):
        send()
    assert not calls
    store.decide(run["id"], "approve")
    if timeout:
        with pytest.raises(ConnectorError) as error:
            send()
        assert "fixture-key" not in str(error.value)
    else:
        assert send()["status"] == "delivered"
    with pytest.raises(Conflict):
        send()
    assert len(calls) == 2
    assert store.get(run["id"])["notice"] == ("unknown" if timeout else "delivered")
