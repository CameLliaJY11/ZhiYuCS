"""FastAPI application for the ZhiYu clothing intelligent service platform."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import auth, catalog, chat_service, orders, qa, rag, tickets
from .bootstrap import bootstrap_platform
from .config import settings
from .db import query_all, query_one
from .seed_data import seed_database
from .utils import jloads

logger = logging.getLogger("zhiyu.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    bootstrap_platform()
    logger.info("ZhiYu API ready (llm=%s, data=%s)", settings.llm_enabled, settings.data_dir)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "面向服装电商的智能客服平台：LangGraph 多智能体协同（商品顾问 / 订单物流 / 售后专员 / "
        "人工协同 / 知识服务 / 通用服务），配套工单、质检和知识库运营能力。"
    ),
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Exception mapping / authentication dependencies
# ---------------------------------------------------------------------------
@app.exception_handler(auth.AuthError)
async def auth_error_handler(_: Request, exc: auth.AuthError):
    return JSONResponse(
        {"detail": exc.detail, "code": exc.code},
        status_code=exc.status_code,
        headers={"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None,
    )


def current_user(request: Request) -> dict:
    """Verified staff identity injected by AuthMiddleware for this request."""
    user = getattr(request.state, "auth_user", None)
    if not user:
        raise HTTPException(401, "请先登录")
    return user


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(403, "仅管理员可执行此项操作")
    return user


# The auth middleware is added BEFORE CORS so CORS stays the outermost layer:
# even a 401/403 response must carry Access-Control-Allow-Origin for the SPA.
app.add_middleware(auth.AuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic request models
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    customer_id: str | None = None
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=3000)
    channel: str = "web"


class SessionCreateRequest(BaseModel):
    customer_id: str
    title: str | None = None


class StaffReplyRequest(BaseModel):
    content: str = Field(min_length=1, max_length=3000)


class TicketCloseRequest(BaseModel):
    note: str = ""


class QAReviewRequest(BaseModel):
    status: str
    note: str = ""


class QAScoreRequest(BaseModel):
    session_id: str
    use_llm: bool | None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class MemberCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    name: str = Field(min_length=2, max_length=20)
    role: str = Field(min_length=2, max_length=20)
    password: str = Field(min_length=1, max_length=72)


class MemberUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=20)
    role: str | None = Field(default=None, min_length=2, max_length=20)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=1, max_length=72)


# ---------------------------------------------------------------------------
# Health / system / metadata
# ---------------------------------------------------------------------------
@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "llm": settings.public_llm(),
    }


def _client_meta(request: Request) -> tuple[str, str]:
    ip = request.client.host if request.client else ""
    return ip or "", request.headers.get("user-agent", "")


# ---------------------------------------------------------------------------
# Authentication (login is the only public account endpoint)
# ---------------------------------------------------------------------------
@app.post("/api/auth/login", tags=["auth"])
def auth_login(payload: LoginRequest, request: Request) -> dict:
    ip, user_agent = _client_meta(request)
    return auth.login(payload.email, payload.password, ip=ip, user_agent=user_agent)


@app.get("/api/auth/me", tags=["auth"])
def auth_me(user: dict = Depends(current_user)) -> dict:
    return auth.me_payload(user)


@app.post("/api/auth/logout", tags=["auth"])
def auth_logout(user: dict = Depends(current_user)) -> dict:
    auth.logout(user)
    return {"ok": True, "message": "已退出登录"}


# ---------------------------------------------------------------------------
# Tenant administration (admin only, always scoped to the caller's tenant)
# ---------------------------------------------------------------------------
@app.get("/api/admin/team", tags=["auth"])
def admin_team(user: dict = Depends(require_admin)) -> dict:
    return auth.team_overview(auth.get_tenant(user["tenant_id"]))


@app.post("/api/admin/team", tags=["auth"])
def admin_team_create(payload: MemberCreateRequest, request: Request, user: dict = Depends(require_admin)) -> dict:
    ip, user_agent = _client_meta(request)
    member = auth.create_member(user, payload.model_dump(), ip=ip, user_agent=user_agent)
    return {"member": member, "message": "成员已添加"}


@app.patch("/api/admin/team/{member_id}", tags=["auth"])
def admin_team_update(
    member_id: str, payload: MemberUpdateRequest, request: Request, user: dict = Depends(require_admin)
) -> dict:
    ip, user_agent = _client_meta(request)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    member = auth.update_member(user, member_id, changes, ip=ip, user_agent=user_agent)
    return {"member": member, "message": "成员信息已更新"}


# ---------------------------------------------------------------------------
# Health / system / metadata
# ---------------------------------------------------------------------------
@app.get("/api/system/status", tags=["system"])
def system_status(user: dict = Depends(current_user)) -> dict:
    return {
        "app": settings.app_name,
        "brand": settings.brand_name,
        "version": settings.version,
        "llm": settings.public_llm(),
        "qa_thresholds": {"excellent": 95, "pass": settings.qa_pass, "review": settings.qa_review},
        "return_window_days": settings.return_window_days,
        "db_name": f"tenants/{user['tenant_id']}.db",
        "tenant": {
            "id": user["tenant_id"],
            "name": user["tenant_name"],
            "short_name": user["tenant_short"],
        },
        "user": {
            "id": user["id"],
            "name": user["name"],
            "role": user["role"],
            "role_label": user["role_label"],
        },
        "permissions": auth.permissions_for(user["role"]),
        "counts": {
            "products": query_one("SELECT COUNT(*) AS n FROM products")["n"],
            "customers": query_one("SELECT COUNT(*) AS n FROM customers")["n"],
            "knowledge": query_one("SELECT COUNT(*) AS n FROM knowledge_docs")["n"],
            "conversations": chat_service.session_counts(),
            "tickets": tickets.ticket_counts(),
            "qa": qa.qa_counts(),
        },
    }


@app.get("/api/dashboard/summary", tags=["system"])
def dashboard_summary() -> dict:
    return {
        "app": settings.app_name,
        "llm": settings.public_llm(),
        "products": query_one("SELECT COUNT(*) AS n FROM products")["n"],
        "customers": query_one("SELECT COUNT(*) AS n FROM customers")["n"],
        "orders": query_one("SELECT COUNT(*) AS n FROM orders")["n"],
        "returns": query_one("SELECT COUNT(*) AS n FROM return_cases")["n"],
        "knowledge": query_one("SELECT COUNT(*) AS n FROM knowledge_docs")["n"],
        "conversations": chat_service.session_counts(),
        "tickets": tickets.ticket_counts(),
        "qa": qa.qa_counts(),
        "recent_tickets": tickets.list_tickets(limit=5),
        "recent_sessions": chat_service.list_sessions(limit=5),
        "recent_qa": qa.list_samples(limit=5),
        "recent_returns": orders.list_returns(limit=5),
    }


# ---------------------------------------------------------------------------
# Customers / catalog / orders / knowledge
# ---------------------------------------------------------------------------
def _customer_public(row: dict) -> dict:
    customer = dict(row)
    customer["preferences"] = jloads(customer.get("preferences"), [])
    customer["sizes"] = jloads(customer.get("sizes"), {})
    customer["order_count"] = query_one(
        "SELECT COUNT(*) AS n FROM orders WHERE customer_id = ?", (customer["id"],)
    )["n"]
    return customer


@app.get("/api/customers", tags=["customers"])
def list_customers() -> dict:
    rows = query_all("SELECT * FROM customers ORDER BY id")
    return {"customers": [_customer_public(row) for row in rows]}


@app.get("/api/customers/{customer_id}", tags=["customers"])
def get_customer(customer_id: str) -> dict:
    row = query_one("SELECT * FROM customers WHERE id = ?", (customer_id,))
    if not row:
        raise HTTPException(404, "客户不存在")
    return {"customer": _customer_public(row)}


@app.get("/api/products", tags=["catalog"])
def list_products(
    category: str | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=200),
) -> dict:
    products = catalog.list_products(category=category if category and category != "all" else None, query_text=q)
    return {"products": products[:limit], "total": len(products)}


@app.get("/api/products/{product_id}", tags=["catalog"])
def get_product(product_id: str) -> dict:
    product = catalog.get_product(product_id)
    if not product:
        raise HTTPException(404, "商品不存在")
    return {"product": product, "stock_breakdown": catalog.get_product_stock_breakdown(product_id)}


@app.get("/api/orders", tags=["orders"])
def list_orders(customer_id: str | None = None, limit: int = Query(100, ge=1, le=200)) -> dict:
    return {"orders": orders.list_all_orders(customer_id=customer_id, limit=limit)}


@app.get("/api/returns", tags=["orders"])
def list_returns(customer_id: str | None = None, limit: int = Query(100, ge=1, le=200)) -> dict:
    return {"returns": orders.list_returns(customer_id=customer_id, limit=limit)}


@app.get("/api/coupons", tags=["catalog"])
def list_coupons() -> dict:
    return orders.lookup_coupon("")


@app.get("/api/knowledge", tags=["knowledge"])
def knowledge_list(q: str | None = None) -> dict:
    if q:
        result = rag.retrieve(q, top_k=8)
        docs = [rag.get_doc(item["doc_id"]) for item in result.get("citations", [])]
        return {"documents": [doc for doc in docs if doc], "citations": result.get("citations", [])}
    return {"documents": rag.list_docs()}


@app.get("/api/knowledge/search", tags=["knowledge"])
def knowledge_search(q: str, top_k: int = Query(4, ge=1, le=10)) -> dict:
    if not q.strip():
        raise HTTPException(400, "请输入检索内容")
    result = rag.retrieve(q, top_k=top_k)
    return {
        "query": q,
        "citations": result.get("citations", []),
        "context": result.get("context", ""),
        "summary": result.get("summary", ""),
    }


@app.get("/api/knowledge/{doc_id}", tags=["knowledge"])
def knowledge_detail(doc_id: str) -> dict:
    doc = rag.get_doc(doc_id)
    if not doc:
        raise HTTPException(404, "知识文档不存在")
    return {"document": doc}


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------
@app.get("/api/chat/sessions", tags=["chat"])
def list_chat_sessions(customer_id: str | None = None, status: str | None = None) -> dict:
    return {"sessions": chat_service.list_sessions(customer_id=customer_id, status=status)}


@app.post("/api/chat/sessions", tags=["chat"])
def create_chat_session(payload: SessionCreateRequest) -> dict:
    try:
        session = chat_service.create_session(payload.customer_id, title=payload.title)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"session": session}


@app.get("/api/chat/sessions/{session_id}", tags=["chat"])
def get_chat_session(session_id: str) -> dict:
    session = chat_service.get_session(session_id)
    if not session:
        raise HTTPException(404, "会话不存在")
    return session


@app.post("/api/chat/send", tags=["chat"])
def send_chat(payload: ChatRequest) -> dict:
    try:
        return chat_service.send_message(
            customer_id=payload.customer_id,
            content=payload.message,
            session_id=payload.session_id,
            channel=payload.channel,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/chat/sessions/{session_id}/reply", tags=["chat"])
def reply_chat_session(
    session_id: str, payload: StaffReplyRequest, user: dict = Depends(current_user)
) -> dict:
    try:
        return chat_service.staff_reply(session_id, payload.content, operator=user["name"])
    except KeyError as exc:
        raise HTTPException(404, "会话不存在") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/chat/sessions/{session_id}/reset", tags=["chat"])
def reset_chat_session(session_id: str) -> dict:
    if not chat_service.reset_conversation(session_id):
        raise HTTPException(404, "会话不存在")
    return {"ok": True, "session": chat_service.get_session(session_id)}


# ---------------------------------------------------------------------------
# Human tickets
# ---------------------------------------------------------------------------
@app.get("/api/tickets/counts", tags=["tickets"])
def ticket_counts() -> dict:
    return tickets.ticket_counts()


@app.get("/api/tickets", tags=["tickets"])
def list_tickets(status: str | None = None, customer_id: str | None = None) -> dict:
    return {"tickets": tickets.list_tickets(status=status, customer_id=customer_id)}


@app.get("/api/tickets/{ticket_id}", tags=["tickets"])
def get_ticket(ticket_id: int) -> dict:
    ticket = tickets.get_ticket(ticket_id=ticket_id)
    if not ticket:
        raise HTTPException(404, "工单不存在")
    return {"ticket": ticket}


@app.post("/api/tickets/{ticket_id}/accept", tags=["tickets"])
def accept_ticket(ticket_id: int, user: dict = Depends(current_user)) -> dict:
    ticket = tickets.get_ticket(ticket_id=ticket_id)
    if not ticket:
        raise HTTPException(404, "工单不存在")
    return tickets.accept_ticket(ticket_id, assignee=user["name"])


@app.post("/api/tickets/{ticket_id}/close", tags=["tickets"])
def close_ticket(
    ticket_id: int, payload: TicketCloseRequest | None = None, user: dict = Depends(current_user)
) -> dict:
    ticket = tickets.get_ticket(ticket_id=ticket_id)
    if not ticket:
        raise HTTPException(404, "工单不存在")
    return tickets.close_ticket(
        ticket_id,
        note=(payload.note if payload else ""),
        operator=user["name"],
    )


@app.post("/api/tickets/{ticket_id}/reply", tags=["tickets"])
def reply_ticket(ticket_id: int, payload: StaffReplyRequest, user: dict = Depends(current_user)) -> dict:
    ticket = tickets.get_ticket(ticket_id=ticket_id)
    if not ticket:
        raise HTTPException(404, "工单不存在")
    try:
        return chat_service.staff_reply(ticket["session_id"], payload.content, operator=user["name"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ---------------------------------------------------------------------------
# QA
# ---------------------------------------------------------------------------
@app.get("/api/qa/counts", tags=["qa"])
def qa_counts() -> dict:
    return qa.qa_counts()


@app.get("/api/qa/samples", tags=["qa"])
def qa_samples(verdict: str | None = None, status: str | None = None) -> dict:
    return {"samples": qa.list_samples(verdict=verdict, status=status)}


@app.get("/api/qa/samples/{sample_id}", tags=["qa"])
def qa_sample(sample_id: int) -> dict:
    sample = qa.get_sample(sample_id)
    if not sample:
        raise HTTPException(404, "质检样本不存在")
    session = chat_service.get_session(sample["session_id"])
    return {"sample": sample, "session": session}


@app.post("/api/qa/samples/{sample_id}/review", tags=["qa"])
def qa_review(sample_id: int, payload: QAReviewRequest, user: dict = Depends(current_user)) -> dict:
    result = qa.review_sample(sample_id, payload.status, note=payload.note, reviewer=user["name"])
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "复核失败"))
    return result


@app.post("/api/qa/score", tags=["qa"])
def qa_score(payload: QAScoreRequest) -> dict:
    sample = qa.score_conversation(payload.session_id, use_llm=payload.use_llm)
    if not sample:
        raise HTTPException(400, "该会话没有可质检的对话")
    return {"sample": sample}


# ---------------------------------------------------------------------------
# Local demo helper
# ---------------------------------------------------------------------------
@app.post("/api/demo/reset", tags=["system"])
def reset_demo(request: Request, user: dict = Depends(require_admin)) -> dict:
    seed_database(force=True)
    ip, user_agent = _client_meta(request)
    auth.log_activity(
        user,
        "demo_reset",
        f"重置 {user['tenant_short']} 演示数据",
        ip=ip,
        user_agent=user_agent,
    )
    return {"ok": True, "message": "演示数据已重置为初始状态"}


# ---------------------------------------------------------------------------
# Built frontend (optional; Vite dev server is used during development)
# ---------------------------------------------------------------------------
def _safe_dist_file(dist: Path, relative: str) -> Path | None:
    try:
        candidate = (dist / relative).resolve()
        candidate.relative_to(dist.resolve())
    except (ValueError, OSError):
        return None
    return candidate if candidate.is_file() else None


@app.get("/{full_path:path}", include_in_schema=False)
def spa_or_files(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(404, "接口不存在")
    dist = settings.frontend_dist
    if dist.exists():
        target = _safe_dist_file(dist, full_path) if full_path else None
        if target:
            return FileResponse(target)
        index = dist / "index.html"
        if index.exists() and "." not in (Path(full_path).name if full_path else ""):
            return FileResponse(index)
    if not full_path:
        return {
            "app": settings.app_name,
            "message": "后端服务已启动。开发模式请访问 Vite 地址；生产模式请先构建 frontend。",
            "docs": "/docs",
        }
    raise HTTPException(404, "页面不存在")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
