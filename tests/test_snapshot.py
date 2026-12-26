import json
import re
import sqlite3
import sys
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from flowpilot.__main__ import main
from flowpilot.delivery import Job, receive
from flowpilot.identity import Principal, provision, tenant_dir
from flowpilot.snapshot import backup, restore, verify
from flowpilot.store import Conflict, Store
from flowpilot.web import create_app


def test_round_trip_pending_and_receipts(tmp_path):
    root = tmp_path / "workspace"
    store = Store(root)
    pending = store.start(store.create("invoice"))
    completed = store.start(store.create("30 名员工无法登录系统"))
    delivered = store.decide(completed["id"], "approve", reviewer="alice")
    assert delivered["status"] == "sent"
    with store.db() as db:
        receipt = db.execute("SELECT run,kind,body FROM outbox").fetchone()
        job = Job(**receipt, lease="offline")
    (root / "private-config.json").write_text("not copied")
    snapshot = tmp_path / "snapshot"
    target = tmp_path / "restored"
    summary = backup(root, snapshot)
    assert summary == verify(snapshot) == restore(snapshot, target)
    assert summary == {
        "files": ["checkpoints.db", "receiver.db", "tickets.db"],
        "runs": 2,
        "pending": 1,
        "receipts": 1,
    }
    assert not (snapshot / "private-config.json").exists()
    reopened = Store(target)
    assert reopened.get(completed["id"])["reviewer"] == "alice"
    with pytest.raises(Conflict):
        reopened.decide(completed["id"], "approve")
    receive(target, job)
    with closing(sqlite3.connect(target / "receiver.db")) as db:
        assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1
    assert reopened.decide(pending["id"], "reject")["status"] == "rejected"
    assert store.get(pending["id"])["status"] == "pending"


def test_new_workspace_and_no_overwrite(tmp_path):
    root = tmp_path / "working"
    Store(root)
    snapshot = tmp_path / "backup"
    backup(root, snapshot)
    assert verify(snapshot)["files"] == ["tickets.db"]
    with pytest.raises(ValueError, match="exists"):
        backup(root, snapshot)
    with pytest.raises(ValueError, match="exists"):
        restore(snapshot, root)
    with pytest.raises(ValueError, match="separate destination"):
        backup(root, root / "child")
    assert Store(root).tickets() == []


def test_refuse_in_flight_work(tmp_path):
    root = tmp_path / "working"
    store = Store(root)
    store.start(store.create("invoice"), queued=True)
    with pytest.raises(ValueError, match="Drain"):
        backup(root, tmp_path / "backup")
    assert not (tmp_path / "backup").exists()


def test_detect_mutated_file_and_unexpected_names(tmp_path):
    store = Store(tmp_path / "workspace")
    snapshot = tmp_path / "backup"
    backup(store.root, snapshot)
    extra = snapshot / "secret.txt"
    extra.write_text("not expected")
    with pytest.raises(ValueError, match="Unexpected"):
        verify(snapshot)
    extra.unlink()
    with (snapshot / "tickets.db").open("ab") as stream:
        stream.write(b"corrupted")
    with pytest.raises(ValueError, match="checksum"):
        restore(snapshot, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_reject_path_traversal_manifest_and_team_root(tmp_path):
    team = tmp_path / "team"
    provision(team, Principal("east", "reviewer", "reviewer"), "fictional-secret-123")
    east = tenant_dir(team, "east")
    Store(east)
    with pytest.raises(ValueError, match="team root"):
        backup(team, tmp_path / "bad")
    snapshot = tmp_path / "backup"
    backup(east, snapshot)
    assert not (snapshot / "members.db").exists()
    manifest = snapshot / "manifest.json"
    data = json.loads(manifest.read_text())
    data["files"]["../members.db"] = data["files"]["tickets.db"]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Invalid snapshot file list"):
        verify(snapshot)


def test_backup_cli_requires_offline_and_uses_real_entrypoint(
    tmp_path, monkeypatch, capsys
):
    root = tmp_path / "working"
    Store(root)
    snapshot = tmp_path / "backup"
    args = [
        "flowpilot",
        "backup",
        "--data-dir",
        str(root),
        "--destination",
        str(snapshot),
    ]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert not snapshot.exists()
    monkeypatch.setattr(sys, "argv", [*args, "--offline"])
    main()
    report = json.loads(capsys.readouterr().out)
    monkeypatch.setattr(
        sys, "argv", ["flowpilot", "verify-backup", "--snapshot", str(snapshot)]
    )
    main()
    assert json.loads(capsys.readouterr().out) == report
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "flowpilot",
            "restore-backup",
            "--snapshot",
            str(snapshot),
            "--destination",
            str(tmp_path / "restored"),
        ],
    )
    main()
    assert json.loads(capsys.readouterr().out) == report


