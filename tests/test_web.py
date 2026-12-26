import re

import pytest
from fastapi.testclient import TestClient

from flowpilot.web import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as c:
        home = c.get("/")
        assert "客服工作台" in home.text
        token = re.search('name="csrf" content="([^"]+)"', home.text)[1]
        c.headers.update({"origin": "http://127.0.0.1", "x-csrf-token": token})
        yield c


def test_browser_flow(client):
    t = client.post("/api/tickets", json={"body": "invoice"}).json()
    assert client.get("/api/tickets/1").json() == t
    assert client.post("/api/tickets/1/run", json={"mode": "live"}).status_code == 422
    r = client.post("/api/tickets/1/run", json={}).json()
    assert r["status"] == "pending"
    url = "/api/runs/" + r["id"]
    assert client.get(url).json()["draft"] == r["draft"]
    assert (
        client.post(url + "/decision", json={"action": "approve"}).json()["status"]
        == "sent"
    )
    assert client.post(url + "/decision", json={"action": "approve"}).status_code == 409
    assert client.get("/api/metrics").json()["tokens"] is None
    report = client.post("/api/evaluations").json()
    assert client.get("/api/evaluations/1").json() == report


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "http://untrusted.invalid"},
        {"x-csrf-token": "bad"},
        {"host": "bad.invalid"},
    ],
)
def test_origin_and_csrf(client, headers):
    result = client.post("/api/tickets", headers=headers, json={"body": "test"})
    assert result.status_code in (400, 403)
    assert client.get("/api/tickets").json() == []


def test_validation(client):
    assert client.post("/api/tickets", json={"body": " "}).status_code == 422
    assert client.get("/api/tickets/999").status_code == 404
    assert client.get("/api/runs/fake").status_code == 404
    assert client.get("/api/evaluations/999").status_code == 404


def test_workbench_ui_assets_and_accessible_navigation(client):
    home = client.get("/").text
    assert 'aria-label="工作台导航"' in home
    assert 'aria-labelledby="modal-title"' in home
    assert 'id="new"' in home and 'id="page"' in home
    app = client.get("/assets/app.js")
    assert app.status_code == 200
    assert 'aria-current="page"' in app.text
    assert '<progress class="stage-track"' in app.text
    assert 'data-action="approve"' in app.text
    css = client.get("/assets/app.css")
    assert css.status_code == 200
    assert "prefers-reduced-motion" in css.text
    assert "progress.stage-track" in css.text
