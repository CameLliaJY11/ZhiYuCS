"""Authentication, roles and tenant control plane for ZhiYu.

Design
------
* ``data/auth.db`` is the control-plane database: tenants, staff accounts and
  an append-only authentication / membership audit trail.
* Every tenant owns a completely separate SQLite file under ``data/tenants``.
  A verified JWT binds the request to exactly one tenant scope, so business SQL
  can never read another shop's data.
* Only two staff roles exist: ``admin`` (店长 / 管理员) and ``operator`` (运营).
  Administrators additionally manage team members and reset demo data.
"""
from __future__ import annotations

import logging
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

import bcrypt
import jwt

from .config import settings
from .utils import new_id, now_iso, truncate

logger = logging.getLogger("zhiyu.auth")

ROLES = {"admin": "管理员", "operator": "运营"}
ROLE_TITLES = {"admin": "店长", "operator": "运营专员"}
PERMISSIONS = {
    "admin": ["team:manage", "demo:reset", "service:operate"],
    "operator": ["service:operate"],
}
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "zhiyu-cs"
JWT_AUDIENCE = "zhiyu-cs-web"
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

TENANT_SEEDS = [
    {
        "id": "zhiyu",
        "name": "织语 · 杭州旗舰店",
        "short_name": "杭州旗舰店",
        "city": "杭州",
        "plan": "旗舰店",
    },
    {
        "id": "xinan",
        "name": "织语 · 成都体验店",
        "short_name": "成都体验店",
        "city": "成都",
        "plan": "体验店",
    },
]

# Demo accounts shown on the login screen. Passwords meet the production rule
# (>= 8 chars, letter + digit) and can be changed from the Team workbench.
DEMO_PASSWORD = {"admin": "Admin@123456", "operator": "Ops@123456"}
USER_SEEDS = [
    {
        "id": "u_zhiyu_admin",
        "tenant_id": "zhiyu",
        "email": "admin@zhiyu.demo",
        "name": "闻笙",
        "role": "admin",
    },
    {
        "id": "u_zhiyu_ops",
        "tenant_id": "zhiyu",
        "email": "ops@zhiyu.demo",
        "name": "顾念",
        "role": "operator",
    },
    {
        "id": "u_xinan_admin",
        "tenant_id": "xinan",
        "email": "admin@xinan.demo",
        "name": "林屿",
        "role": "admin",
    },
    {
        "id": "u_xinan_ops",
        "tenant_id": "xinan",
        "email": "ops@xinan.demo",
        "name": "程澄",
        "role": "operator",
    },
]

EVENT_LABELS = {
    "login_success": "登录成功",
    "login_failed": "登录失败",
    "logout": "退出登录",
    "member_created": "新增成员",
    "member_updated": "成员变更",
    "demo_reset": "重置演示数据",
}
PUBLIC_API_PATHS = {"/api/health", "/api/auth/login"}

AUTH_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    short_name TEXT,
    city TEXT,
    plan TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'operator')),
    password_hash TEXT NOT NULL,
    title TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT,
    FOREIGN KEY(tenant_id) REFERENCES tenants(id)
);

CREATE TABLE IF NOT EXISTS auth_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT,
    user_id TEXT,
    email TEXT,
    event TEXT NOT NULL,
    detail TEXT,
    ip TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_users_tenant ON users(tenant_id);
