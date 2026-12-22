from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterable, Iterator

from .config import settings

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    member_level TEXT NOT NULL DEFAULT '普通会员',
    city TEXT,
    avatar_color TEXT,
    preferences TEXT NOT NULL DEFAULT '[]',
    sizes TEXT NOT NULL DEFAULT '{}',
    joined_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    subtitle TEXT,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    original_price REAL,
    colors TEXT NOT NULL DEFAULT '[]',
    sizes TEXT NOT NULL DEFAULT '[]',
    stock TEXT NOT NULL DEFAULT '{}',
    fabric TEXT,
    selling_points TEXT NOT NULL DEFAULT '[]',
    image TEXT,
    rating REAL DEFAULT 4.8,
    reviews INTEGER DEFAULT 0,
    tag TEXT,
    is_new INTEGER DEFAULT 0,
    description TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    order_number TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    total_amount REAL NOT NULL,
    paid_amount REAL NOT NULL,
    coupon TEXT,
    created_at TEXT NOT NULL,
    paid_at TEXT,
    delivered_at TEXT,
    shipping_address TEXT,
    items TEXT NOT NULL,
    tracking TEXT NOT NULL DEFAULT '{}',
    note TEXT,
    FOREIGN KEY(customer_id) REFERENCES customers(id)
);

CREATE TABLE IF NOT EXISTS return_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_no TEXT NOT NULL UNIQUE,
    order_number TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT '退货退款',
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '待审核',
    refund_amount REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ai',
    title TEXT,
    intent TEXT,
    started_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL,
    escalated INTEGER NOT NULL DEFAULT 0,
    message_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES conversations(session_id)
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_no TEXT NOT NULL UNIQUE,
    session_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    order_number TEXT,
    subject TEXT NOT NULL,
    reason TEXT,
    priority TEXT NOT NULL DEFAULT '普通',
    status TEXT NOT NULL DEFAULT 'pending',
    source TEXT NOT NULL DEFAULT 'AI转人工',
    assignee TEXT,
    created_at TEXT NOT NULL,
    accepted_at TEXT,
    closed_at TEXT
);

CREATE TABLE IF NOT EXISTS ticket_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL,
    sender TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(ticket_id) REFERENCES tickets(id)
);

CREATE TABLE IF NOT EXISTS qa_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_no TEXT NOT NULL UNIQUE,
    session_id TEXT NOT NULL,
    customer_id TEXT,
    ticket_no TEXT,
    rule_score REAL NOT NULL,
    model_score REAL NOT NULL,
    total_score REAL NOT NULL,
    verdict TEXT NOT NULL,
    dimensions TEXT NOT NULL DEFAULT '{}',
    issues TEXT NOT NULL DEFAULT '[]',
    summary TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    reviewed_by TEXT,
    reviewed_at TEXT,
    review_note TEXT
);

CREATE TABLE IF NOT EXISTS knowledge_docs (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    scope TEXT NOT NULL,
    category TEXT,
    product_id TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    content TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS coupons (
    code TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    rule TEXT NOT NULL,
    amount REAL NOT NULL,
    min_spend REAL NOT NULL,
    expires_at TEXT NOT NULL,
    description TEXT
);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, id);
CREATE INDEX IF NOT EXISTS idx_ticket_messages ON ticket_messages(ticket_id, id);
CREATE INDEX IF NOT EXISTS idx_qa_created ON qa_samples(created_at, id);
CREATE INDEX IF NOT EXISTS idx_conversations_customer ON conversations(customer_id);
"""


_tenant_id_var: ContextVar[str | None] = ContextVar("zhiyu_tenant_id", default=None)


def current_tenant_id() -> str | None:
    """Tenant bound to the current request / task, or None outside a scope."""
    return _tenant_id_var.get()


@contextmanager
def tenant_scope(tenant_id: str) -> Iterator[None]:
    """Bind every business query inside this block to one tenant database.

    The tenant id comes from the verified JWT, never from a request parameter.
    Each tenant owns an independent SQLite file, so business SQL does not need
    a tenant_id column and one shop can never see another shop's rows.
    """
    target = settings.tenant_db_path(tenant_id)
    settings.tenants_dir.mkdir(parents=True, exist_ok=True)
    token = _tenant_id_var.set(tenant_id)
    try:
        yield
    finally:
        _tenant_id_var.reset(token)


def _resolve_db_path(path: Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    tenant_id = current_tenant_id()
    if not tenant_id:
        raise RuntimeError("未设置租户上下文，拒绝访问业务数据库")
    return settings.tenant_db_path(tenant_id)


def _connect(path: Path | None = None) -> sqlite3.Connection:
    target = _resolve_db_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def get_conn():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def reset_db() -> None:
    """Drop every domain table and rebuild an empty schema."""
    with get_conn() as conn:
        for table in [
            "ticket_messages",
            "tickets",
            "qa_samples",
            "return_cases",
            "messages",
            "conversations",
            "orders",
            "products",
            "customers",
            "knowledge_docs",
            "coupons",
        ]:
            conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.execute("DELETE FROM sqlite_sequence") if _has_sequence(conn) else None
    init_db()


def _has_sequence(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
    ).fetchone()
    return row is not None


def query_all(sql: str, params: Iterable[Any] = ()) -> list[dict]:
    with get_conn() as conn:
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    with get_conn() as conn:
        cur = conn.execute(sql, tuple(params))
        return int(cur.lastrowid)
