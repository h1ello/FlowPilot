import re
import secrets

import pytest
from fastapi.testclient import TestClient

from flowpilot.identity import Principal, provision
from flowpilot.web import create_app


def test_team_boundaries(tmp_path):
    secret = secrets.token_urlsafe(24)
    for user in (
        Principal("east", "amy", "operator"),
        Principal("east", "ben", "reviewer"),
        Principal("west", "cam", "reviewer"),
    ):
        provision(tmp_path, user, secret)
    with pytest.raises(ValueError):
        provision(tmp_path, Principal("west", "amy", "reviewer"), secret)
    assert secret.encode() not in (tmp_path / "members.db").read_bytes()
    with TestClient(create_app(tmp_path), base_url="http://localhost") as c:
        assert c.get("/api/tickets").status_code == 401
        assert c.get("/", auth=("amy", "wrong")).status_code == 401

        def login(user):
            c.auth = (user, secret)
            home = c.get("/")
            assert home.status_code == 200
            token = re.search('name="csrf" content="([^"]+)"', home.text)[1]
            c.headers.update({"origin": "http://localhost", "x-csrf-token": token})
            return token

        token = login("amy")
        c.post("/api/tickets", json={"body": "invoice"})
        r = c.post("/api/tickets/1/run", json={}).json()
        url = "/api/runs/" + r["id"]
        decision = url + "/decision"
        data = {"action": "approve", "reviewer": "spoof"}
        assert c.post(decision, json=data).status_code == 403
        login("cam")
        assert c.get("/api/tickets").json() == []
        assert c.get(url).status_code == 404
        assert c.post(decision, json=data).status_code == 404
        assert c.get("/api/metrics").json()["avg_ms"] is None
        login("ben")
        assert (
            c.post(decision, json=data, headers={"x-csrf-token": token}).status_code
            == 403
        )
        assert c.post(decision, json=data).json()["reviewer"] == "ben"


def test_no_fallback_or_traversal(tmp_path):
    with pytest.raises(ValueError):
        create_app(tmp_path, team=True)
    with pytest.raises(ValueError):
        provision(tmp_path, Principal("../x", "amy", "operator"), "placeholder-secret")
    with pytest.raises(ValueError):
        create_app(tmp_path / "tenants" / "org-east")
