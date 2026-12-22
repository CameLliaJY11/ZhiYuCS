from __future__ import annotations

from datetime import date

from .db import execute, get_conn, query_all, query_one
from .utils import now_iso, truncate

OPEN_STATUSES = ("pending", "processing")
SENDER_MAP = {
    "buyer": "buyer",
    "user": "buyer",
    "customer": "buyer",
    "assistant": "ai",
    "ai": "ai",
    "system": "system",
}


def _format_ticket(row: dict | None) -> dict | None:
    if not row:
        return None
    ticket = dict(row)
    ticket["message_count"] = query_one(
        "SELECT COUNT(*) AS n FROM ticket_messages WHERE ticket_id = ?", (ticket["id"],)
    )["n"]
    return ticket


def _next_ticket_no() -> str:
    prefix = f"TKT{date.today().strftime('%m%d')}"
    rows = query_all("SELECT ticket_no FROM tickets WHERE ticket_no LIKE ?", (prefix + "%",))
    seq = len(rows) + 1
    return f"{prefix}{seq:02d}"


def find_open_ticket(session_id: str) -> dict | None:
    row = query_one(
        """SELECT * FROM tickets WHERE session_id = ? AND status IN ('pending','processing')
        ORDER BY id DESC LIMIT 1""",
        (session_id,),
    )
    return _format_ticket(row)


def create_ticket(
    session_id: str,
    customer_id: str,
    subject: str,
    reason: str = "",
    order_number: str | None = None,
    priority: str = "普通",
    source: str = "AI转人工",
    context_limit: int = 10,
) -> dict:
    existing = find_open_ticket(session_id)
    if existing:
        return {"ok": True, "created": False, "ticket": existing, "summary": f"已存在进行中的工单 {existing['ticket_no']}"}

    session = query_one("SELECT * FROM conversations WHERE session_id = ?", (session_id,))
    if not session:
        return {"ok": False, "created": False, "error": "会话不存在，无法创建工单"}

    ticket_no = _next_ticket_no()
    now = now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO tickets
            (ticket_no, session_id, customer_id, order_number, subject, reason, priority, status, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
            (
                ticket_no,
                session_id,
                customer_id,
                order_number,
                truncate(subject, 80),
                truncate(reason, 300),
                priority,
                source,
                now,
            ),
        )
        ticket_id = int(cur.lastrowid)
        context = conn.execute(
            """SELECT role, content, created_at FROM messages WHERE session_id = ?
            ORDER BY id DESC LIMIT ?""",
            (session_id, context_limit),
        ).fetchall()
        for message in reversed(context):
            sender = SENDER_MAP.get(message["role"], "ai")
            conn.execute(
                "INSERT INTO ticket_messages (ticket_id, sender, content, created_at) VALUES (?, ?, ?, ?)",
                (ticket_id, sender, message["content"], message["created_at"]),
            )
        conn.execute(
            """UPDATE conversations SET status = 'human', escalated = 1, last_active_at = ?
            WHERE session_id = ?""",
            (now, session_id),
        )
    ticket = get_ticket(ticket_id)
    return {
        "ok": True,
        "created": True,
        "ticket": ticket,
        "summary": f"已创建工单 {ticket_no}",
    }


def get_ticket(ticket_id: int | None = None, ticket_no: str | None = None) -> dict | None:
    if ticket_id is not None:
        row = query_one("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        messages = query_all(
            "SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id ASC", (ticket_id,)
        )
    elif ticket_no:
        row = query_one("SELECT * FROM tickets WHERE ticket_no = ?", (ticket_no,))
        messages = (
            query_all(
                "SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id ASC", (row["id"],)
            )
            if row
            else []
        )
    else:
        return None
    if not row:
        return None
    ticket = _format_ticket(row)
    assert ticket is not None
    ticket["messages"] = messages
    ticket["customer"] = query_one(
        "SELECT id, name, member_level, city FROM customers WHERE id = ?", (ticket["customer_id"],)
    )
    return ticket


