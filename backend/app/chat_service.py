"""Conversation application service: persistence, graph invocation, QA sampling."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from . import graph, qa, tickets
from .db import get_conn, query_all, query_one
from .utils import jloads, jdumps, now_iso, truncate

logger = logging.getLogger("zhiyu.chat")

DEFAULT_TITLE = "新对话"


def _parse_meta(value) -> dict:
    if isinstance(value, dict):
        return value
    return jloads(value, {}) or {}


def _parse_message(row: dict | None) -> dict | None:
    if not row:
        return None
    message = dict(row)
    message["meta"] = _parse_meta(message.get("meta"))
    return message


def _session_row(session_id: str) -> dict | None:
    return query_one(
        """SELECT c.*, cu.name AS customer_name, cu.member_level, cu.city
        FROM conversations c LEFT JOIN customers cu ON cu.id = c.customer_id
        WHERE c.session_id = ?""",
        (session_id,),
    )


def create_session(customer_id: str, title: str | None = None, session_id: str | None = None) -> dict:
    if not query_one("SELECT id FROM customers WHERE id = ?", (customer_id,)):
        raise ValueError("客户不存在")
    if not session_id:
        session_id = f"S{datetime.now().strftime('%m%d%H%M')}{uuid.uuid4().hex[:4].upper()}"
    now = now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO conversations
            (session_id, customer_id, status, title, intent, started_at, last_active_at, escalated, message_count)
            VALUES (?, ?, 'ai', ?, NULL, ?, ?, 0, 0)""",
            (session_id, customer_id, title or DEFAULT_TITLE, now, now),
        )
    return _session_row(session_id) or {"session_id": session_id, "customer_id": customer_id}


def get_session(session_id: str) -> dict | None:
    session = _session_row(session_id)
    if not session:
        return None
    rows = query_all("SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC", (session_id,))
    messages = [_parse_message(row) for row in rows]
    ticket = tickets.find_open_ticket(session_id)
    if not ticket:
        latest = query_one(
            "SELECT * FROM tickets WHERE session_id = ? ORDER BY id DESC LIMIT 1", (session_id,)
        )
        ticket = tickets.get_ticket(ticket_id=latest["id"]) if latest else None
    return {"session": session, "messages": messages, "ticket": ticket}


def list_sessions(
    customer_id: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[dict]:
    sql = """SELECT c.*, cu.name AS customer_name, cu.member_level,
                    (SELECT content FROM messages m WHERE m.session_id = c.session_id ORDER BY m.id DESC LIMIT 1) AS last_message,
                    (SELECT ticket_no FROM tickets t WHERE t.session_id = c.session_id ORDER BY t.id DESC LIMIT 1) AS last_ticket_no
             FROM conversations c LEFT JOIN customers cu ON cu.id = c.customer_id WHERE 1=1"""
    params: list = []
    if customer_id:
        sql += " AND c.customer_id = ?"
        params.append(customer_id)
    if status and status != "all":
        sql += " AND c.status = ?"
        params.append(status)
    sql += " ORDER BY c.last_active_at DESC, c.session_id DESC LIMIT ?"
    params.append(limit)
    rows = query_all(sql, params)
    for row in rows:
        row["last_message"] = truncate(str(row.get("last_message") or ""), 80)
    return rows


def session_counts() -> dict:
    total = query_one("SELECT COUNT(*) AS n FROM conversations")["n"]
    ai = query_one("SELECT COUNT(*) AS n FROM conversations WHERE status = 'ai'")["n"]
    human = query_one("SELECT COUNT(*) AS n FROM conversations WHERE status = 'human'")["n"]
    messages = query_one("SELECT COUNT(*) AS n FROM messages")["n"]
    return {"total": total, "ai": ai, "human": human, "messages": messages}


def _append_message(session_id: str, role: str, content: str, meta: dict | None = None) -> dict:
    now = now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO messages (session_id, role, content, meta, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, jdumps(meta or {}), now),
        )
        message_id = int(cur.lastrowid)
        conn.execute(
            """UPDATE conversations SET last_active_at = ?, message_count = message_count + 1
            WHERE session_id = ?""",
            (now, session_id),
        )
    return query_one("SELECT * FROM messages WHERE id = ?", (message_id,)) or {
        "id": message_id,
        "session_id": session_id,
        "role": role,
        "content": content,
        "meta": meta or {},
        "created_at": now,
    }


def _history(session_id: str, limit: int = 20) -> list[dict]:
    rows = query_all(
        """SELECT role, content, meta, created_at FROM (
            SELECT id, role, content, meta, created_at FROM messages
            WHERE session_id = ? ORDER BY id DESC LIMIT ?
        ) ORDER BY id ASC""",
        (session_id, limit),
    )
    messages = []
    for row in rows:
        message = dict(row)
        message["meta"] = _parse_meta(message.get("meta"))
        messages.append(message)
    return messages


def _needs_auto_qa(conversation: dict, meta: dict) -> bool:
    if meta.get("handoff_created"):
        return True
    if conversation.get("status") == "ai" and int(conversation.get("message_count") or 0) % 4 == 0:
        return True
    return False


