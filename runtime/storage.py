"""Open the small SQLite store and apply local migrations atomically."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import threading

from runtime.errors import BusinessError

BASE = Path(__file__).resolve().parents[1]
DOMAIN = BASE / "domain"
MIGRATIONS = sorted((DOMAIN / "migrations").glob("*.sql"))

# The command dispatcher runs many short transactions against one store in a
# test/request thread.  Opening and tearing down a WAL connection per command
# dominates latency on some filesystems (slow WAL checkpoint/fsync on close);
# a thread-local connection reused across transactions keeps commit costs at
# microseconds while every command still gets its own BEGIN/commit boundary
# and its audit event in the same transaction.
_thread_local = threading.local()


def location():
    return Path(os.environ.get("SERVICE_DATABASE", "./data/service.sqlite3"))


def statements(path):
    buffer = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        buffer.append(line)
        value = "".join(buffer)
        if sqlite3.complete_statement(value):
            yield value.strip()
            buffer.clear()
    if any(line.strip() and not line.lstrip().startswith("--") for line in buffer):
        raise RuntimeError(f"Incomplete SQL in {path.name}")


def initialize(conn):
    schema = DOMAIN / "schema.sql"
    migrations = MIGRATIONS
    known = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_metadata'"
    ).fetchone()
    if known and not migrations and conn.execute(
        "SELECT 1 FROM service_metadata WHERE name='schema:domain'"
    ).fetchone():
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in statements(BASE / "runtime" / "schema.sql"):
            conn.execute(sql)
        for key, path in [("schema:domain", schema), *((f"schema:{p.name}", p) for p in migrations)]:
            if not path.is_file() or conn.execute(
                "SELECT 1 FROM service_metadata WHERE name=?", (key,),
            ).fetchone():
                continue
            for sql in statements(path):
                conn.execute(sql)
            conn.execute("INSERT INTO service_metadata VALUES (?, 'applied')", (key,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def connect(path=None):
    path = Path(path) if path is not None else location()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        # WAL + NORMAL keeps per-command audit commits off the fsync hot path
        # while retaining atomic commits and rollback semantics.
        conn.execute("PRAGMA synchronous=NORMAL")
        initialize(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def _thread_connections():
    connections = getattr(_thread_local, "connections", None)
    if connections is None:
        connections = {}
        _thread_local.connections = connections
    return connections


def _database_key(path=None):
    target = Path(path) if path is not None else location()
    try:
        return str(target.resolve())
    except OSError:
        return str(target)


def pooled_connect(path=None):
    """Return the thread-local reusable connection for ``path``."""
    key = _database_key(path)
    connections = _thread_connections()
    conn = connections.get(key)
    if conn is None:
        conn = connect(path)
        connections[key] = conn
    return conn


@contextmanager
def transaction(path=None, *, write=True):
    conn = pooled_connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except sqlite3.IntegrityError as error:
        conn.rollback()
        raise BusinessError("This record conflicts with persistent constraints", code="constraint") from error
    except BaseException:
        conn.rollback()
        raise