def list_tickets(
    status: str | None = None,
    customer_id: str | None = None,
    limit: int = 100,
) -> list[dict]:
    sql = """SELECT t.*, c.name AS customer_name, c.member_level
    FROM tickets t LEFT JOIN customers c ON c.id = t.customer_id WHERE 1=1"""
    params: list = []
    if status and status != "all":
        if status == "open":
            sql += " AND t.status IN ('pending','processing')"
        else:
            sql += " AND t.status = ?"
            params.append(status)
    if customer_id:
        sql += " AND t.customer_id = ?"
        params.append(customer_id)
    sql += """ ORDER BY CASE t.status WHEN 'pending' THEN 0 WHEN 'processing' THEN 1 ELSE 2 END,
             CASE t.priority WHEN '紧急' THEN 0 WHEN '高' THEN 1 ELSE 2 END, t.id DESC LIMIT ?"""
    params.append(limit)
    rows = query_all(sql, params)
    tickets = []
    for row in rows:
        ticket = _format_ticket(row)
        assert ticket is not None
        ticket["customer_name"] = row.get("customer_name")
        ticket["member_level"] = row.get("member_level")
        tickets.append(ticket)
    return tickets


def append_ticket_message(ticket_id: int, sender: str, content: str) -> dict:
    now = now_iso()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO ticket_messages (ticket_id, sender, content, created_at) VALUES (?, ?, ?, ?)",
            (ticket_id, sender, content, now),
        )
        # AI/buyer follow-up messages must not silently accept the ticket. A
        # ticket becomes "processing" only when a human agent takes it over.
        if sender == "human":
            conn.execute(
                "UPDATE tickets SET status = 'processing', accepted_at = COALESCE(accepted_at, ?) WHERE id = ? AND status = 'pending'",
                (now, ticket_id),
            )
    return {"ok": True, "summary": "工单消息已发送"}


def accept_ticket(ticket_id: int, assignee: str = "人工专员") -> dict:
    now = now_iso()
    with get_conn() as conn:
        conn.execute(
            "UPDATE tickets SET status = 'processing', assignee = ?, accepted_at = ? WHERE id = ? AND status != 'closed'",
            (assignee, now, ticket_id),
        )
        conn.execute(
            "INSERT INTO ticket_messages (ticket_id, sender, content, created_at) VALUES (?, 'system', ?, ?)",
            (ticket_id, f"{assignee} 已接入会话", now),
        )
    return {"ok": True, "ticket": get_ticket(ticket_id), "summary": "已接入工单"}


def close_ticket(ticket_id: int, note: str = "", operator: str = "人工专员") -> dict:
    now = now_iso()
    ticket = get_ticket(ticket_id)
    if not ticket:
        return {"ok": False, "error": "工单不存在"}
    with get_conn() as conn:
        conn.execute(
            "UPDATE tickets SET status = 'closed', closed_at = ?, assignee = COALESCE(assignee, ?) WHERE id = ?",
            (now, operator, ticket_id),
        )
        if note:
            conn.execute(
                "INSERT INTO ticket_messages (ticket_id, sender, content, created_at) VALUES (?, 'system', ?, ?)",
                (ticket_id, note, now),
            )
        conn.execute(
            "UPDATE conversations SET status = 'ai', escalated = 0 WHERE session_id = ?",
            (ticket["session_id"],),
        )
    return {"ok": True, "ticket": get_ticket(ticket_id), "summary": "工单已关闭，会话已交还 AI"}


def ticket_counts() -> dict:
    rows = query_all("SELECT status, COUNT(*) AS n FROM tickets GROUP BY status")
    counts = {row["status"]: row["n"] for row in rows}
    return {
        "pending": counts.get("pending", 0),
        "processing": counts.get("processing", 0),
        "closed": counts.get("closed", 0),
        "open": counts.get("pending", 0) + counts.get("processing", 0),
        "total": sum(counts.values()),
    }