def send_message(
    customer_id: str | None,
    content: str,
    session_id: str | None = None,
    channel: str = "web",
) -> dict:
    text = (content or "").strip()
    if not text:
        raise ValueError("消息不能为空")
    if not customer_id and not session_id:
        raise ValueError("缺少客户信息")

    if session_id:
        conversation = _session_row(session_id)
        if not conversation:
            if not customer_id:
                raise ValueError("会话不存在")
            conversation = create_session(customer_id, session_id=session_id)
        else:
            customer_id = conversation["customer_id"]
    else:
        conversation = create_session(customer_id or "")

    session_id = conversation["session_id"]
    customer_id = conversation["customer_id"]
    existing_ticket = tickets.find_open_ticket(session_id) if conversation.get("status") == "human" else None

    # Keep a stable conversation title derived from the first buyer message.
    with get_conn() as conn:
        conn.execute(
            """UPDATE conversations SET title = ?, intent = COALESCE(intent, 'general')
            WHERE session_id = ? AND (title IS NULL OR title = '' OR title = ?)""",
            (truncate(text.replace("\n", " "), 30), session_id, DEFAULT_TITLE),
        )

    user_row = _append_message(session_id, "buyer", text, {"channel": channel})
    if existing_ticket:
        tickets.append_ticket_message(existing_ticket["id"], "buyer", text)

    history = _history(session_id)
    # The current buyer message was just persisted; pass the history *before* it.
    history = history[:-1]
    try:
        result = graph.run_agent(session_id, customer_id, text, history=history, profile={})
    except Exception as exc:  # The graph must never take the customer conversation down.
        logger.exception("AI graph failed for session %s", session_id)
        fallback = (
            "抱歉，智能客服暂时遇到一点技术问题，没能完成这次查询。"
            "我已经记录下您的问题，您可以稍后重试，或回复「转人工」由人工专员协助。"
        )
        assistant_row = _append_message(
            session_id,
            "assistant",
            fallback,
            {"type": "ai", "agent": "系统兜底", "intent": "general", "error": str(exc)[:200]},
        )
        updated = _session_row(session_id) or conversation
        return {
            "session": updated,
            "conversation": updated,
            "message": _parse_message(assistant_row),
            "reply": fallback,
            "agent": "系统兜底",
            "intent": "general",
            "user_message": _parse_message(user_row),
            "qa": None,
            "error": "graph_failed",
        }

    meta = dict(result.get("meta") or {})
    reply = str(result.get("reply") or "").strip()
    if not reply:
        reply = "抱歉，这次没有生成有效回复，请再描述一下您的需求。"
        meta.setdefault("agent", "系统兜底")
        meta.setdefault("intent", result.get("intent") or "general")

    intent = str(result.get("intent") or meta.get("intent") or "general")
    agent = str(result.get("agent") or meta.get("agent") or "通用服务 Agent")

    # Ensure the new reply is visible to the human agent after handoff.
    with get_conn() as conn:
        conn.execute(
            "UPDATE conversations SET intent = ?, title = CASE WHEN title IS NULL OR title = '' OR title = ? THEN ? ELSE title END WHERE session_id = ?",
            (intent, DEFAULT_TITLE, truncate(text.replace("\n", " "), 30), session_id),
        )
    assistant_row = _append_message(session_id, "assistant", reply, meta)

    ticket_after = tickets.find_open_ticket(session_id)
    if ticket_after and (meta.get("handoff") or meta.get("handoff_created")):
        tickets.append_ticket_message(ticket_after["id"], "ai", reply)

    conversation = _session_row(session_id) or conversation
    qa_sample = None
    if _needs_auto_qa(conversation, meta):
        try:
            qa_sample = qa.score_conversation(session_id)
        except Exception:
            logger.exception("Auto QA failed for session %s", session_id)
            qa_sample = None
        if qa_sample:
            meta["qa"] = {
                "sample_no": qa_sample.get("sample_no"),
                "total_score": qa_sample.get("total_score"),
                "verdict": qa_sample.get("verdict"),
                "status": qa_sample.get("status"),
            }
            with get_conn() as conn:
                conn.execute(
                    "UPDATE messages SET meta = ? WHERE id = ?", (jdumps(meta), assistant_row["id"])
                )
            assistant_row = query_one("SELECT * FROM messages WHERE id = ?", (assistant_row["id"],)) or assistant_row

    conversation = _session_row(session_id) or conversation
    return {
        "session": conversation,
        "conversation": conversation,
        "message": _parse_message(assistant_row),
        "reply": reply,
        "agent": agent,
        "intent": intent,
        "tool_calls": result.get("tool_calls") or [],
        "citations": result.get("citations") or [],
        "products": result.get("products") or [],
        "orders": result.get("orders") or [],
        "tracking": result.get("tracking") or {},
        "eligibility": result.get("eligibility") or {},
        "return_case": result.get("return_case") or {},
        "ticket": result.get("ticket") or {},
        "handoff": bool(result.get("handoff") or meta.get("handoff")),
        "qa": qa_sample,
        "user_message": _parse_message(user_row),
    }


def staff_reply(session_id: str, content: str, operator: str = "人工专员") -> dict:
    """Append a human-agent reply to the conversation and the open ticket."""
    text = (content or "").strip()
    if not text:
        raise ValueError("回复不能为空")
    conversation = _session_row(session_id)
    if not conversation:
        raise KeyError("会话不存在")
    ticket = tickets.find_open_ticket(session_id)
    if not ticket:
        raise ValueError("该会话没有进行中的人工工单")
    if ticket.get("assignee") is None:
        tickets.accept_ticket(ticket["id"], operator)
    tickets.append_ticket_message(ticket["id"], "human", text)
    row = _append_message(session_id, "assistant", text, {"type": "human", "agent": f"人工客服 {operator}", "human": True})
    return {"ok": True, "message": _parse_message(row), "ticket": tickets.get_ticket(ticket["id"])}


def reset_conversation(session_id: str) -> bool:
    conversation = _session_row(session_id)
    if not conversation:
        return False
    with get_conn() as conn:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute(
            "UPDATE conversations SET status = 'ai', escalated = 0, message_count = 0, intent = NULL, title = ? WHERE session_id = ?",
            (DEFAULT_TITLE, session_id),
        )
    return True
