from __future__ import annotations

import re
from datetime import date

from .config import settings
from .db import get_conn, query_all, query_one
from .utils import iso_at, jloads, jdumps, now_iso

QUALITY_WORDS = ["抽丝", "破洞", "破损", "瑕疵", "污渍", "掉色", "褪色", "开线", "拉链坏", "质量问题", "串色", "染色"]
WASHED_WORDS = ["洗过", "洗了", "下水", "机洗", "水洗", "穿过", "已穿", "穿出去"]
NEGATIVE_WASH_WORDS = ["没洗", "未洗", "没穿过", "未穿", "还没穿", "吊牌还在", "吊牌完好"]


def _parse_order(row: dict | None) -> dict | None:
    if not row:
        return None
    order = dict(row)
    order["items"] = jloads(order.get("items"), [])
    order["tracking"] = jloads(order.get("tracking"), {})
    return order


def _is_quality_issue(text: str) -> bool:
    return any(word in (text or "") for word in QUALITY_WORDS)


def _looks_washed(text: str) -> bool:
    text = text or ""
    if any(word in text for word in NEGATIVE_WASH_WORDS):
        return False
    return any(word in text for word in WASHED_WORDS)


def get_order(order_number: str, customer_id: str) -> dict:
    row = query_one("SELECT * FROM orders WHERE order_number = ?", (order_number.upper().strip(),))
    if not row:
        return {
            "ok": False,
            "summary": "未找到订单",
            "error": "没有查到这笔订单，请核对订单号。也可以回复「查订单」，我帮您列出名下订单。",
        }
    if row["customer_id"] != customer_id:
        return {
            "ok": False,
            "summary": "订单不属于当前用户",
            "error": "这笔订单当前账号下查不到，请确认是否登录了正确的账号。为保护隐私，我不能查看他人订单。",
        }
    order = _parse_order(row)
    assert order is not None
    return {"ok": True, "order": order, "summary": f"已找到订单 {order_number}（{order['status']}）"}


def list_orders(customer_id: str) -> dict:
    rows = query_all(
        "SELECT * FROM orders WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,)
    )
    orders = [_parse_order(row) for row in rows]
    orders = [o for o in orders if o]
    return {
        "ok": True,
        "orders": orders,
        "summary": f"名下共 {len(orders)} 笔订单",
    }


def list_all_orders(customer_id: str | None = None, limit: int = 100) -> list[dict]:
    """Admin view of orders across customers, with customer display name."""
    sql = """SELECT o.*, c.name AS customer_name
             FROM orders o LEFT JOIN customers c ON c.id = o.customer_id WHERE 1=1"""
    params: list = []
    if customer_id:
        sql += " AND o.customer_id = ?"
        params.append(customer_id)
    sql += " ORDER BY o.created_at DESC LIMIT ?"
    params.append(limit)
    rows = query_all(sql, params)
    result = []
    for row in rows:
        order = _parse_order(row)
        if order:
            order["customer_name"] = row.get("customer_name")
            result.append(order)
    return result


def list_returns(customer_id: str | None = None, limit: int = 100) -> list[dict]:
    sql = """SELECT r.*, c.name AS customer_name, o.items AS order_items
             FROM return_cases r
             LEFT JOIN customers c ON c.id = r.customer_id
             LEFT JOIN orders o ON o.order_number = r.order_number
             WHERE 1=1"""
    params: list = []
    if customer_id:
        sql += " AND r.customer_id = ?"
        params.append(customer_id)
    sql += " ORDER BY r.id DESC LIMIT ?"
    params.append(limit)
    rows = query_all(sql, params)
    returns = []
    for row in rows:
        item = dict(row)
        item["order_items"] = jloads(item.get("order_items"), [])
        returns.append(item)
    return returns


def track_logistics(order_number: str, customer_id: str) -> dict:
    result = get_order(order_number, customer_id)
    if not result.get("ok"):
        return result
    order = result["order"]
    tracking = order.get("tracking") or {}
    if not tracking:
        return {
            "ok": True,
            "order": order,
            "tracking": {},
            "summary": f"订单 {order_number} 暂未生成物流单号",
        }
    latest = (tracking.get("nodes") or [{}])[0]
    return {
        "ok": True,
        "order": order,
        "tracking": tracking,
        "summary": f"{tracking.get('carrier', '快递')} {tracking.get('tracking_no', '')} · {tracking.get('status', order['status'])} · {latest.get('text', '')}",
    }


