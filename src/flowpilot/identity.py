"""Local team identities. Resolve tenant and reviewer role on the server."""

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import Lock


@dataclass(frozen=True)
class Principal:
    tenant: str
    name: str
    role: str


def tenant_dir(root: Path, tenant: str) -> Path:
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", tenant):
        raise ValueError("Use a lowercase tenant slug.")
    return root / "tenants" / ("org-" + tenant)


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def provision(root: Path, member: Principal, password: str) -> None:
    tenant_dir(root, member.tenant)
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", member.name):
        raise ValueError("Use a lowercase user slug.")
    if member.role not in {"operator", "reviewer"} or not 12 <= len(password) <= 256:
        raise ValueError("Choose a valid role and a 12–256 character password.")
    root.mkdir(parents=True, exist_ok=True)
    salt = secrets.token_bytes(16)
    with closing(sqlite3.connect(root / "members.db")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS members(
            name TEXT PRIMARY KEY, tenant TEXT, role TEXT, salt BLOB, digest BLOB)""")
        cursor = db.execute(
            """INSERT INTO members VALUES(?,?,?,?,?)
            ON CONFLICT(name) DO UPDATE SET role=excluded.role,salt=excluded.salt,
            digest=excluded.digest WHERE members.tenant=excluded.tenant""",
            (member.name, member.tenant, member.role, salt, _derive(password, salt)),
        )
        if not cursor.rowcount:
            raise ValueError("Username already belongs to another tenant.")


_cache_key = secrets.token_bytes(32)
_verified: set[bytes] = set()
_lock = Lock()


def authenticate(root: Path, header: str) -> Principal | None:
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic" or len(encoded) > 2048:
        return None
    try:
        name, password = base64.b64decode(encoded, validate=True).decode().split(":", 1)
    except ValueError:
        return None
    with closing(sqlite3.connect(root / "members.db")) as db:
        row = db.execute(
            "SELECT tenant,role,salt,digest FROM members WHERE name=?", (name,)
        ).fetchone()
    # Bind a successful verification to the current database credential.
    # A role change or password rotation always reads the new row first.
    fingerprint = (
        hmac.digest(_cache_key, encoded.encode() + row[2] + row[3], "sha256")
        if row
        else None
    )
    with _lock:
        if fingerprint in _verified:
            return Principal(row[0], name, row[1])
    actual = _derive(password, row[2] if row else bytes(16))
    if row and hmac.compare_digest(actual, row[3]):
        with _lock:
            if len(_verified) >= 1024:
                _verified.clear()
            _verified.add(fingerprint)
        return Principal(row[0], name, row[1])
    return None