CREATE INDEX IF NOT EXISTS idx_auth_events_tenant ON auth_events(tenant_id, id);
"""


class AuthError(Exception):
    """An expected authentication / authorisation failure (mapped to JSON)."""

    def __init__(self, detail: str, status_code: int = 401, code: str = "auth_error"):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.code = code


@contextmanager
def get_auth_conn() -> Iterator[sqlite3.Connection]:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.auth_db_path), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_auth_db() -> None:
    with get_auth_conn() as conn:
        conn.executescript(AUTH_SCHEMA)


def seed_auth() -> None:
    """Create the demo tenants and staff accounts exactly once.

    ``INSERT OR IGNORE`` semantics keep passwords / roles changed by an admin
    across restarts, and a demo-data reset never touches these accounts.
    """
    with get_auth_conn() as conn:
        for tenant in TENANT_SEEDS:
            conn.execute(
                """INSERT OR IGNORE INTO tenants (id, name, short_name, city, plan, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'active', ?)""",
                (
                    tenant["id"],
                    tenant["name"],
                    tenant["short_name"],
                    tenant["city"],
                    tenant["plan"],
                    now_iso(),
                ),
            )
        for seed in USER_SEEDS:
            exists = conn.execute("SELECT id FROM users WHERE email = ?", (seed["email"],)).fetchone()
            if exists:
                continue
            conn.execute(
                """INSERT INTO users
                (id, tenant_id, email, name, role, password_hash, title, is_active, token_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?)""",
                (
                    seed["id"],
                    seed["tenant_id"],
                    seed["email"],
                    seed["name"],
                    seed["role"],
                    _hash_password(DEMO_PASSWORD[seed["role"]]),
                    ROLE_TITLES[seed["role"]],
                    now_iso(),
                ),
            )


# ---------------------------------------------------------------------------
# Password and JWT helpers
# ---------------------------------------------------------------------------
def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def validate_password(password: str) -> None:
    if not isinstance(password, str) or len(password) < 8:
        raise AuthError("密码至少需要 8 位", 400, "weak_password")
    if len(password.encode("utf-8")) > 72:
        raise AuthError("密码过长（最多 72 字节）", 400, "weak_password")
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise AuthError("密码需同时包含字母和数字", 400, "weak_password")


def _jwt_secret() -> str:
    configured = (settings.jwt_secret or "").strip()
    if configured:
        return configured
    secret_file = settings.data_dir / ".jwt_secret"
    if secret_file.exists():
        value = secret_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(48)
    try:
        secret_file.write_text(value, encoding="utf-8")
    except OSError:  # read-only FS: still work for this process lifetime
        logger.warning("无法写入 JWT 密钥文件，使用本次进程临时密钥")
    return value


def _issue_token(user: dict, tenant_id: str) -> tuple[str, int]:
    minutes = max(5, int(settings.jwt_expire_minutes or 720))
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=minutes)
    claims = {
        "sub": str(user["id"]),
        "tid": tenant_id,
        "role": user["role"],
        "email": user["email"],
        "name": user["name"],
        "ver": int(user.get("token_version") or 0),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_hex(8),
    }
    token = jwt.encode(claims, _jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, minutes * 60


# ---------------------------------------------------------------------------
# Public representations
# ---------------------------------------------------------------------------
def _tenant_public(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "short_name": row.get("short_name"),
        "city": row.get("city"),
        "plan": row.get("plan"),
        "status": row.get("status", "active"),
        "created_at": row.get("created_at"),
    }


def _team_user(row: dict) -> dict:
    return {
        "id": row["id"],
        "tenant_id": row["tenant_id"],
        "email": row["email"],
        "name": row["name"],
        "role": row["role"],
        "role_label": ROLES.get(row["role"], row["role"]),
        "title": row.get("title"),
        "is_active": bool(row["is_active"]),
        "created_at": row.get("created_at"),
        "last_login_at": row.get("last_login_at"),
    }


def _user_context(row: dict, tenant: dict) -> dict:
    return {
        **_team_user(row),
        "tenant_id": tenant["id"],
        "tenant_name": tenant["name"],
        "tenant_short": tenant.get("short_name") or tenant["name"],
        "tenant_city": tenant.get("city"),
        "tenant_plan": tenant.get("plan"),
        "tenant_status": tenant.get("status", "active"),
    }


def permissions_for(role: str) -> list[str]:
    return list(PERMISSIONS.get(role, []))


def me_payload(user: dict) -> dict:
    tenant = {
        "id": user["tenant_id"],
        "name": user["tenant_name"],
        "short_name": user.get("tenant_short"),
        "city": user.get("tenant_city"),
        "plan": user.get("tenant_plan"),
        "status": user.get("tenant_status", "active"),
    }
    return {"user": user, "tenant": tenant, "permissions": permissions_for(user["role"])}


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------
def record_event(
    *,
    tenant_id: str | None,
    user_id: str | None,
    email: str | None,
    event: str,
    detail: str = "",
    ip: str = "",
    user_agent: str = "",
) -> None:
    try:
        with get_auth_conn() as conn:
            conn.execute(
                """INSERT INTO auth_events
                (tenant_id, user_id, email, event, detail, ip, user_agent, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tenant_id,
                    user_id,
                    (email or "")[:120],
                    event,
                    (detail or "")[:300],
                    (ip or "")[:64],
                    truncate(user_agent or "", 300),
                    now_iso(),
                ),
            )
    except Exception:  # auditing must never break the actual operation
        logger.exception("failed to record auth event %s", event)


