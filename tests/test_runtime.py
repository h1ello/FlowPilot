import re
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from flowpilot.identity import Principal, provision
from flowpilot.store import QueueFull, Store
from flowpilot.web import create_app


def test_restart_claim_once_and_bound(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setattr("flowpilot.store.QUEUE_LIMIT", 1)
    job = store.start(store.create("invoice"), queued=True)
    assert job["status"] == "queued"
    with pytest.raises(QueueFull):
        store.start(store.create("invoice"), queued=True)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: Store(tmp_path).work_one(), range(4)))
    assert [r["id"] for r in results if r] == [job["id"]]
    assert store.get(job["id"])["status"] == "pending"


def test_background_and_private_metrics(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 4000)) as c:
        assert c.get("/readyz").status_code == 200
        token = re.search('name="csrf" content="([^"]+)"', c.get("/").text)[1]
        c.headers.update({"origin": "http://localhost", "x-csrf-token": token})
        c.post("/api/tickets", json={"body": "invoice"})
        response = c.post(
            "/api/tickets/1/run", json={}, headers={"Prefer": "respond-async"}
        )
        assert response.status_code == 202
        end = monotonic() + 15
        while monotonic() < end:
            if 'flowpilot_jobs_total{status="pending"} 1.0' in c.get("/metrics").text:
                break
            sleep(0.1)
        else:
            pytest.fail("Worker did not complete")
        assert c.get("/api/runs/" + response.json()["id"]).json()["status"] == "pending"
        assert "invoice" not in c.get("/metrics").text
        app.state.runtime.inflight = 128
        assert c.get("/").status_code == 503
        assert c.get("/healthz").status_code == 200


def test_public_requires_team_tls_and_private_probes(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOWPILOT_PUBLIC_HOST", "work.example.org")
    with pytest.raises(ValueError):
        create_app(tmp_path)
    provision(tmp_path, Principal("org", "alex", "operator"), "example-password")
    key = tmp_path / "seed"
    key.write_bytes(b"x" * 32)
    monkeypatch.setenv("FLOWPILOT_CSRF_KEY_FILE", str(key))
    with TestClient(create_app(tmp_path), base_url="https://work.example.org") as c:
        assert c.get("/metrics").status_code == 404
        assert c.get("http://work.example.org/").status_code == 403
        assert c.get("/").status_code == 401
        assert c.get("/", auth=("alex", "example-password")).status_code == 200
        provision(tmp_path, Principal("org", "alex", "operator"), "rotated-password")
        assert c.get("/", auth=("alex", "example-password")).status_code == 401
        for _ in range(11):
            assert (
                c.get("/", headers={"Authorization": "Basic invalid"}).status_code
                == 401
            )
        assert c.get("/", headers={"Authorization": "Basic invalid"}).status_code == 429