def check_return_policy(
    order_number: str,
    customer_id: str,
    reason: str = "",
    requested_type: str = "退货退款",
) -> dict:
    base = get_order(order_number, customer_id)
    if not base.get("ok"):
        return {**base, "eligible": False, "state": "not_found"}

    order = base["order"]
    quality = _is_quality_issue(reason)
    washed = _looks_washed(reason)
    active = query_one(
        """SELECT * FROM return_cases
        WHERE order_number = ? AND status IN ('待审核','待质检审核','待寄回','处理中')
        ORDER BY id DESC LIMIT 1""",
        (order["order_number"],),
    )
    if active:
        return {
            "ok": True,
            "eligible": False,
            "state": "active_return",
            "order": order,
            "existing_return": active,
            "summary": f"订单已有进行中的售后单 {active['return_no']}（{active['status']}）",
            "error": "这笔订单已经有一张进行中的售后单，请等待处理或补充图片，不需要重复提交。",
        }

    if order["status"] in {"待发货", "已发货"}:
        return {
            "ok": True,
            "eligible": False,
            "state": "not_delivered",
            "order": order,
            "summary": f"订单当前为 {order['status']}，尚未签收",
            "error": "签收次日起 7 天内可以申请无理由退换；如果收到时发现问题，请先拍照保留凭证。",
            "policy_note": "签收次日起 7 天内可申请无理由退换货。",
        }

    if order["status"] == "已取消":
        return {
            "ok": True,
            "eligible": False,
            "state": "cancelled",
            "order": order,
            "summary": "订单已取消",
            "error": "已取消的订单无需申请退换。",
        }

    delivered_at = order.get("delivered_at")
    if not delivered_at:
        return {
            "ok": True,
            "eligible": False,
            "state": "unknown_delivery",
            "order": order,
            "summary": "缺少签收时间",
            "error": "暂时无法确认签收时间，建议转人工专员核实。",
        }

    try:
        delivered = date.fromisoformat(delivered_at[:10])
        days = (date.today() - delivered).days
    except ValueError:
        days = 999

    if order["status"] not in {"已签收", "已完成"}:
        return {
            "ok": True,
            "eligible": False,
            "state": "not_signed",
            "order": order,
            "summary": f"订单状态为 {order['status']}",
            "error": "订单尚未完成签收，暂不能申请退换。",
        }

    if washed and not quality:
        return {
            "ok": True,
            "eligible": False,
            "state": "washed",
            "order": order,
            "days": days,
            "summary": "商品已洗涤或穿着，影响二次销售",
            "error": "吊牌完好、未洗涤、未穿着是 7 天无理由退换的前提。您反馈已洗涤/穿着且不是质量问题，暂时无法按无理由申请；如果认为存在质量问题，可以转人工专员核实。",
            "policy_note": "已洗涤、已穿着或影响二次销售的商品不支持无理由退换。",
        }

    if days > settings.return_window_days:
        if quality:
            return {
                "ok": True,
                "eligible": True,
                "state": "quality_review",
                "quality_issue": True,
                "review_required": True,
                "order": order,
                "days": days,
                "summary": f"签收已 {days} 天，超出 7 天无理由期限；您反馈质量问题，可转人工核实",
                "message": f"这笔订单签收已 {days} 天，超出 7 天无理由期限。不过您反馈的是质量问题，我可以先为您登记售后单，需要您补充瑕疵照片，人工专员会优先核实。",
                "policy_note": "质量问题不受 7 天无理由期限限制，但需提供照片由人工专员核实。",
            }
        return {
            "ok": True,
            "eligible": False,
            "state": "expired",
            "order": order,
            "days": days,
            "summary": f"签收已 {days} 天，超过 7 天无理由期限",
            "error": f"这笔订单签收已 {days} 天，超过 7 天无理由退换期限，暂时无法按无理由申请。如果您认为存在质量问题，可以告诉我具体情况，我帮您转人工核实。",
            "policy_note": "签收次日起 7 天内可申请无理由退换货。",
        }

    return {
        "ok": True,
        "eligible": True,
        "state": "eligible",
        "quality_issue": quality,
        "review_required": False,
        "order": order,
        "days": days,
        "summary": f"签收第 {max(days, 0)} 天，符合 7 天无理由退换条件",
        "message": "这笔订单在签收次日起 7 天内，商品吊牌完好、未洗涤、未穿着即可申请退换。",
        "policy_note": "签收次日起 7 天内可申请无理由退换货，吊牌需完好、商品未洗涤未穿着。",
    }