def log_activity(actor: dict, event: str, detail: str = "", ip: str = "", user_agent: str = "") -> None:
    record_event(
        tenant_id=actor.get("tenant_id"),
        user_id=actor.get("id"),
        email=actor.get("email"),
        event=event,
        detail=detail,
        ip=ip,
        user_agent=user_agent,
    )


def list_events(tenant_id: str, limit: int = 20) -> list[dict]:
    with get_auth_conn() as conn:
        rows = conn.execute(
            """SELECT e.id, e.tenant_id, e.user_id, e.email, e.event, e.detail, e.ip,
                      e.user_agent, e.created_at, u.name AS actor_name
            FROM auth_events e LEFT JOIN users u ON u.id = e.user_id
            WHERE e.tenant_id = ?
            ORDER BY e.id DESC LIMIT ?""",
            (tenant_id, limit),
        ).fetchall()
    events = []
    for row in rows:
        item = dict(row)
        item["event_label"] = EVENT_LABELS.get(item["event"], item["event"])
        events.append(item)
    return events


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def login(email: str, password: str, ip: str = "", user_agent: str = "") -> dict:
    normalized = (email or "").strip().lower()
    with get_auth_conn() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ? COLLATE NOCASE", (normalized,)
        ).fetchone()
        user = dict(user_row) if user_row else None

    if not user or not _verify_password(password, user["password_hash"]):
        record_event(
            tenant_id=user["tenant_id"] if user else None,
            user_id=user["id"] if user else None,
            email=normalized,
            event="login_failed",
            detail="账号不存在" if not user else "密码错误",
            ip=ip,
            user_agent=user_agent,
        )
        raise AuthError("邮箱或密码不正确", 401, "invalid_credentials")

    with get_auth_conn() as conn:
        tenant_row = conn.execute("SELECT * FROM tenants WHERE id = ?", (user["tenant_id"],)).fetchone()
    tenant = dict(tenant_row) if tenant_row else None

    reason = None
    if not tenant or tenant.get("status") != "active":
        reason = "所属门店已停用"
    elif not user["is_active"]:
        reason = "账号已停用"
    if reason:
        record_event(
            tenant_id=user["tenant_id"],
            user_id=user["id"],
            email=normalized,
            event="login_failed",
            detail=reason,
            ip=ip,
            user_agent=user_agent,
        )
        raise AuthError("邮箱或密码不正确", 401, "invalid_credentials")

    with get_auth_conn() as conn:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), user["id"]))
    user["last_login_at"] = now_iso()
    token, expires_in = _issue_token(user, tenant["id"])
    record_event(
        tenant_id=tenant["id"],
        user_id=user["id"],
        email=normalized,
        event="login_success",
        detail=f"{user['name']} 登录 {tenant['name']}",
        ip=ip,
        user_agent=user_agent,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _user_context(user, tenant),
        "tenant": _tenant_public(tenant),
        "permissions": permissions_for(user["role"]),
    }


def authenticate_token(token: str) -> dict:
    if not token:
        raise AuthError("请先登录", 401, "not_authenticated")
    try:
        claims = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("登录已过期，请重新登录", 401, "token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("登录状态无效，请重新登录", 401, "invalid_token") from exc

    user_id = str(claims.get("sub") or "")
    tenant_id = str(claims.get("tid") or "")
    if not user_id or not tenant_id:
        raise AuthError("登录状态无效，请重新登录", 401, "invalid_token")

    with get_auth_conn() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND tenant_id = ?", (user_id, tenant_id)
        ).fetchone()
        tenant_row = (
            conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            if user_row
            else None
        )
    if not user_row:
        raise AuthError("会话已失效，请重新登录", 401, "session_invalid")
    user = dict(user_row)
    tenant = dict(tenant_row) if tenant_row else None
    if not tenant or tenant.get("status") != "active" or not user["is_active"]:
        raise AuthError("账号或门店已停用，请联系管理员", 401, "session_invalid")
    if int(user["token_version"] or 0) != int(claims.get("ver") or 0):
        raise AuthError("账号状态已变更，请重新登录", 401, "session_revoked")
    return _user_context(user, tenant)


