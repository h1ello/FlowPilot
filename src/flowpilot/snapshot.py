"""Offline, single-workspace SQLite snapshots; never replay deliveries."""

import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

FILES = ("tickets.db", "checkpoints.db", "receiver.db")
MANIFEST = "manifest.json"
FORMAT = 1


def _regular(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def _read_db(path: Path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def _hash(path: Path) -> dict:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"size": path.stat().st_size, "sha256": digest}


def _check_db(path: Path) -> None:
    with _read_db(path) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed.")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite foreign key check failed.")


def _check_workspace(root: Path, names: set[str]) -> dict:
    if "tickets.db" not in names:
        raise ValueError("Workspace ticket database is missing.")
    for name in names:
        _check_db(root / name)
    with _read_db(root / "tickets.db") as db:
        statuses = dict(db.execute("SELECT status,count(*) FROM runs GROUP BY status"))
        if statuses.get("queued") or statuses.get("running"):
            raise ValueError("Drain queued and running jobs before backup or restore.")
        if db.execute(
            "SELECT 1 FROM outbox o LEFT JOIN dispatch d ON o.run=d.run "
            "WHERE d.completed IS NULL LIMIT 1"
        ).fetchone():
            raise ValueError(
                "Reconcile incomplete local dispatch before backup or restore."
            )
        if db.execute(
            "SELECT 1 FROM decisions a LEFT JOIN outbox o ON a.run=o.run "
            "WHERE a.action IN ('approve','escalate') "
            "AND (o.run IS NULL OR o.kind != a.action) LIMIT 1"
        ).fetchone():
            raise ValueError("Approved decisions do not match the outbox.")
        if db.execute(
            "SELECT 1 FROM notices WHERE status IN ('sending','unknown') LIMIT 1"
        ).fetchone():
            raise ValueError(
                "Reconcile unresolved external delivery before backup or restore."
            )
        pending = {
            r[0] for r in db.execute("SELECT id FROM runs WHERE status='pending'")
        }
        receipts = {
            run: hashlib.sha256(json.dumps([kind, body]).encode()).hexdigest()
            for run, kind, body in db.execute(
                "SELECT o.run,o.kind,o.body FROM outbox o "
                "JOIN dispatch d ON o.run=d.run "
                "WHERE d.completed IS NOT NULL"
            )
        }
    if pending:
        if "checkpoints.db" not in names:
            raise ValueError("Pending review checkpoints are missing.")
        with _read_db(root / "checkpoints.db") as db:
            ids = {
                r[0] for r in db.execute("SELECT DISTINCT thread_id FROM checkpoints")
            }
        if not pending <= ids:
            raise ValueError("A pending review checkpoint is missing.")
    if receipts:
        if "receiver.db" not in names:
            raise ValueError("Local delivery receipts are missing.")
        with _read_db(root / "receiver.db") as db:
            recorded = dict(db.execute("SELECT run,digest FROM receipts"))
        if any(recorded.get(run) != digest for run, digest in receipts.items()):
            raise ValueError("Local delivery receipts do not match the outbox.")
    return {
        "runs": sum(statuses.values()),
        "pending": len(pending),
        "receipts": len(receipts),
    }


def _new_directory(source: Path, destination: Path) -> None:
    source, target = source.resolve(), destination.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("Use a separate destination outside the source workspace.")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Destination already exists; nothing was overwritten.")
    destination.mkdir(mode=0o700)


def _restrict(path: Path) -> None:
    # Windows directory/file ACLs are managed by the workspace owner.
    if os.name != "nt":
        path.chmod(0o600)


def _cleanup(directory: Path, created: list[Path]) -> None:
    # Only remove files this invocation created. Never recursively delete data.
    for path in created:
        path.unlink(missing_ok=True)
    try:
        directory.rmdir()
    except OSError:
        pass


def backup(source: Path, destination: Path) -> dict:
    """Snapshot one stopped workspace, excluding identity/configuration files."""
    if source.is_symlink() or not source.is_dir() or (source / "members.db").exists():
        raise ValueError("Select one existing workspace, not the team root.")
    names = set()
    for name in FILES:
        path = source / name
        if path.is_symlink() or (path.exists() and not _regular(path)):
            raise ValueError("Workspace database must be a regular file.")
        if path.is_file():
            names.add(name)
    # This is not a cross-database live transaction: the caller must stop all writers.
    _check_workspace(source, names)
    _new_directory(source, destination)
    created = []
    try:
        for name in sorted(names):
            target = destination / name
            created.append(target)
            with (
                _read_db(source / name) as original,
                closing(sqlite3.connect(target)) as copy,
            ):
                original.backup(copy)
                copy.execute("PRAGMA journal_mode=DELETE")
            _restrict(target)
        summary = _check_workspace(destination, names)
        manifest = {
            "format": FORMAT,
            "files": {name: _hash(destination / name) for name in sorted(names)},
        }
        path = destination / MANIFEST
        created.append(path)
        with path.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
            stream.write("\n")
        _restrict(path)
        return {"files": sorted(names), **summary}
    except BaseException:
        _cleanup(destination, created)
        raise


def _validate(snapshot: Path) -> tuple[dict, dict]:
    if (
        snapshot.is_symlink()
        or not snapshot.is_dir()
        or not _regular(snapshot / MANIFEST)
    ):
        raise ValueError("Snapshot manifest is missing.")
    manifest = json.loads((snapshot / MANIFEST).read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("format")) is not int
        or manifest["format"] != FORMAT
        or not isinstance(manifest.get("files"), dict)
    ):
        raise ValueError("Unsupported snapshot format.")
    files = manifest["files"]
    names = set(files)
    if not names <= set(FILES) or "tickets.db" not in names:
        raise ValueError("Invalid snapshot file list.")
    if {p.name for p in snapshot.iterdir()} != names | {MANIFEST}:
        raise ValueError("Unexpected or missing snapshot files.")
    for name, expected in files.items():
        path = snapshot / name
        if not _regular(path) or _hash(path) != expected:
            raise ValueError("Snapshot checksum mismatch.")
    report = {"files": sorted(names), **_check_workspace(snapshot, names)}
    return files, report


def verify(snapshot: Path) -> dict:
    """Validate the fixed file allowlist, hashes, and database relationships."""
    return _validate(snapshot)[1]


def restore(snapshot: Path, destination: Path) -> dict:
    """Restore to a new standalone workspace without launching workers."""
    files, summary = _validate(snapshot)
    if any((p / "members.db").exists() for p in destination.resolve().parents):
        raise ValueError(
            "Restore to an isolated standalone workspace, not a team root."
        )
    _new_directory(snapshot, destination)
    created = []
    try:
        for name in summary["files"]:
            target = destination / name
            created.append(target)
            # The verified source is expected to remain unchanged during restore.
            shutil.copyfile(snapshot / name, target)
            _restrict(target)
            if _hash(target) != files[name]:
                raise ValueError("Restored file does not match snapshot.")
        # Recheck snapshot hashes to catch a modified source during copying.
        if _validate(snapshot)[0] != files:
            raise ValueError("Snapshot changed during restore.")
        _check_workspace(destination, set(summary["files"]))
        return summary
    except BaseException:
        _cleanup(destination, created)
        raise
