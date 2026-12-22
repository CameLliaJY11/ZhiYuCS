"""End-to-end API tests for ZhiYu: roles, multi-tenancy and the service flow."""
from __future__ import annotations


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_is_public_and_jwt_auth_is_enforced(client):
    import jwt

    from app.config import settings

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    unauthenticated = client.get("/api/products")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["code"] == "not_authenticated"
    # 401 responses from the inner auth layer must still carry CORS headers.
    cors = client.get("/api/products", headers={"Origin": "http://localhost:5173"})
    assert cors.status_code == 401
    assert cors.headers.get("access-control-allow-origin") == "http://localhost:5173"
    preflight = client.options(
        "/api/products",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code in (200, 204)

    wrong = client.post(
        "/api/auth/login", json={"email": "admin@zhiyu.demo", "password": "Wrong-Pass-123"}
    )
    unknown = client.post(
        "/api/auth/login", json={"email": "ghost@zhiyu.demo", "password": "Wrong-Pass-123"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"] == "邮箱或密码不正确"

    login = client.post(
        "/api/auth/login", json={"email": "admin@zhiyu.demo", "password": "Admin@123456"}
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "admin"
    assert body["tenant"]["id"] == "zhiyu"
    assert "team:manage" in body["permissions"]
    claims = jwt.decode(
        body["access_token"],
        settings.jwt_secret,
        algorithms=["HS256"],
        audience="zhiyu-cs-web",
        issuer="zhiyu-cs",
    )
    assert claims["sub"] == "u_zhiyu_admin"
    assert claims["tid"] == "zhiyu"
    assert claims["exp"] > claims["iat"]

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "闻笙"
    status = client.get("/api/system/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["tenant"]["id"] == "zhiyu"
    assert status.json()["db_name"] == "tenants/zhiyu.db"

    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_seed_counts_and_tenant_context(client, admin_headers):
    status = client.get("/api/system/status", headers=admin_headers).json()
    counts = status["counts"]
    assert counts["products"] == 5
    assert counts["customers"] == 3
    assert counts["knowledge"] == 13
    assert counts["conversations"]["total"] == 3
    assert counts["tickets"]["pending"] == 1
    assert counts["qa"]["total"] == 2
    assert status["user"]["role"] == "admin"
    assert status["tenant"]["short_name"] == "杭州旗舰店"

    summary = client.get("/api/dashboard/summary", headers=admin_headers).json()
    assert summary["orders"] == 5
    assert summary["tickets"]["open"] == 1
    assert summary["qa"]["average_score"] > 0


def test_product_catalog_and_knowledge_retrieval(client, admin_headers):
    catalog = client.get("/api/products", params={"q": "大衣"}, headers=admin_headers).json()
    assert catalog["total"] >= 1
    assert any("大衣" in item["name"] for item in catalog["products"])

    detail = client.get("/api/products/P1001", headers=admin_headers).json()
    assert detail["product"]["id"] == "P1001"
    assert detail["stock_breakdown"]

    search = client.get(
        "/api/knowledge/search", params={"q": "尺码怎么选"}, headers=admin_headers
    ).json()
    assert search["citations"], "expected at least one citation"
    first = search["citations"][0]
    assert first["doc_id"] and first["title"]

    document = client.get(f"/api/knowledge/{first['doc_id']}", headers=admin_headers).json()["document"]
    assert document["id"] == first["doc_id"]
    assert document["content"].strip()


def test_product_chat_creates_a_scored_conversation(client, admin_headers):
    response = client.post(
        "/api/chat/send",
        headers=admin_headers,
        json={
            "customer_id": "C1001",
            "message": "我 165cm，52kg，通勤想穿一件衬衫，推荐一下",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    session_id = payload["session"]["session_id"]
    assert payload["intent"] == "product"
    assert "商品顾问" in payload["agent"]
    assert "海盐蓝亚麻衬衫" in payload["reply"]
    assert payload["products"], "product cards should be returned"
    assert payload["tool_calls"], "tool trace should be returned"

    detail = client.get(f"/api/chat/sessions/{session_id}", headers=admin_headers).json()
    assert [m["role"] for m in detail["messages"]] == ["buyer", "assistant"]
    assert detail["session"]["message_count"] == 2

    followup = client.post(
        "/api/chat/send",
        headers=admin_headers,
        json={
            "customer_id": "C1001",
            "session_id": session_id,
            "message": "这个蓝色会不会显黑？",
        },
    )
    assert followup.status_code == 200
    assert followup.json()["intent"] == "product"
    assert len(followup.json()["reply"]) > 15


def test_after_sales_exchange_is_registered(client, admin_headers):
    response = client.post(
        "/api/chat/send",
        headers=admin_headers,
        json={
            "customer_id": "C1002",
            "message": "收到的大衣袖子起球，想申请换货，订单号 ZY20261217004",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "aftersales"
    assert payload["return_case"]["order_number"] == "ZY20261217004"
    assert payload["return_case"]["type"] == "换货"
    assert payload["handoff"] is False


def test_human_ticket_lifecycle_uses_logged_in_operator(client, operator_headers):
    response = client.post(
        "/api/chat/send",
        headers=operator_headers,
        json={"customer_id": "C1001", "message": "我要转人工，找人工客服"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "human"
    assert payload["handoff"] is True
    assert payload["session"]["status"] == "human"
    ticket = payload["ticket"]
    assert ticket["id"] > 0

    pending = client.get(
        "/api/tickets", params={"status": "pending"}, headers=operator_headers
    ).json()["tickets"]
    assert any(item["id"] == ticket["id"] for item in pending)

    # A forged operator in the body must be ignored: identity comes from the JWT.
    accepted = client.post(
        f"/api/tickets/{ticket['id']}/accept",
        json={"assignee": "伪造坐席"},
        headers=operator_headers,
    )
    assert accepted.status_code == 200
    assert accepted.json()["ticket"]["assignee"] == "顾念"

    replied = client.post(
        f"/api/tickets/{ticket['id']}/reply",
        json={"content": "您好，已接入人工服务，正在为您核实。", "operator": "伪造客服"},
        headers=operator_headers,
    )
    assert replied.status_code == 200
    assert "核实" in replied.json()["message"]["content"]
    assert replied.json()["message"]["meta"]["agent"] == "人工客服 顾念"

    closed = client.post(
        f"/api/tickets/{ticket['id']}/close",
        json={"note": "已回复顾客", "operator": "伪造客服"},
        headers=operator_headers,
    )
    assert closed.status_code == 200

    session = client.get(f"/api/chat/sessions/{payload['session']['session_id']}", headers=operator_headers).json()
    assert session["session"]["status"] == "ai"
    # The session detail keeps the most recent ticket for history, now closed.
    assert session["ticket"]["status"] == "closed"


def test_quality_assurance_scoring_and_review_uses_logged_in_user(client, operator_headers):
    scored = client.post(
        "/api/qa/score",
        headers=operator_headers,
        json={"session_id": "seed-session-product-001", "use_llm": False},
    )
    assert scored.status_code == 200
    sample = scored.json()["sample"]
    assert sample["sample_no"].startswith("QA")
    assert 0 <= sample["total_score"] <= 100

    samples = client.get("/api/qa/samples", headers=operator_headers).json()["samples"]
    created = next(item for item in samples if item["sample_no"] == sample["sample_no"])

    reviewed = client.post(
        f"/api/qa/samples/{created['id']}/review",
        headers=operator_headers,
        json={"status": "confirmed", "note": "回答有依据，可作为范本。", "reviewer": "伪造审核人"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["sample"]["status"] == "confirmed"
    assert reviewed.json()["sample"]["reviewed_by"] == "顾念"

    counts = client.get("/api/qa/counts", headers=operator_headers).json()
    assert counts["confirmed"] >= 2
    assert counts["total"] == 3


def test_admin_team_management_and_role_guards(client, admin_headers, operator_headers):
    # Operators can use the workbenches but cannot manage the team.
    assert client.get("/api/admin/team", headers=operator_headers).status_code == 403
    created_denied = client.post(
        "/api/admin/team",
        headers=operator_headers,
        json={
            "email": "blocked@zhiyu.demo",
            "name": "越权成员",
            "role": "operator",
            "password": "Work@12345",
        },
    )
    assert created_denied.status_code == 403

    team = client.get("/api/admin/team", headers=admin_headers)
    assert team.status_code == 200
    overview = team.json()
    assert overview["tenant"]["id"] == "zhiyu"
    assert overview["counts"] == {"total": 2, "active": 2, "admins": 1, "operators": 1}
    assert {item["email"] for item in overview["users"]} == {
        "admin@zhiyu.demo",
        "ops@zhiyu.demo",
    }

    created = client.post(
        "/api/admin/team",
        headers=admin_headers,
        json={
            "email": "new@zhiyu.demo",
            "name": "沈青",
            "role": "operator",
            "password": "Work@12345",
        },
    )
    assert created.status_code == 200
    member = created.json()["member"]
    assert member["role"] == "operator"
    assert member["tenant_id"] == "zhiyu"

    duplicate = client.post(
        "/api/admin/team",
        headers=admin_headers,
        json={
            "email": "new@zhiyu.demo",
            "name": "重复邮箱",
            "role": "operator",
            "password": "Work@12345",
        },
    )
    assert duplicate.status_code == 409

    member_headers = _login(client, "new@zhiyu.demo", "Work@12345")
    assert client.get("/api/auth/me", headers=member_headers).json()["user"]["role"] == "operator"

    promoted = client.patch(
        f"/api/admin/team/{member['id']}", headers=admin_headers, json={"role": "admin"}
    )
    assert promoted.status_code == 200
    assert promoted.json()["member"]["role"] == "admin"
    # Role change revokes the old token, and the DB role is re-read on login.
    assert client.get("/api/auth/me", headers=member_headers).status_code == 401
    promoted_headers = _login(client, "new@zhiyu.demo", "Work@12345")
    assert client.get("/api/auth/me", headers=promoted_headers).json()["user"]["role"] == "admin"

    # Administrators cannot lock themselves out of the only shop they manage.
    self_deactivate = client.patch(
        f"/api/admin/team/u_zhiyu_admin", headers=admin_headers, json={"is_active": False}
    )
    assert self_deactivate.status_code == 400
    self_demote = client.patch(
        f"/api/admin/team/u_zhiyu_admin", headers=admin_headers, json={"role": "operator"}
    )
    assert self_demote.status_code == 400

    password_reset = client.patch(
        f"/api/admin/team/{member['id']}", headers=admin_headers, json={"password": "Changed@123"}
    )
    assert password_reset.status_code == 200
    assert client.get("/api/auth/me", headers=promoted_headers).status_code == 401
    assert _login(client, "new@zhiyu.demo", "Changed@123") is not None

    deactivated = client.patch(
        f"/api/admin/team/{member['id']}", headers=admin_headers, json={"is_active": False}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["member"]["is_active"] is False
    disabled_login = client.post(
        "/api/auth/login", json={"email": "new@zhiyu.demo", "password": "Changed@123"}
    )
    assert disabled_login.status_code == 401

    # Every tenant can only modify its own members.
    xinan_headers = _login(client, "admin@xinan.demo", "Admin@123456")
    cross_tenant = client.patch(
        f"/api/admin/team/{member['id']}", headers=xinan_headers, json={"name": "越权修改"}
    )
    assert cross_tenant.status_code == 404
    events = client.get("/api/admin/team", headers=admin_headers).json()["events"]
    assert {"member_created", "member_updated"} <= {event["event"] for event in events}


def test_tenants_are_isolated_and_operator_cannot_reset_demo(client, admin_headers, operator_headers):
    xinan_headers = _login(client, "admin@xinan.demo", "Admin@123456")
    xinan_team = client.get("/api/admin/team", headers=xinan_headers).json()
    assert xinan_team["tenant"]["id"] == "xinan"
    assert {item["email"] for item in xinan_team["users"]} == {
        "admin@xinan.demo",
        "ops@xinan.demo",
    }

    # Business rows created in Hangzhou must never appear in Chengdu.
    created = client.post(
        "/api/chat/send",
        headers=admin_headers,
        json={"customer_id": "C1001", "message": "想看看连衣裙"},
    )
    assert created.status_code == 200
    zhiyu_sessions = client.get("/api/system/status", headers=admin_headers).json()["counts"][
        "conversations"
    ]["total"]
    xinan_sessions = client.get("/api/system/status", headers=xinan_headers).json()["counts"][
        "conversations"
    ]["total"]
    assert zhiyu_sessions == 4
    assert xinan_sessions == 3

    # The seed catalog exists independently in both shops.
    assert client.get("/api/products", headers=xinan_headers).json()["total"] == 5

    forbidden_reset = client.post("/api/demo/reset", headers=operator_headers)
    assert forbidden_reset.status_code == 403
    allowed_reset = client.post("/api/demo/reset", headers=admin_headers)
    assert allowed_reset.status_code == 200

    after = client.get("/api/system/status", headers=admin_headers).json()["counts"]
    assert after["conversations"]["total"] == 3
    assert after["tickets"]["total"] == 1
    assert after["qa"]["total"] == 2
    # Resetting Hangzhou data does not remove authentication accounts.
    assert _login(client, "ops@zhiyu.demo", "Ops@123456") is not None
    assert _login(client, "admin@xinan.demo", "Admin@123456") is not None


def test_demo_reset_restores_the_seed_state(client, admin_headers):
    client.post(
        "/api/chat/send",
        headers=admin_headers,
        json={"customer_id": "C1001", "message": "想看看连衣裙"},
    )
    before = client.get("/api/system/status", headers=admin_headers).json()["counts"]
    assert before["conversations"]["total"] == 4

    reset = client.post("/api/demo/reset", headers=admin_headers)
    assert reset.status_code == 200
    assert reset.json()["ok"] is True

    after = client.get("/api/system/status", headers=admin_headers).json()["counts"]
    assert after["conversations"]["total"] == 3
    assert after["tickets"]["total"] == 1
    assert after["qa"]["total"] == 2
