from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def today_date() -> date:
    return date.today()


def iso_at(days_ago: int = 0, *, hour: int = 10, minute: int = 0) -> str:
    day = date.today() - timedelta(days=days_ago)
    return datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute).isoformat()


def day_at(days_ago: int = 0) -> str:
    return (date.today() - timedelta(days=days_ago)).isoformat()


def jdumps(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def jloads(value: Any, default: Any = None):
    if value in (None, ""):
        return default if default is not None else {}
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default if default is not None else {}


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def mask_phone(phone: str) -> str:
    if len(phone) < 7:
        return phone
    return f"{phone[:3]}****{phone[-4:]}"


def find_order_number(text: str) -> str | None:
    match = re.search(r"\b(ZY\d{10,18})\b", text.upper())
    return match.group(1) if match else None


def truncate(text: str, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"
