import json
import re
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from flowpilot.connectors import Business, Connections, ConnectorError
from flowpilot.identity import Principal, provision
from flowpilot.store import Store
from flowpilot.web import create_app


def test_read_only_checks():
    paths = []

    def handle(request):
        paths.append(request.url.path)
        if request.url.host == "open.feishu.cn":
            return httpx.Response(
                200, json={"code": 0, "tenant_access_token": "test-only"}
            )
        assert json.loads(request.content) == {
            "domain": [["id", "=", 0]],
            "fields": ["id"],
            "limit": 1,
        }
        return httpx.Response(200, json=[])

    adapter = Business(
        Connections.model_validate(
            {
                "odoo": {
                    "origin": "https://odoo.invalid",
                    "database": "team",
                    "key": "fixture",
                },
                "feishu": {
                    "app_id": "cli_test",
                    "secret": "fake",
                    "chat_id": "oc_test",
                    "label": "Team",
                },
            }
        ),
        httpx.MockTransport(handle),
    )
    for key in ("odoo", "feishu"):
        assert adapter.check(key) is None
    assert paths == [
        "/json/2/sale.order/search_read",
        "/json/2/crm.lead/search_read",
        "/open-apis/auth/v3/tenant_access_token/internal",
    ]


def test_bound_repository_read():
    def handle(req):
        assert req.method == "GET"
        assert req.url.host == "api.github.com"
        assert req.url.path == "/repos/org/repo/issues/1"
        assert "authorization" not in req.headers
        return httpx.Response(
            200,
            json={
                "number": 1,
                "title": "invoice",
                "state": "open",
                "body": "private text",
                "pull_request": {},
            },
        )

    adapter = Business(
        Connections(github={"repository": "org/repo"}), httpx.MockTransport(handle)
    )
    assert adapter.issues(1) == [
        {"number": 1, "title": "invoice", "state": "open", "kind": "PR"}
    ]
    with pytest.raises(ValueError):
        Connections(github={"repository": "org/../private"})


@pytest.mark.parametrize("status", [200, 301, 403, 429, 500])
def test_fails_closed(status):
    def handle(req):
        return httpx.Response(
            status,
            json={"message": "sensitive"},
            headers={"Location": "https://other.invalid"},
        )

    adapter = Business(
        Connections(github={"repository": "org/repo"}), httpx.MockTransport(handle)
    )
    with pytest.raises(ConnectorError) as exc:
        adapter.issues()
    assert "sensitive" not in str(exc.value)


def test_concurrent_import(tmp_path):
    store = Store(tmp_path)
    with ThreadPoolExecutor(6) as pool:
        ids = list(
            pool.map(
                lambda _: store.create("invoice", source="github:org/repo#1"), range(12)
            )
        )
    assert len(set(ids)) == len(store.tickets()) == 1


def test_audit_and_tenant_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOWPILOT_CONNECTORS_DIR", str(tmp_path))
    (tmp_path / "east.json").write_text('{"github":{"repository":"org/repo"}}')
    for user in (
        Principal("east", "a", "operator"),
        Principal("east", "b", "reviewer"),
        Principal("west", "c", "reviewer"),
    ):
        provision(tmp_path, user, "fixture-password")
    item = {"number": 1, "title": "invoice", "kind": "Issue", "state": "open"}

    def fake(self, number=None):
        assert self.config.github.repository == "org/repo"
        return [item]

    monkeypatch.setattr(Business, "issues", fake)
    with TestClient(create_app(tmp_path), base_url="http://localhost") as c:

        def login(name):
            c.auth = (name, "fixture-password")
            token = re.search('name="csrf" content="([^"]+)"', c.get("/").text)[1]
            c.headers.update({"origin": "http://localhost", "x-csrf-token": token})

        login("a")
        url = "/api/connectors"
        check = url + "/github/check"
        add = url + "/github/import"
        assert c.get(url).status_code == 403
        assert c.post(check, json={}).status_code == 403
        login("b")
        assert c.post(check, json={}).json()["items"] == [item]
        payload = {"number": 1, "repository": "org/repo", "title": "invoice"}
        assert c.post(add, json={**payload, "title": "old"}).status_code == 409
        assert not c.get("/api/tickets").json()
        for _ in range(2):
            assert c.post(add, json=payload).json() == {"ticket": 1}
        assert len(c.get("/api/tickets").json()) == 1
        assert c.post(url + "/feishu/check", json={}).status_code == 502
        events = c.get(url).json()["events"]
        assert [e["outcome"] for e in events] == ["error", "ok", "ok", "error", "ok"]
        assert "invoice" not in json.dumps(events)
        login("c")
        assert c.get(url).json()["events"] == []
        assert c.post(add, json=payload).status_code == 409
        assert not c.get("/api/tickets").json()