def logout(user: dict) -> None:
    with get_auth_conn() as conn:
        conn.execute(
            "UPDATE users SET token_version = token_version + 1 WHERE id = ? AND tenant_id = ?",
            (user["id"], user["tenant_id"]),
        )
    record_event(
        tenant_id=user["tenant_id"],
        user_id=user["id"],
        email=user["email"],
        event="logout",
        detail=f"{user['name']} 退出登录",
    )


# ---------------------------------------------------------------------------
# Tenant control plane
# ---------------------------------------------------------------------------
def list_tenants() -> list[dict]:
    with get_auth_conn() as conn:
        rows = conn.execute("SELECT * FROM tenants ORDER BY id").fetchall()
    return [_tenant_public(dict(row)) for row in rows]


def get_tenant(tenant_id: str) -> dict | None:
    with get_auth_conn() as conn:
        row = conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    return dict(row) if row else None


def get_user(user_id: str) -> dict | None:
    with get_auth_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_team(tenant_id: str) -> list[dict]:
    with get_auth_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM users WHERE tenant_id = ?
            ORDER BY CASE role WHEN 'admin' THEN 0 ELSE 1 END, name""",
            (tenant_id,),
        ).fetchall()
    return [_team_user(dict(row)) for row in rows]


def team_overview(tenant: dict | None) -> dict:
    if not tenant:
        raise AuthError("门店不存在", 404, "tenant_not_found")
    users = list_team(tenant["id"])
    return {
        "tenant": _tenant_public(tenant),
        "users": users,
        "events": list_events(tenant["id"], limit=20),
        "counts": {
            "total": len(users),
            "active": sum(1 for u in users if u["is_active"]),
            "admins": sum(1 for u in users if u["role"] == "admin"),
            "operators": sum(1 for u in users if u["role"] == "operator"),
        },
    }


def _require_admin(actor: dict) -> None:
    if actor.get("role") != "admin":
        raise AuthError("仅管理员可执行此项操作", 403, "admin_required")


def _normalize_member_input(name: str | None, role: str | None) -> tuple[str, str]:
    clean_name = (name or "").strip()
    if len(clean_name) < 2 or len(clean_name) > 20:
        raise AuthError("成员姓名需为 2-20 个字符", 400, "invalid_name")
    if role not in ROLES:
        raise AuthError("不支持的角色", 400, "invalid_role")
    return clean_name, role


def create_member(actor: dict, payload: dict, ip: str = "", user_agent: str = "") -> dict:
    _require_admin(actor)
    email = (payload.get("email") or "").strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise AuthError("请输入有效的邮箱地址", 400, "invalid_email")
    name, role = _normalize_member_input(payload.get("name"), payload.get("role"))
    password = payload.get("password") or ""
    validate_password(password)
    with get_auth_conn() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
        if exists:
            raise AuthError("该邮箱已注册，请更换邮箱", 409, "email_taken")
        member_id = new_id("U")
        conn.execute(
            """INSERT INTO users
            (id, tenant_id, email, name, role, password_hash, title, is_active, token_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?)""",
            (
                member_id,
                actor["tenant_id"],
                email,
                name,
                role,
                _hash_password(password),
                ROLE_TITLES[role],
                now_iso(),
            ),
        )
        row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (member_id,)).fetchone())
    record_event(
        tenant_id=actor["tenant_id"],
        user_id=actor["id"],
        email=actor["email"],
        event="member_created",
        detail=f"新增成员 {name}（{ROLES[role]}）· {email}",
        ip=ip,
        user_agent=user_agent,
    )
    return _team_user(row)


def update_member(actor: dict, member_id: str, payload: dict, ip: str = "", user_agent: str = "") -> dict:
    _require_admin(actor)
    with get_auth_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND tenant_id = ?", (member_id, actor["tenant_id"])
        ).fetchone()
    if not row:
        raise AuthError("成员不存在", 404, "member_not_found")
    target = dict(row)

    changes: dict[str, Any] = {}
    if "name" in payload:
        changes["name"], _ = _normalize_member_input(payload["name"], target["role"])
    if "role" in payload:
        if payload["role"] not in ROLES:
            raise AuthError("不支持的角色", 400, "invalid_role")
        changes["role"] = payload["role"]
    if "is_active" in payload:
        changes["is_active"] = bool(payload["is_active"])
    if "password" in payload:
        validate_password(payload["password"] or "")
        changes["password"] = payload["password"]

    if not changes:
        raise AuthError("没有需要更新的字段", 400, "empty_update")

    new_role = changes.get("role", target["role"])
    new_active = changes.get("is_active", bool(target["is_active"]))
    if actor["id"] == target["id"]:
        if "role" in changes and changes["role"] != target["role"]:
            raise AuthError("不能修改自己的角色，请让其他管理员操作", 400, "self_role_change")
        if not new_active:
            raise AuthError("不能停用自己的账号", 400, "self_deactivate")
    if target["role"] == "admin" and (new_role != "admin" or not new_active):
        with get_auth_conn() as conn:
            active_admins = conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE tenant_id = ? AND role = 'admin' AND is_active = 1",
                (actor["tenant_id"],),
            ).fetchone()["n"]
        if active_admins <= 1:
            raise AuthError("每个门店至少保留一位启用中的管理员", 400, "last_admin")

    new_name = changes.get("name", target["name"])
    fields = []
    values: list[Any] = []
    if "name" in changes:
        fields.append("name = ?")
        values.append(new_name)
    if "role" in changes:
        fields.append("role = ?")
        values.append(new_role)
        fields.append("title = ?")
        values.append(ROLE_TITLES[new_role])
    if "is_active" in changes:
        fields.append("is_active = ?")
        values.append(1 if new_active else 0)
    revoke = False
    if "password" in changes:
        fields.append("password_hash = ?")
        values.append(_hash_password(changes["password"]))
        revoke = True
    if ("role" in changes and new_role != target["role"]) or (
        "is_active" in changes and bool(target["is_active"]) != new_active
    ):
        revoke = True
    if revoke:
        fields.append("token_version = token_version + 1")

    values.append(target["id"])
    with get_auth_conn() as conn:
        conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", tuple(values))
        updated = dict(conn.execute("SELECT * FROM users WHERE id = ?", (target["id"],)).fetchone())
        actor_row = conn.execute("SELECT name FROM users WHERE id = ?", (actor["id"],)).fetchone()

    summary = []
    if "name" in changes and changes["name"] != target["name"]:
        summary.append(f"姓名 {target['name']} → {changes['name']}")
    if "role" in changes and new_role != target["role"]:
        summary.append(f"角色 {ROLES[target['role']]} → {ROLES[new_role]}")
    if "is_active" in changes and bool(target["is_active"]) != new_active:
        summary.append("启用账号" if new_active else "停用账号")
    if "password" in changes:
        summary.append("重置登录密码")
    record_event(
        tenant_id=actor["tenant_id"],
        user_id=actor["id"],
        email=actor["email"],
        event="member_updated",
        detail=f"变更成员 {new_name}：{'；'.join(summary) or '资料更新'}",
        ip=ip,
        user_agent=user_agent,
    )
    if actor_row:
        logger.info("%s updated member %s", actor_row["name"], target["email"])
    return _team_user(updated)


# ---------------------------------------------------------------------------
# ASGI middleware: verify Bearer token, bind tenant context for every request
# ---------------------------------------------------------------------------
class AuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or ""
        method = (scope.get("method") or "GET").upper()
        if (
            not path.startswith("/api/")
            or method == "OPTIONS"
            or path in PUBLIC_API_PATHS
        ):
            await self.app(scope, receive, send)
            return

        from starlette.responses import JSONResponse

        from .db import tenant_scope  # local import avoids import cycles

        headers = {key.lower(): value for key, value in scope.get("headers") or []}
        raw = headers.get(b"authorization", b"")
        token = ""
        if raw:
            text = raw.decode("latin-1")
            if text.lower().startswith("bearer "):
                token = text[7:].strip()

        try:
            user = authenticate_token(token)
        except AuthError as exc:
            response = JSONResponse(
                {"detail": exc.detail, "code": exc.code},
                status_code=exc.status_code,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        scope.setdefault("state", {})["auth_user"] = user
        scope["state"]["tenant_id"] = user["tenant_id"]
        with tenant_scope(user["tenant_id"]):
            await self.app(scope, receive, send)