def _next_return_no() -> str:
    prefix = f"RT{date.today().strftime('%Y%m%d')}"
    rows = query_all("SELECT return_no FROM return_cases WHERE return_no LIKE ?", (prefix + "%",))
    seq = len(rows) + 1
    return f"{prefix}{seq:03d}"


def create_return(
    order_number: str,
    customer_id: str,
    reason: str = "不喜欢",
    requested_type: str | None = None,
) -> dict:
    text = f"{reason} {requested_type or ''}"
    if requested_type:
        return_type = requested_type
    else:
        return_type = "换货" if "换" in text else "退货退款"
    eligibility = check_return_policy(order_number, customer_id, reason, return_type)
    if not eligibility.get("eligible"):
        return {**eligibility, "ok": False, "created": False}
    order = eligibility["order"]
    status_value = "待质检审核" if eligibility.get("review_required") else "待审核"
    refund_amount = 0.0 if return_type == "换货" else float(order["paid_amount"])
    return_no = _next_return_no()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO return_cases
            (return_no, order_number, customer_id, type, reason, status, refund_amount, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                return_no,
                order["order_number"],
                customer_id,
                return_type,
                reason,
                status_value,
                refund_amount,
                now_iso(),
                now_iso(),
            ),
        )
    return {
        "ok": True,
        "created": True,
        "summary": f"已创建售后单 {return_no}（{status_value}）",
        "return_case": {
            "return_no": return_no,
            "order_number": order["order_number"],
            "type": return_type,
            "reason": reason,
            "status": status_value,
            "refund_amount": refund_amount,
        },
        "eligibility": eligibility,
        "message": (
            f"已为您登记{'换货' if return_type == '换货' else '退货'}申请，售后单号 {return_no}，当前状态为「{status_value}」。"
            + (
                "请补充商品瑕疵的清晰照片，人工专员会在 24 小时内优先核实。"
                if status_value == "待质检审核"
                else "请保持吊牌、包装和赠品完整，审核通过后会有快递员联系上门取件。"
            )
        ),
    }


def get_return_status(order_number: str, customer_id: str | None = None) -> dict:
    params: list = [order_number.upper().strip()]
    sql = "SELECT * FROM return_cases WHERE order_number = ?"
    if customer_id:
        sql += " AND customer_id = ?"
        params.append(customer_id)
    sql += " ORDER BY id DESC LIMIT 1"
    row = query_one(sql, params)
    if not row:
        return {
            "ok": False,
            "summary": "没有售后单记录",
            "error": "这笔订单目前没有售后申请记录。需要我帮您确认是否符合退换条件吗？",
        }
    return {
        "ok": True,
        "return_case": row,
        "summary": f"售后单 {row['return_no']} 当前状态：{row['status']}",
    }


def lookup_coupon(query: str = "") -> dict:
    today = date.today().isoformat()
    rows = query_all(
        "SELECT * FROM coupons WHERE expires_at >= ? ORDER BY min_spend ASC", (today,)
    )
    q = query or ""
    matched = []
    for row in rows:
        haystack = " ".join(
            str(row.get(k, "")) for k in ("code", "title", "rule", "description")
        )
        if not q or any(term in haystack for term in [q, q.replace("优惠券", ""), q.replace("券", "")] if term):
            matched.append(row)
    if not matched:
        if any(word in q for word in ["新客", "新人"]):
            matched = [r for r in rows if "NEW50" == r["code"]]
        elif any(word in q for word in ["大衣", "外套"]):
            matched = [r for r in rows if r["code"] in {"WINTER100", "ZHIYU30"}]
        elif any(word in q for word in ["礼服", "裙子"]):
            matched = [r for r in rows if r["code"] in {"DRESS80", "ZHIYU30"}]
        else:
            matched = rows
    return {
        "ok": True,
        "coupons": matched,
        "summary": f"找到 {len(matched)} 张可用优惠券",
    }