def test_refuse_unresolved_dispatch_and_external_notice(tmp_path):
    store = Store(tmp_path / "workspace")
    run = store.start(store.create("invoice"))
    store.decide(run["id"], "approve")
    with store.db() as db:
        db.execute("UPDATE dispatch SET completed=NULL")
    snapshot = tmp_path / "backup"
    with pytest.raises(ValueError, match="incomplete local dispatch"):
        backup(store.root, snapshot)
    with store.db() as db:
        db.execute("UPDATE dispatch SET completed=CURRENT_TIMESTAMP")
        db.execute(
            "INSERT INTO notices(run,reviewer,nonce,destination,status) "
            "VALUES(?,?,?,?,?)",
            (run["id"], "demo", "fixture", "sample", "unknown"),
        )
    with pytest.raises(ValueError, match="unresolved external delivery"):
        backup(store.root, snapshot)
    assert not snapshot.exists()


def test_refuse_missing_pending_checkpoint(tmp_path):
    store = Store(tmp_path / "workspace")
    store.start(store.create("invoice"))
    with closing(sqlite3.connect(store.root / "checkpoints.db")) as db, db:
        db.execute("DELETE FROM checkpoints")
    with pytest.raises(ValueError, match="pending review checkpoint"):
        backup(store.root, tmp_path / "backup")


def test_snapshot_copies_committed_wal_data(tmp_path):
    root = tmp_path / "workspace"
    store = Store(root)
    with closing(sqlite3.connect(root / "tickets.db")) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        store.create("invoice")
        snapshot = tmp_path / "backup"
        target = tmp_path / "restored"
        backup(root, snapshot)
        restore(snapshot, target)
        assert Store(target).tickets()[0]["body"] == "invoice"
        assert not (snapshot / "tickets.db-wal").exists()


def test_restored_web_entrypoint_continues_review_without_replay(tmp_path):
    store = Store(tmp_path / "workspace")
    pending = store.start(store.create("invoice"))
    completed = store.start(store.create("invoice"))
    store.decide(completed["id"], "approve")
    snapshot = tmp_path / "backup"
    restored = tmp_path / "restored"
    backup(store.root, snapshot)
    restore(snapshot, restored)
    with TestClient(create_app(restored), base_url="http://127.0.0.1") as client:
        home = client.get("/")
        token = re.search('name="csrf" content="([^"]+)"', home.text)[1]
        client.headers.update({"origin": "http://127.0.0.1", "x-csrf-token": token})
        assert len(client.get("/api/tickets").json()) == 2
        reviewed = client.post(
            "/api/runs/" + completed["id"] + "/decision", json={"action": "approve"}
        )
        assert reviewed.status_code == 409
        result = client.post(
            "/api/runs/" + pending["id"] + "/decision", json={"action": "approve"}
        )
        assert result.status_code == 200 and result.json()["status"] == "sent"
    with closing(sqlite3.connect(restored / "receiver.db")) as db:
        assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 2
    assert store.get(pending["id"])["status"] == "pending"
