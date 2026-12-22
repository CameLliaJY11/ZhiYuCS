"""LangGraph orchestration for the ZhiYu clothing customer-service platform.

The graph is intentionally readable: a rule-based router dispatches to one of
four domain agents (plus a general/FAQ fallback and a human-handoff path). Each
agent calls deterministic tools, retrieves policy evidence with RAG and then
composes a grounded reply. An optional LLM only *polishes* the verified draft;
when no API key is configured the platform remains fully functional offline.
"""
from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import catalog, llm, orders, rag, tools
from .config import settings
from .db import query_one
from .utils import find_order_number, jloads, truncate

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
AGENTS = {
    "product": "商品顾问 Agent",
    "order": "订单物流 Agent",
    "aftersales": "售后专员 Agent",
    "human": "人工协同 Agent",
    "faq": "知识服务 Agent",
    "general": "通用服务 Agent",
}
AGENT_SKILLS = {
    "商品顾问 Agent": "商品推荐 · 搭配灵感 · 尺码/库存/优惠",
    "订单物流 Agent": "订单查询 · 物流轨迹 · 时效说明",
    "售后专员 Agent": "退换资格 · 售后登记 · 质量问题核验",
    "人工协同 Agent": "上下文转交 · 工单跟进",
    "知识服务 Agent": "服务政策 · 会员权益 · 发票/洗护",
    "通用服务 Agent": "品牌介绍 · 能力引导",
}

HUMAN_TRIGGERS = ["转人工", "人工客服", "人工专员", "找人工", "要人工", "人工", "真人客服", "投诉", "举报", "12315", "维权"]
AFTERSALES_TRIGGERS = [
    "退货", "换货", "退款", "能退", "可以退", "想退", "想换", "退换", "售后", "寄回",
    "质量问题", "瑕疵", "抽丝", "掉色", "褪色", "破洞", "破损", "污渍", "开线", "起球",
    "缩水", "洗了", "洗过", "穿了", "无理由", "吊牌", "7天", "七天", "退掉", "退了",
]
LOGISTICS_TRIGGERS = [
    "物流", "快递", "到哪", "发货", "签收", "运单", "配送", "到货", "几天到",
    "发货时间", "查物流", "查快递", "运输", "多久能到",
]
PRODUCT_TRIGGERS = [
    "推荐", "衬衫", "披肩", "针织", "裤", "礼服", "连衣裙", "裙", "大衣", "外套",
    "尺码", "身高", "体重", "码", "搭配", "显瘦", "显高", "显白", "显黑", "面料",
    "颜色", "库存", "有货", "现货", "优惠券", "优惠", "满减", "新客", "年会", "通勤",
    "度假", "小个子", "高个子", "黄皮", "肤色", "能穿", "合适",
]
FAQ_TRIGGERS = [
    "会员", "积分", "发票", "礼品", "包装", "色差", "怎么洗", "如何洗", "洗护",
    "起皱", "保养", "服务时间", "客服几点", "营业时间", "优惠券规则", "满减规则",
]
ORDER_TRIGGERS = ["订单", "查单", "付款", "支付", "订单号", "订单状态"]
PRODUCT_HINTS = [
    ("衬衫", "上装"), ("披肩", "针织"), ("针织", "针织"), ("工装裤", "裤装"),
    ("裤", "裤装"), ("礼服", "连衣裙"), ("连衣裙", "连衣裙"), ("裙", "连衣裙"),
    ("大衣", "外套"), ("外套", "外套"),
]
HUMAN_ORDER_TRIGGERS = ["转人工", "人工", "投诉", "举报", "12315", "维权"]
CREATE_PATTERN = re.compile(
    r"(帮我|给我|替我|我要|我想|那就|麻烦|请|现在|直接)?\s*(登记|申请|办理|提交|发起|确认)\s*(一下|一个|一张|下)?\s*(售后|退货|换货|退款|退换)"
)
CREATE_WORDS = ["帮我登记", "帮我申请", "帮我办理", "帮我提交", "办吧", "申请吧", "登记吧", "那就麻烦", "按这个办"]
AFFIRM_WORDS = ["好的", "可以", "需要", "是的", "嗯", "行", "确认", "麻烦"]
COUPON_WORDS = ["优惠券", "优惠", "满减", "折扣", "券", "新客"]
SIZE_WORDS = ["尺码", "码数", "穿什么码", "多大码", "合适", "码"]
CARE_WORDS = ["怎么洗", "如何洗", "洗护", "清洗", "保养", "起球", "缩水", "起皱", "熨烫", "干洗"]
OUTFIT_WORDS = ["搭配", "整套", "一身", "套装", "穿搭", "全身", "造型"]
ORDER_STATUS_WORDS = ["售后单", "进度", "进展", "退货单", "退换单"]
QUALITY_WORDS = ["抽丝", "破洞", "破损", "瑕疵", "污渍", "掉色", "褪色", "开线", "拉链坏", "质量问题", "串色", "染色"]
TRACKING_REPLY_WORDS = ["多久", "几天", "时效", "什么时候到", "发货时间", "多久能到"]
BANNED_LLM_WORDS = ["任何时间", "随时", "绝对", "100%", "保证退", "肯定能退", "直接寄回就行", "直接退货就行"]
COLOR_ADVICE = {
    "P1001": "海盐蓝是低饱和灰调蓝，对黄皮比较友好；想更提亮可以选燕麦白，或搭配浅色下装。",
    "P1002": "奶油杏偏暖调，搭配深色内搭更显白，也能压住流苏的甜感。",
    "P1003": "烟粉是低饱和暖调粉，肤色偏黄可以选炭黑更稳妥；搭配简洁上装更利落。",
    "P1004": "绯红饱和度高、气场强；如果担心肤色显暗，墨黑更稳妥，妆面可以用亮色唇重点提气色。",
    "P1005": "焦糖驼是暖调大地色，适合秋冬；石墨灰更冷静，也更不挑肤色。",
}
PRODUCT_ORDER_KEYWORDS = ["衬衫", "披肩", "针织", "工装裤", "裤", "礼服", "裙", "大衣", "外套"]


class ChatState(TypedDict, total=False):
    session_id: str
    customer_id: str
    user_input: str
    history: list[dict]
    previous_intent: str
    previous_product_id: str
    previous_order_number: str
    profile: dict
    intent: str
    agent: str
    reply: str
    tool_calls: list[dict]
    citations: list[dict]
    products: list[dict]
    orders: list[dict]
    tracking: dict
    eligibility: dict
    return_case: dict
    ticket: dict
    handoff: bool
    handoff_created: bool
    meta: dict
    error: str


# ---------------------------------------------------------------------------
# History / state helpers
# ---------------------------------------------------------------------------
def _meta_of(message: dict) -> dict:
    meta = message.get("meta")
    if isinstance(meta, str):
        meta = jloads(meta, {})
    return meta if isinstance(meta, dict) else {}


def _prior_buyers(history: list[dict], limit: int = 8) -> list[str]:
    texts: list[str] = []
    for message in history or []:
        if message.get("role") in {"buyer", "user", "customer"} and message.get("content"):
            texts.append(str(message["content"]))
    return texts[-limit:]


def _prior_buyer_text(history: list[dict], limit: int = 8) -> str:
    return "\n".join(_prior_buyers(history, limit))


def _last_assistant_text(history: list[dict]) -> str:
    for message in reversed(history or []):
        if message.get("role") in {"assistant", "ai"}:
            return str(message.get("content") or "")
    return ""


def _last_meta_value(history: list[dict], key: str):
    for message in reversed(history or []):
        meta = _meta_of(message)
        if meta.get(key):
            return meta[key]
    return None


def _last_product_id(history: list[dict], state: ChatState) -> str | None:
    for message in reversed(history or []):
        meta = _meta_of(message)
        for key in ("product_ids", "products"):
            value = meta.get(key)
            if isinstance(value, list) and value:
                first = value[0]
                if isinstance(first, dict):
                    return str(first.get("id") or "") or None
                return str(first)
        cards = meta.get("product_cards")
        if isinstance(cards, list) and cards and isinstance(cards[0], dict):
            return str(cards[0].get("id") or "") or None
    return state.get("previous_product_id")


def _last_order_number(history: list[dict]) -> str | None:
    for message in reversed(history or []):
        meta = _meta_of(message)
        value = meta.get("order_number")
        if value:
            return str(value)
        case = meta.get("return_case")
        if isinstance(case, dict) and case.get("order_number"):
            return str(case["order_number"])
    return None


def _log_tool(log: list[dict], name: str, args: dict, customer_id: str | None) -> dict:
    trace = tools.call_tool(name, args, customer_id, include_result=True)
    log.append(
        {
            "name": trace.get("name", name),
            "arguments": trace.get("arguments", args),
            "ok": bool(trace.get("ok")),
            "summary": trace.get("summary", ""),
            "duration_ms": trace.get("duration_ms", 0),
        }
    )
    return trace


def _public_order(order: dict) -> dict:
    if not order:
        return {}
    return {
        "order_number": order.get("order_number"),
        "status": order.get("status"),
        "items": order.get("items") or [],
        "total_amount": order.get("total_amount"),
        "paid_amount": order.get("paid_amount"),
        "coupon": order.get("coupon"),
        "created_at": order.get("created_at"),
        "paid_at": order.get("paid_at"),
        "delivered_at": order.get("delivered_at"),
        "tracking": order.get("tracking") or {},
    }


def _order_brief(order: dict, with_tracking: bool = False) -> str:
    items = "、".join(
        f"{item.get('name', '')}（{item.get('color', '')}/{item.get('size', '')}码）"
        for item in order.get("items", [])
    )
    text = f"订单 {order.get('order_number')}｜{order.get('status')}｜{items}｜实付 ¥{float(order.get('paid_amount') or 0):.0f}"
    tracking = order.get("tracking") or {}
    if with_tracking and tracking:
        text += f"\n物流：{tracking.get('carrier', '快递')} {tracking.get('tracking_no', '')}（{tracking.get('status', '')}）"
    return text


def _meta(agent: str, intent: str, log: list[dict], citations: list[dict], **extra) -> dict:
    meta = {
        "type": "ai",
        "agent": agent,
        "intent": intent,
        "skills": AGENT_SKILLS.get(agent, ""),
        "tools": [item["name"] for item in log],
        "tool_trace": log,
        "citations": citations,
    }
    meta.update(extra)
    return meta


def _extract_profile(text: str, base: dict | None) -> dict:
    profile = dict(base or {})
    upper = (text or "").upper()
    height = re.search(r"身高\s*[:：]?\s*(1[3-9]\d)", text) or re.search(r"(1[3-9]\d)\s*(?:CM|厘米)", upper)
    if height:
        profile["height"] = int(height.group(1))
    meter = re.search(r"1\s*米\s*(5\d|6\d)", text)
    if meter:
        profile["height"] = 100 + int(meter.group(1))
    weight = re.search(r"体重\s*[:：]?\s*(\d{2,3}(?:\.\d+)?)", text) or re.search(
        r"(\d{2,3}(?:\.\d+)?)\s*(KG|公斤|千克|斤)", text, flags=re.IGNORECASE
    )
    if weight:
        value = float(weight.group(1))
        unit = weight.group(2) if weight.lastindex and weight.lastindex >= 2 else "KG"
        if str(unit).upper() in {"斤"}:
            value = value / 2
        profile["weight"] = round(value, 1)
    usual = re.search(
        r"(?:平时|平常|常穿|一般|通常)?\s*(?:穿|尺码|码数)\s*[:：]?\s*(XXS|XS|S|M|L|XL|XXL)(?![A-Z])",
        upper,
    )
    if usual:
        profile["usual_size"] = usual.group(1)
    lowered = (text or "").lower()
    for word, value in [("宽松", "宽松"), ("oversize", "宽松"), ("落肩", "宽松"), ("修身", "修身")]:
        if word in lowered:
            profile["fit"] = value
            break
    profile.setdefault("fit", "常规")
    return profile


def _infer_category(text: str) -> str | None:
    for keyword, category in PRODUCT_HINTS:
        if keyword in text:
            return category
    return None


def _explicit_color(product: dict, text: str) -> str | None:
    for color in product.get("colors") or []:
        if color in text:
            return color
    if "蓝色" in text and "海盐蓝" in (product.get("colors") or []):
        return "海盐蓝"
    if "白色" in text and "燕麦白" in (product.get("colors") or []):
        return "燕麦白"
    if "粉色" in text and "烟粉" in (product.get("colors") or []):
        return "烟粉"
    if "黑色" in text and "墨黑" in (product.get("colors") or []):
        return "墨黑"
    return None


def _explicit_size(product: dict, text: str) -> str | None:
    upper = (text or "").upper()
    if "均码" in text and "均码" in (product.get("sizes") or []):
        return "均码"
    for size in product.get("sizes") or []:
        if size == "均码":
            continue
        if re.search(rf"(?<![A-Z0-9]){re.escape(size)}(?![A-Z0-9])", upper):
            return size
    return None


def _extract_budget(text: str) -> float | None:
    match = re.search(r"(?:预算|不超过|控制在|最多)?\s*(\d{3,5})\s*(?:元|块|以内|以下|左右)", text)
    if match:
        return float(match.group(1))
    match = re.search(r"预算\s*[:：]?\s*(\d{3,5})", text)
    return float(match.group(1)) if match else None


def _wants_create(text: str, history: list[dict]) -> bool:
    t = (text or "").strip()
    if CREATE_PATTERN.search(t):
        return True
    if any(word in t for word in CREATE_WORDS):
        return True
    offered = "登记" in _last_assistant_text(history)
    if offered and len(t) <= 12 and any(word in t for word in AFFIRM_WORDS):
        return True
    return False


def _is_policy_question(text: str) -> bool:
    if any(word in text for word in ["政策", "规则", "流程", "时效", "标准", "几天内", "多少天"]):
        return True
    return bool(re.search(r"(怎么|如何)(退|换)", text or ""))


def _product_mention(text: str) -> bool:
    return any(keyword in text for keyword in [w for w, _ in PRODUCT_HINTS])


def _policy_reply(citations: list[dict], text: str, prefix: str = "退换货规则") -> str:
    if not citations:
        return ""
    doc = rag.get_doc(citations[0]["doc_id"]) or {}
    lines = [line.strip() for line in str(doc.get("content", "")).splitlines() if line.strip()]
    body = " ".join(lines[1:3] if len(lines) > 2 else lines[1:]) if len(lines) > 1 else ""
    if not body:
        body = citations[0].get("snippet", "")
    reply = f"关于{prefix}，给您说明一下：\n{truncate(body, 360)}"
    if len(citations) > 1:
        reply += f"\n\n另外，「{citations[1].get('title', '')}」也提到：{citations[1].get('snippet', '')}"
    reply += "\n\n您把订单号告诉我，我可以直接帮您核对是否符合条件、需要准备什么。"
    return reply


# ---------------------------------------------------------------------------
# LLM polishing guard
# ---------------------------------------------------------------------------
def _polish(agent: str, user_input: str, draft: str, citations: list[dict], log: list[dict]) -> str:
    if not llm.is_enabled() or not draft:
        return draft
    context = "\n".join(
        f"- {item['name']}：{item['summary']}（{'成功' if item.get('ok') else '失败'}）" for item in log[-6:]
    )
    evidence = rag.build_context(citations[:4]) if citations else "无"
    system_prompt = (
        "你是「织语 ZHIYU」服装电商的 AI 客服顾问。必须严格以系统草稿、知识依据和工具结果为事实来源，"
        "不得新增或更改价格、库存、订单/物流/售后/工单号、政策时效。不得使用绝对化承诺"
        "（任何时间、随时、绝对、100%）。语气自然、专业、有同理心，使用中文，适当分行，"
        "不使用 Markdown 标题或代码块。保留草稿中的关键数字、编号和条件。只输出润色后的客服回复。"
    )
    user_prompt = f"""用户问题：{user_input}
系统草稿：
{draft}

工具结果摘要：
{context or '无'}

知识依据：
{evidence}

请只润色系统草稿，不要改变事实与关键数字。"""
    try:
        output = llm.chat(
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.2,
            max_tokens=650,
            timeout=35.0,
        )
    except Exception:
        return draft
    if not output:
        return draft
    output = output.strip()
    if not (20 <= len(output) <= 1600):
        return draft
    if any(word in output for word in BANNED_LLM_WORDS):
        return draft
    compact_output = re.sub(r"\s+", "", output)
    for pattern in (r"¥\d+(?:\.\d+)?", r"ZY\d{10,18}", r"RT\d{11,}", r"TKT\d{6,}", r"\d+\s*天", r"[SMLX]{1,3}\s*码"):
        for token in re.findall(pattern, draft):
            if re.sub(r"\s+", "", token) not in compact_output:
                return draft
    return output


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def router_node(state: ChatState) -> dict:
    text = (state.get("user_input") or "").strip()
    session_id = state["session_id"]
    conversation = query_one("SELECT status, intent FROM conversations WHERE session_id = ?", (session_id,)) or {}
    previous_intent = str(conversation.get("intent") or "")
    previous_status = str(conversation.get("status") or "ai")

    if previous_status == "human":
        intent = "human"
    elif any(word in text for word in HUMAN_TRIGGERS):
        intent = "human"
    elif any(word in text for word in AFTERSALES_TRIGGERS):
        intent = "aftersales"
    elif any(word in text for word in LOGISTICS_TRIGGERS):
        intent = "order"
    elif any(word in text for word in PRODUCT_TRIGGERS):
        intent = "product"
    elif any(word in text for word in FAQ_TRIGGERS):
        intent = "faq"
    elif any(word in text for word in ORDER_TRIGGERS):
        intent = "order"
    elif previous_intent == "aftersales" and _is_aftersales_followup(text):
        intent = "aftersales"
    elif previous_intent == "order" and _is_order_followup(text):
        intent = "order"
    elif previous_intent == "product" and _is_product_followup(text):
        intent = "product"
    else:
        intent = "general"

    if intent not in AGENTS:
        intent = "general"
    return {
        "intent": intent,
        "agent": AGENTS[intent],
        "previous_intent": previous_intent,
        "previous_product_id": _last_product_id(state.get("history") or [], state) or "",
        "previous_order_number": _last_order_number(state.get("history") or []) or "",
    }


def _is_aftersales_followup(text: str) -> bool:
    return any(
        word in text
        for word in ["登记", "申请", "办理", "提交", "确认", "进度", "进展", "售后单", "退货单", "帮我", "好的", "可以", "需要", "那就", "是的", "嗯"]
    )


def _is_order_followup(text: str) -> bool:
    return any(word in text for word in ["帮我查", "查一下", "看看", "物流", "到哪", "发货", "签收"])


def _is_product_followup(text: str) -> bool:
    return any(word in text for word in ["这个", "这件", "这款", "那条", "它", "合适", "好看", "怎么搭", "有货", "库存", "尺码", "颜色"])


# ---------------------------------------------------------------------------
# Product agent
# ---------------------------------------------------------------------------
def product_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    history = state.get("history") or []
    customer_id = state.get("customer_id") or ""
    log: list[dict] = []
    citations: list[dict] = []
    profile = _extract_profile(_prior_buyer_text(history, 8) + "\n" + text, state.get("profile"))

    infer_category = _infer_category(text)
    outfit_query = any(word in text for word in OUTFIT_WORDS) and not infer_category
    coupon_only = any(word in text for word in COUPON_WORDS) and not infer_category and not outfit_query
    care_query = any(word in text for word in CARE_WORDS)

    primary: dict | None = None
    products: list[dict] = []
    products_meta: dict = {}
    staff_note = ""
    draft = ""
    size_message = ""
    stock_message = ""
    coupon_message = ""
    care_message = ""

    # Coupon-only question (no product context requested).
    if coupon_only:
        coupon_result = _log_tool(log, "lookup_coupon", {"query": text}, customer_id)
        coupons = coupon_result.get("result", {}).get("coupons", [])
        lines = ["目前可用的优惠券："]
        lines.extend(f"• {item['title']}：{item['rule']}（{item['code']}）" for item in coupons)
        lines.append("每笔订单限用一张，是否可用以结算页为准；新客券仅限新会员首单。")
        draft = "\n".join(lines)
        rag_query = "优惠券 满减 使用规则 新客"
        knowledge = _log_tool(log, "retrieve_knowledge", {"query": rag_query, "top_k": 2}, customer_id)
        citations = knowledge.get("result", {}).get("citations", [])
    elif outfit_query and not care_query:
        budget = _extract_budget(text)
        args = {"occasion": text}
        if budget is not None:
            args["budget"] = budget
        outfit_result = _log_tool(log, "recommend_outfit", args, customer_id)
        result = outfit_result.get("result", {})
        items = result.get("items") or []
        if items:
            lines = [f"为您搭一套：{result.get('styling_note', '')}", ""]
            lines.extend(
                f"• {item['name']}（¥{item['price']:.0f}）— {item.get('selling_points', [''])[0]}"
                for item in items
            )
            lines.append("")
            lines.append(f"参考总价 ¥{float(result.get('total_price', 0)):.0f}。")
            lines.append("告诉我身高体重和平时常穿码，我可以再帮您核对每件的尺码。")
            draft = "\n".join(lines)
            products = items
            products_meta = {"product_ids": [p["id"] for p in items], "product_cards": items}
        else:
            draft = "这套搭配暂时没有可用商品，我帮您换成单件推荐吧。您可以告诉我场合和预算。"
        knowledge = _log_tool(log, "retrieve_knowledge", {"query": text + " 搭配 场景", "top_k": 2}, customer_id)
        citations = knowledge.get("result", {}).get("citations", [])
    else:
        # Retrieve product candidates, or resolve a pronoun to the previous card.
        previous_id = _last_product_id(history, state)
        followup = previous_id and not infer_category and any(
            word in text for word in ["这个", "这件", "这款", "那条", "它", "颜色", "尺码", "有货", "库存", "合适", "好看"]
        )
        if followup:
            product_result = _log_tool(log, "get_product", {"product_id": previous_id}, customer_id)
            primary = product_result.get("result", {}).get("product")
            if primary:
                products = [primary]
        elif care_query and infer_category:
            search = _log_tool(
                log,
                "search_products",
                {"query": text, "category": infer_category, "top_k": 2},
                customer_id,
            )
            products = search.get("result", {}).get("products", [])
            primary = products[0] if products else None
        else:
            search_args = {"query": text, "top_k": 3}
            if infer_category:
                search_args["category"] = infer_category
            search = _log_tool(log, "search_products", search_args, customer_id)
            products = search.get("result", {}).get("products", [])
            primary = products[0] if products else None
            # If an explicit product category was requested but the retrieved
            # list is empty, surface a helpful fallback rather than a generic card.
            if not products and infer_category:
                search_args.pop("category", None)
                search = _log_tool(log, "search_products", search_args, customer_id)
                products = search.get("result", {}).get("products", [])
                primary = products[0] if products else None

        # Handle follow-up product references even when the user didn't name a category.
        if not primary and previous_id and not care_query:
            product_result = _log_tool(log, "get_product", {"product_id": previous_id}, customer_id)
            primary = product_result.get("result", {}).get("product")
            if primary:
                products = [primary]

        if primary:
            products_meta = {"product_ids": [p["id"] for p in products], "product_cards": products}

            # Stock check: explicit SKU requested, or a general availability question.
            color = _explicit_color(primary, text)
            size = _explicit_size(primary, text)
            asks_stock = any(word in text for word in ["有货", "库存", "现货", "还有吗", "能买", "补货"])
            if not size and color and profile.get("usual_size") in primary.get("sizes", []):
                size = profile.get("usual_size")
            if asks_stock or color or size:
                stock_args = {"product_id": primary["id"]}
                if color:
                    stock_args["color"] = color
                if size:
                    stock_args["size"] = size
                stock_result = _log_tool(log, "check_stock", stock_args, customer_id)
                result = stock_result.get("result", {})
                if result.get("ok"):
                    if result.get("in_stock"):
                        stock_message = f"库存：{result.get('summary', '')}。"
                    else:
                        stock_message = result.get("message") or f"您询问的规格暂时无货，可选：{result.get('summary', '')}"
                else:
                    stock_message = result.get("error") or "暂时无法确认库存，建议联系人工专员核实。"

            # Size recommendation based on stated profile or a direct sizing question.
            asks_size = any(word in text for word in SIZE_WORDS)
            has_metrics = bool(profile.get("height") and profile.get("weight"))
            if asks_size or has_metrics:
                size_args = {
                    "height": profile.get("height"),
                    "weight": profile.get("weight"),
                    "fit": profile.get("fit", "常规"),
                    "usual_size": profile.get("usual_size"),
                    "product_id": primary["id"],
                }
                generic_size = _log_tool(log, "size_recommendation", size_args, customer_id)
                result = generic_size.get("result", {})
                if result.get("ok"):
                    size_message = result.get("message", "")
                elif result.get("error"):
                    size_message = result.get("error", "")
            elif profile.get("usual_size"):
                size_message = f"您平时穿 {profile['usual_size']} 码，这类落肩版型通常按常穿码选择即可；如果喜欢更宽松，可以大一码。"

            # Coupon availability is useful even in a product consultation.
            if any(word in text for word in COUPON_WORDS) and not care_query:
                coupon_result = _log_tool(log, "lookup_coupon", {"query": text}, customer_id)
                coupons = coupon_result.get("result", {}).get("coupons", [])
                if coupons:
                    chosen = coupons[:2]
                    coupon_message = "优惠方面：" + "；".join(
                        f"{item['title']}（{item['rule']}）" for item in chosen
                    ) + "。是否可用以结算页为准，每单限用一张。"
                    citations.append(
                        {
                            "doc_id": "DOC-COUPON-01",
                            "title": "优惠券与满减使用规则",
                            "snippet": "每笔订单只能使用一张优惠券，实际支付金额以结算页为准。",
                        }
                    )

            # RAG evidence: product doc + care / size / styling guidance.
            rag_query = f"{text} {primary['name']} {primary.get('category', '')}"
            if care_query:
                rag_query += " 洗护 清洗 保养"
            knowledge = _log_tool(log, "retrieve_knowledge", {"query": rag_query, "top_k": 3}, customer_id)
            citations = list(knowledge.get("result", {}).get("citations", [])) + citations
            citations = _dedupe_citations(citations)

            # Compose grounded draft.
            selling = primary.get("selling_points") or []
            if followup and any(word in text for word in ["显黑", "显白", "黄皮", "肤色", "颜色"]):
                opener = f"关于「{primary['name']}」的颜色："
            elif followup and (asks_size or has_metrics or any(word in text for word in SIZE_WORDS)):
                opener = f"关于「{primary['name']}」的尺码："
            elif followup and care_query:
                opener = f"关于「{primary['name']}」的洗护："
            else:
                opener = f"推荐您看「{primary['name']}」（¥{float(primary['price']):.0f}）。"
            lines = [opener]
            lines.append(f"• 版型与亮点：{selling[0] if selling else primary.get('subtitle', '')}")
            lines.append(f"• 面料：{primary.get('fabric', '')}，{primary.get('description', '')[:70]}")
            if any(word in text for word in ["显黑", "显白", "黄皮", "肤色", "颜色"]):
                advice = COLOR_ADVICE.get(primary["id"])
                if advice:
                    lines.append(f"• 颜色建议：{advice}")
            if size_message:
                lines.append(f"• 尺码：{size_message}")
            elif not has_metrics:
                lines.append("• 尺码：您可以告诉我身高、体重和平时常穿码，我帮您更准确地判断。")
            if stock_message:
                lines.append(f"• {stock_message}")
            if coupon_message:
                lines.append(f"• {coupon_message}")
            if care_query:
                care_lines = []
                for citation in citations:
                    if citation.get("doc_id") == "DOC-CARE-01":
                        doc = rag.get_doc("DOC-CARE-01") or {}
                        for line in str(doc.get("content", "")).splitlines():
                            if primary["name"] in line or primary.get("category", "") in line:
                                care_lines.append(line.strip())
                if care_lines:
                    care_message = " ".join(care_lines[:2])
                    lines.append(f"• 洗护建议：{care_message}")
            if len(products) > 1:
                alternatives = "、".join(f"「{p['name']}」" for p in products[1:3])
                lines.append(f"同系列还可以看看 {alternatives}。")
            lines.append("如果您愿意，我也可以按场合帮您搭一套。")
            draft = "\n".join(lines)
        else:
            if care_query:
                rag_query = text + " 面料 洗护 清洗"
                knowledge = _log_tool(log, "retrieve_knowledge", {"query": rag_query, "top_k": 3}, customer_id)
                citations = knowledge.get("result", {}).get("citations", [])
                if citations:
                    top = rag.get_doc(citations[0]["doc_id"]) or {}
                    content = " ".join(
                        line.strip() for line in str(top.get("content", "")).splitlines()[1:] if line.strip()
                    )
                    draft = f"关于洗护，给您查到这些建议：\n{truncate(content, 340)}\n\n您也可以告诉我具体是哪一件，我帮您看对应的面料要求。"
                else:
                    draft = "目前没有查到对应的洗护说明。您可以告诉我具体商品，我再帮您核对。"
            elif any(word in text for word in ["优惠", "券", "满减", "折扣"]):
                coupon_result = _log_tool(log, "lookup_coupon", {"query": text}, customer_id)
                coupons = coupon_result.get("result", {}).get("coupons", [])
                lines = ["目前可用的优惠券："]
                lines.extend(f"• {item['title']}：{item['rule']}（{item['code']}）" for item in coupons)
                draft = "\n".join(lines)
                knowledge = _log_tool(log, "retrieve_knowledge", {"query": "优惠券 满减 使用规则", "top_k": 2}, customer_id)
                citations = knowledge.get("result", {}).get("citations", [])
            else:
                draft = (
                    "抱歉，暂时没有找到完全匹配的商品。您可以告诉我更具体的品类、场合、预算或颜色，"
                    "例如「通勤衬衫」「年会礼服」「1000 元以内的外套」，我再帮您精准筛选。"
                )

    draft = _polish(AGENTS["product"], text, draft, citations, log)
    meta = _meta("商品顾问 Agent", "product", log, citations, **products_meta)
    return {
        "reply": draft,
        "agent": AGENTS["product"],
        "tool_calls": log,
        "citations": citations,
        "products": products,
        "meta": meta,
        "profile": profile,
    }


def _dedupe_citations(citations: list[dict]) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for citation in citations:
        doc_id = str(citation.get("doc_id") or "")
        if doc_id and doc_id not in seen:
            seen.add(doc_id)
            result.append(citation)
    return result


# ---------------------------------------------------------------------------
# Order agent
# ---------------------------------------------------------------------------
def _is_list_orders(text: str) -> bool:
    if any(word in text for word in ["物流", "到哪", "发货", "签收", "快递", "配送", "运单", "运输"]):
        return False
    return any(word in text for word in ["查订单", "我的订单", "订单列表", "全部订单", "订单状态", "订单详情"]) or (
        text.strip() in {"订单", "查单", "订单号"}
    )


def _choose_order(orders: list[dict], text: str, mode: str) -> dict | None:
    combined = text or ""
    scored: list[tuple[float, int, dict]] = []
    upper = combined.upper()
    mentioned_sizes = set(re.findall(r"(?<![A-Z0-9])(XXS|XS|S|M|L|XL|XXL)(?![A-Z0-9])", upper))
    for index, order in enumerate(orders):
        score = 0.0
        for item in order.get("items", []):
            name = item.get("name", "")
            if name and name in combined:
                score += 14
            for keyword in PRODUCT_ORDER_KEYWORDS:
                if keyword in combined and keyword in name:
                    score += 5
            if item.get("color") and item["color"] in combined:
                score += 4
            if item.get("size") and item["size"] in mentioned_sizes:
                score += 3
        if mode == "logistics":
            if order.get("status") == "已发货":
                score += 6
            if "签收" in combined and order.get("status") in {"已签收", "已完成"}:
                score += 4
        if mode == "aftersales":
            if order.get("status") in {"已签收", "已完成"}:
                score += 4
            if "物流" in combined:
                score -= 2
        if "最近" in combined or "最新" in combined:
            score += max(0, 3 - index)
        scored.append((score, index, order))
    scored.sort(key=lambda item: (item[0], -item[1]), reverse=True)
    if not scored:
        return None
    best_score, _, best_order = scored[0]
    if best_score > 0:
        return best_order
    if mode == "logistics":
        shipped = [o for o in orders if o.get("status") == "已发货"]
        if len(orders) == 1:
            return orders[0]
        if len(shipped) == 1:
            return shipped[0]
        return None
    if mode == "aftersales":
        delivered = [o for o in orders if o.get("status") in {"已签收", "已完成"}]
        if len(orders) == 1:
            return orders[0]
        if len(delivered) == 1:
            return delivered[0]
    return None


def _resolve_order(state: ChatState, log: list[dict], mode: str, text: str) -> tuple[dict | None, list[dict], dict]:
    history = state.get("history") or []
    customer_id = state.get("customer_id") or ""
    combined = " ".join(_prior_buyers(history, 4) + [text])
    explicit = find_order_number(text) or _last_order_number(history)
    if explicit:
        trace = _log_tool(log, "get_order", {"order_number": explicit}, customer_id)
        result = trace.get("result", {})
        if result.get("ok"):
            return result.get("order"), [], result
        return None, [], result
    trace = _log_tool(log, "list_orders", {}, customer_id)
    result = trace.get("result", {})
    all_orders = result.get("orders") or []
    if not all_orders:
        return None, [], result
    order = _choose_order(all_orders, combined + " " + text, mode)
    return order, all_orders, result


def order_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    history = state.get("history") or []
    customer_id = state.get("customer_id") or ""
    log: list[dict] = []
    citations: list[dict] = []
    products_meta: dict = {}
    orders_meta: list[dict] = []
    tracking_meta: dict = {}
    order: dict | None = None
    draft = ""

    if _is_list_orders(text):
        trace = _log_tool(log, "list_orders", {}, customer_id)
        result = trace.get("result", {})
        orders_list = result.get("orders") or []
        if not orders_list:
            draft = "当前账号下还没有订单。您可以先看看商品推荐，或者告诉我您想了解的服务。"
        else:
            lines = [f"您名下共有 {len(orders_list)} 笔订单："]
            for item in orders_list:
                lines.append("• " + _order_brief(item))
            lines.append("需要查物流或办理售后，直接告诉我订单号、商品名或「最近那笔」即可。")
            draft = "\n".join(lines)
            orders_meta = [_public_order(o) for o in orders_list]
    else:
        order, all_orders, trace = _resolve_order(state, log, "logistics", text)
        if not order:
            if all_orders:
                lines = ["为了查到正确的物流，请告诉我是哪一笔订单："]
                lines.extend("• " + _order_brief(item) for item in all_orders)
                lines.append("您也可以直接回复订单号后四位或商品名。")
                draft = "\n".join(lines)
                orders_meta = [_public_order(o) for o in all_orders]
            elif trace.get("result", {}).get("orders") == []:
                draft = "当前账号下没有可查询的订单。您是不是想了解配送时效？现货订单付款后 48 小时内发出，一般 2-4 天送达。"
                knowledge = _log_tool(log, "retrieve_knowledge", {"query": "配送 物流 发货 时效", "top_k": 2}, customer_id)
                citations = knowledge.get("result", {}).get("citations", [])
            else:
                draft = trace.get("result", {}).get("error") or "暂时没有找到这笔订单，请核对订单号后再试。"
        else:
            orders_meta = [_public_order(order)]
            order_number = order["order_number"]
            tracking_result = _log_tool(log, "track_logistics", {"order_number": order_number}, customer_id)
            tracked = tracking_result.get("result", {})
            tracking = tracked.get("tracking") or order.get("tracking") or {}
            tracking_meta = tracking
            lines = [f"已经帮您查到订单 {order_number}（{order.get('status')}）："]
            items = "、".join(
                f"{item.get('name', '')}（{item.get('color', '')}/{item.get('size', '')}码）"
                for item in order.get("items", [])
            )
            lines.append(f"• 商品：{items}")
            lines.append(f"• 实付：¥{float(order.get('paid_amount') or 0):.0f}")
            if tracking:
                lines.append(f"• 物流：{tracking.get('carrier', '快递')} {tracking.get('tracking_no', '')}")
                lines.append(f"• 当前状态：{tracking.get('status') or order.get('status')}")
                nodes = tracking.get("nodes") or []
                if nodes:
                    lines.append("最新节点：")
                    for node in nodes[:3]:
                        lines.append(f"  {str(node.get('time', ''))[5:16].replace('T', ' ')}  {node.get('text', '')}")
                if tracking.get("eta"):
                    lines.append(f"预计送达：{str(tracking.get('eta'))[:10]}")
            else:
                lines.append("• 物流：暂未生成物流单号，商家通常会在付款后 48 小时内发出。")
            if any(word in text for word in TRACKING_REPLY_WORDS) or any(word in text for word in ["费用", "运费"]):
                knowledge = _log_tool(log, "retrieve_knowledge", {"query": "配送 物流 发货 时效 运费", "top_k": 2}, customer_id)
                citations = knowledge.get("result", {}).get("citations", [])
                if citations:
                    lines.append(f"补充说明：{citations[0].get('snippet', '')}")
            lines.append("需要我帮您核对签收时间或办理退换货吗？")
            draft = "\n".join(lines)

    draft = _polish(AGENTS["order"], text, draft, citations, log)
    meta = _meta(
        "订单物流 Agent",
        "order",
        log,
        citations,
        orders=orders_meta,
        order_number=order.get("order_number") if order else _last_meta_value(history, "order_number"),
        tracking=tracking_meta,
    )
    return {
        "reply": draft,
        "agent": AGENTS["order"],
        "tool_calls": log,
        "citations": citations,
        "orders": orders_meta,
        "tracking": tracking_meta,
        "meta": meta,
    }


# ---------------------------------------------------------------------------
# After-sales agent
# ---------------------------------------------------------------------------
def _return_policy_only(state: ChatState, log: list[dict], text: str) -> tuple[bool, list[dict], str]:
    history = state.get("history") or []
    if not _is_policy_question(text):
        return False, [], ""
    if find_order_number(text) or _last_order_number(history):
        return False, [], ""
    if _product_mention(text):
        return False, [], ""
    # "怎么退货" style questions without an order mention: answer the policy first.
    trace = _log_tool(
        log,
        "retrieve_knowledge",
        {"query": "退换货政策 7天无理由 吊牌 洗涤 流程 时效", "top_k": 3},
        state.get("customer_id") or "",
    )
    citations = trace.get("result", {}).get("citations", [])
    return True, citations, _policy_reply(citations, text)


def aftersales_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    history = state.get("history") or []
    customer_id = state.get("customer_id") or ""
    log: list[dict] = []
    citations: list[dict] = []
    order: dict | None = None
    eligibility: dict = {}
    return_case: dict = {}
    ticket: dict = {}
    handoff = False
    handoff_created = False
    orders_meta: list[dict] = []
    draft = ""

    # Pure policy question, handled without first asking for an order.
    policy_only, citations, policy_text = _return_policy_only(state, log, text)
    if policy_only:
        draft = policy_text
        meta = _meta("售后专员 Agent", "aftersales", log, citations)
        return {
            "reply": _polish(AGENTS["aftersales"], text, draft, citations, log),
            "agent": AGENTS["aftersales"],
            "tool_calls": log,
            "citations": citations,
            "meta": meta,
        }

    order, all_orders, trace = _resolve_order(state, log, "aftersales", text)
    if callable(order):  # defensive guard against an accidental callable result
        order = order()

    if not order:
        if all_orders:
            lines = ["为了判断是否符合退换条件，需要先确认是哪一笔订单："]
            lines.extend("• " + _order_brief(item) for item in all_orders)
            lines.append("请告诉我订单号、商品名，或者直接说「最近那笔」。")
            draft = "\n".join(lines)
            orders_meta = [_public_order(o) for o in all_orders]
        elif trace.get("result", {}).get("orders") == []:
            draft = "当前账号下还没有可办理售后的订单。若您想了解退换规则，可以告诉我，我帮您说明。"
        else:
            draft = trace.get("result", {}).get("error") or "暂时没有找到这笔订单，请核对订单号后再试。"
        meta = _meta("售后专员 Agent", "aftersales", log, citations, orders=orders_meta)
        return {
            "reply": _polish(AGENTS["aftersales"], text, draft, citations, log),
            "agent": AGENTS["aftersales"],
            "tool_calls": log,
            "citations": citations,
            "orders": orders_meta,
            "meta": meta,
        }

    orders_meta = [_public_order(order)]
    order_number = order["order_number"]
    reason_history = _prior_buyers(history, 3)
    reason = "；".join([*reason_history, text])
    requested_type = "换货" if ("换货" in reason or "想换" in reason or "换一件" in reason) else "退货退款"
    wants_status = any(word in text for word in ORDER_STATUS_WORDS)
    wants_create = _wants_create(text, history)

    if wants_status:
        status_trace = _log_tool(log, "get_return_status", {"order_number": order_number}, customer_id)
        status_result = status_trace.get("result", {})
        if status_result.get("ok"):
            case = status_result.get("return_case") or {}
            refund = case.get("refund_amount")
            draft = (
                f"订单 {order_number} 的最新售后单是 {case.get('return_no')}。\n"
                f"• 类型：{case.get('type', '')}\n"
                f"• 当前状态：{case.get('status', '')}\n"
                + (f"• 退款金额：¥{float(refund):.0f}\n" if refund else "")
                + "您不需要重复提交；如果状态长时间未更新，我可以为您转接人工专员。"
            )
            return_case = dict(case)
            citations = []
            meta = _meta(
                "售后专员 Agent",
                "aftersales",
                log,
                citations,
                order=orders_meta[0],
                order_number=order_number,
                return_case=return_case,
                eligibility={"state": "active_return", "eligible": False},
            )
            return {
                "reply": _polish(AGENTS["aftersales"], text, draft, citations, log),
                "agent": AGENTS["aftersales"],
                "tool_calls": log,
                "citations": citations,
                "orders": orders_meta,
                "meta": meta,
            }

    policy_trace = _log_tool(
        log,
        "check_return_policy",
        {"order_number": order_number, "reason": truncate(reason, 500), "requested_type": requested_type},
        customer_id,
    )
    eligibility = policy_trace.get("result") or {}
    state_value = eligibility.get("state", "")
    eligible = bool(eligibility.get("eligible"))
    review_required = bool(eligibility.get("review_required"))
    quality_issue = bool(eligibility.get("quality_issue")) or any(word in reason for word in QUALITY_WORDS)

    knowledge = _log_tool(
        log,
        "retrieve_knowledge",
        {"query": f"{text} 退换货 7天 无理由 质量问题 洗涤 吊牌 流程", "top_k": 3},
        customer_id,
    )
    citations = knowledge.get("result", {}).get("citations", [])

    # Empathy opener for quality complaints.
    apology = "非常抱歉给您带来不便，我先帮您核对这笔订单的情况。" if quality_issue else ""
    lines = [x for x in [apology] if x]

    if eligible:
        if review_required:
            # Out-of-window quality issue: may be registered, but needs a human review.
            if wants_create:
                create_trace = _log_tool(
                    log,
                    "create_return",
                    {"order_number": order_number, "reason": truncate(reason, 500), "requested_type": requested_type},
                    customer_id,
                )
                created = create_trace.get("result") or {}
                if created.get("ok"):
                    return_case = created.get("return_case") or {}
                    lines.append(created.get("message", ""))
                    ticket_trace = _log_tool(
                        log,
                        "create_ticket",
                        {
                            "session_id": state["session_id"],
                            "subject": f"质量问题售后核实 · {order_number}",
                            "reason": truncate(reason, 500),
                            "order_number": order_number,
                            "priority": "高",
                        },
                        customer_id,
                    )
                    ticket_result = ticket_trace.get("result") or {}
                    if ticket_result.get("ok"):
                        ticket = ticket_result.get("ticket") or {}
                        handoff = True
                        handoff_created = bool(ticket_result.get("created"))
                        lines.append(
                            f"同时已为您转接人工专员，工单号 {ticket.get('ticket_no', '')}，"
                            "专员会结合售后单和凭证优先核实；会话记录已一并转交，无需重复描述。"
                        )
                    else:
                        lines.append("人工工单暂时没有创建成功，请稍后再试或联系人工客服。")
                else:
                    lines.append(created.get("error") or "售后单暂时没有创建成功，请稍后再试。")
            else:
                lines.append(eligibility.get("message") or eligibility.get("summary", ""))
                lines.append("如需按质量问题登记，请回复「帮我登记」，我会为您创建待质检售后单并转接人工专员核实。")
                lines.append("请尽量保留商品吊牌、包装和瑕疵照片，人工专员会需要这些凭证。")
        else:
            if wants_create:
                create_trace = _log_tool(
                    log,
                    "create_return",
                    {"order_number": order_number, "reason": truncate(reason, 500), "requested_type": requested_type},
                    customer_id,
                )
                created = create_trace.get("result") or {}
                if created.get("ok"):
                    return_case = created.get("return_case") or {}
                    lines.append(created.get("message", ""))
                    lines.append("审核通过后会有快递员在 24 小时内联系上门取件；请保持吊牌、包装和赠品完整。")
                    if quality_issue:
                        lines.append("您反馈的是质量问题，请保留瑕疵照片，审核时可能需要补充；退回运费由平台承担。")
                else:
                    lines.append(created.get("error") or "售后单暂时没有创建成功，请稍后再试。")
            else:
                base = eligibility.get("message") or eligibility.get("summary", "")
                lines.append(base)
                if quality_issue:
                    lines.append(
                        "您反馈的情况属于质量问题，我们会按质量问题优先核实；请保留商品吊牌、包装和清晰照片。"
                    )
                lines.append(f"如果确认办理{requested_type}，请回复「帮我登记」，我再为您生成售后单。")
                lines.append("审核通过后 24 小时内会安排上门取件；退货退款通常 1-3 个工作日内原路到账，换货在收到退回商品后 48 小时内发出。")
    else:
        lines.append(eligibility.get("error") or eligibility.get("message") or eligibility.get("summary", "暂时无法办理。"))
        if eligibility.get("policy_note"):
            lines.append(f"政策依据：{eligibility['policy_note']}")
        if state_value in {"expired", "washed"}:
            lines.append("如果您认为存在质量问题，可以回复「转人工」，我帮您转交人工专员核实处理。")
        elif state_value == "active_return":
            existing = eligibility.get("existing_return") or {}
            if existing:
                lines.append("您可以在「售后进度」中查看当前售后单状态，无需重复提交。")
        elif state_value == "not_delivered":
            lines.append("收到货后请先检查商品；如果发现问题，建议保留快递面单和开箱照片。")
        elif state_value in {"not_found", "unknown_delivery"}:
            lines.append("您也可以回复「转人工」，由人工专员协助核实。")

    draft = "\n".join([line for line in lines if line])
    meta = _meta(
        "售后专员 Agent",
        "aftersales",
        log,
        citations,
        order=orders_meta[0],
        order_number=order_number,
        eligibility={
            "eligible": eligible,
            "state": state_value,
            "summary": eligibility.get("summary", ""),
            "message": eligibility.get("message", ""),
            "error": eligibility.get("error", ""),
            "policy_note": eligibility.get("policy_note", ""),
            "days": eligibility.get("days"),
            "quality_issue": quality_issue,
            "review_required": review_required,
            "requested_type": requested_type,
        },
        return_case=return_case,
        handoff=handoff,
        handoff_created=handoff_created,
        ticket=ticket,
    )
    return {
        "reply": _polish(AGENTS["aftersales"], text, draft, citations, log),
        "agent": AGENTS["aftersales"],
        "tool_calls": log,
        "citations": citations,
        "orders": orders_meta,
        "eligibility": meta.get("eligibility", {}),
        "return_case": return_case,
        "ticket": ticket,
        "handoff": handoff,
        "handoff_created": handoff_created,
        "meta": meta,
    }


# ---------------------------------------------------------------------------
# General / FAQ / human agents
# ---------------------------------------------------------------------------
def general_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    customer_id = state.get("customer_id") or ""
    log: list[dict] = []
    citations: list[dict] = []
    customer = query_one(
        "SELECT name, tier, points FROM customers WHERE id = ?", (customer_id,)
    ) or {}
    name = customer.get("name") or "朋友"

    if any(word in text for word in ["你是谁", "你叫什么", "你是机器人", "能做什么", "你会什么", "怎么用"]):
        draft = (
            f"您好，{name}，我是织语 ZHIYU 的 AI 客服顾问。\n"
            "• 选品与搭配：按场合、预算、身高体重推荐商品，核对尺码、库存和优惠券；\n"
            "• 订单与物流：查订单、物流节点和配送时效；\n"
            "• 售后：核对 7 天无理由退换资格，登记退货/换货/换货，质量问题转人工核验；\n"
            "• 人工协同：复杂问题转人工，工单会带上完整会话上下文。\n"
            "直接说出需求，例如「通勤衬衫」「我的订单到哪了」「大衣能退吗」。"
        )
    elif any(word in text for word in ["谢谢", "感谢", "辛苦", "好的"]):
        draft = "不客气，能帮到您就好。还有其他选衣、订单或售后问题，随时告诉我。"
    else:
        knowledge = _log_tool(
            log,
            "retrieve_knowledge",
            {"query": text + " 服务政策 品牌 服务", "top_k": 3},
            customer_id,
        )
        citations = knowledge.get("result", {}).get("citations", [])
        if citations:
            doc = rag.get_doc(citations[0]["doc_id"]) or {}
            content = " ".join(
                line.strip() for line in str(doc.get("content", "")).splitlines()[1:] if line.strip()
            )
            draft = (
                f"您好，{name}。关于您的问题，我查到「{doc.get('title', citations[0].get('title', ''))}」的相关说明：\n"
                f"{truncate(content, 360)}\n\n如果您是想选商品、查订单或办理售后，也可以直接告诉我。"
            )
        else:
            draft = (
                f"您好，{name}，我是织语 ZHIYU 的 AI 客服顾问。\n"
                "您可以直接告诉我商品需求（品类、场合、预算、颜色），或者订单/售后问题。\n"
                "例如：「推荐一条通勤衬衫」「我的订单到哪了」「大衣袖口抽丝能换吗」。"
            )

    draft = _polish(AGENTS["general"], text, draft, citations, log)
    meta = _meta("通用服务 Agent", "general", log, citations)
    return {
        "reply": draft,
        "agent": AGENTS["general"],
        "tool_calls": log,
        "citations": citations,
        "meta": meta,
    }


def faq_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    customer_id = state.get("customer_id") or ""
    log: list[dict] = []
    citations: list[dict] = []
    draft = ""

    if any(word in text for word in ["优惠券", "优惠", "满减", "券", "折扣"]):
        coupon_trace = _log_tool(log, "lookup_coupon", {"query": text}, customer_id)
        coupons = coupon_trace.get("result", {}).get("coupons", [])
        lines = ["目前可用的优惠券："]
        lines.extend(f"• {item['title']}：{item['rule']}（{item['code']}）" for item in coupons)
        lines.append("每笔订单限用一张，退货时按实际支付金额退款；是否可用以结算页为准。")
        draft = "\n".join(lines)
        knowledge = _log_tool(
            log, "retrieve_knowledge", {"query": "优惠券 满减 使用规则 新客 会员", "top_k": 2}, customer_id
        )
        citations = knowledge.get("result", {}).get("citations", [])
    else:
        knowledge = _log_tool(
            log, "retrieve_knowledge", {"query": text + " 服务政策", "top_k": 3}, customer_id
        )
        citations = knowledge.get("result", {}).get("citations", [])
        if citations:
            doc = rag.get_doc(citations[0]["doc_id"]) or {}
            content = " ".join(
                line.strip() for line in str(doc.get("content", "")).splitlines()[1:] if line.strip()
            )
            draft = (
                f"关于「{doc.get('title', citations[0].get('title', ''))}」，目前的服务说明是：\n"
                f"{truncate(content, 380)}\n\n如果需要结合具体订单处理，请告诉我订单号或商品名。"
            )
        else:
            draft = "这个问题我暂时没有在知识库中找到明确规则。我可以帮您转接人工专员确认，回复「转人工」即可。"

    draft = _polish(AGENTS["faq"], text, draft, citations, log)
    meta = _meta("知识服务 Agent", "faq", log, citations)
    return {
        "reply": draft,
        "agent": AGENTS["faq"],
        "tool_calls": log,
        "citations": citations,
        "meta": meta,
    }


def human_agent(state: ChatState) -> dict:
    text = state.get("user_input") or ""
    history = state.get("history") or []
    customer_id = state.get("customer_id") or ""
    session_id = state["session_id"]
    log: list[dict] = []
    citations: list[dict] = []
    ticket: dict = {}
    handoff_created = False

    # Already in a human-owned conversation: never create a duplicate ticket.
    existing = query_one(
        "SELECT id, ticket_no FROM tickets WHERE session_id = ? AND status IN ('pending','processing') ORDER BY id DESC LIMIT 1",
        (session_id,),
    )
    if existing:
        from . import tickets as ticket_module

        ticket = ticket_module.get_ticket(ticket_id=existing["id"]) or {}
        draft = (
            f"这通会话已经转接人工专员，工单号 {existing['ticket_no']}，当前状态为「{ticket.get('status', '处理中')}」。"
            "人工专员会继续查看您的消息，您无需重复描述；补充信息可以直接发在这里。"
        )
    else:
        recent = " | ".join(_prior_buyers(history, 4))
        reason = truncate((recent + " | " if recent else "") + text, 500)
        priority = "普通"
        subject = "人工客服请求：" + truncate(text.replace("\n", " "), 28)
        if any(word in text for word in ["投诉", "举报", "12315", "维权"]):
            priority = "紧急"
            subject = "客户投诉升级：" + truncate(text.replace("\n", " "), 24)
        elif any(word in text for word in QUALITY_WORDS + ["退货", "换货", "售后", "退款", "退换"]):
            priority = "高"
            subject = "售后人工咨询：" + truncate(text.replace("\n", " "), 24)

        order_number = find_order_number(text) or _last_order_number(history)
        if not order_number:
            # A quick lookup is only used to attach context; failure is non-fatal.
            roster = _log_tool(log, "list_orders", {}, customer_id)
            orders = roster.get("result", {}).get("orders") or []
            if len(orders) == 1:
                order_number = orders[0]["order_number"]
        if order_number:
            verify = _log_tool(log, "get_order", {"order_number": order_number}, customer_id)
            if not verify.get("result", {}).get("ok"):
                order_number = None
            else:
                subject = f"{subject} · {order_number}"

        ticket_trace = _log_tool(
            log,
            "create_ticket",
            {
                "session_id": session_id,
                "subject": subject,
                "reason": reason,
                "order_number": order_number or None,
                "priority": priority,
            },
            customer_id,
        )
        ticket_result = ticket_trace.get("result") or {}
        if ticket_result.get("ok"):
            ticket = ticket_result.get("ticket") or {}
            handoff_created = bool(ticket_result.get("created"))
            lead = (
                "非常抱歉给您带来不好的体验，已为您优先转接人工专员"
                if priority == "紧急"
                else "收到，已为您转接人工专员"
            )
            draft = (
                f"{lead}，工单号 {ticket.get('ticket_no', '')}（优先级：{priority}）。\n"
                "您的会话记录已一并转交，无需重复描述问题。\n"
                "人工服务时间为 9:00-22:00，请您稍候，专员接入后会继续跟进。"
            )
        else:
            draft = "人工工单暂时没有创建成功，请稍后再试；您也可以继续在这里描述问题，我先帮您记录。"

    draft = _polish(AGENTS["human"], text, draft, citations, log)
    meta = _meta(
        "人工协同 Agent",
        "human",
        log,
        citations,
        handoff=True,
        handoff_created=handoff_created,
        ticket=ticket,
    )
    return {
        "reply": draft,
        "agent": AGENTS["human"],
        "tool_calls": log,
        "citations": citations,
        "ticket": ticket,
        "handoff": True,
        "handoff_created": handoff_created,
        "meta": meta,
    }


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------
def build_graph():
    graph = StateGraph(ChatState)
    graph.add_node("router", router_node)
    graph.add_node("product", product_agent)
    graph.add_node("order", order_agent)
    graph.add_node("aftersales", aftersales_agent)
    graph.add_node("faq", faq_agent)
    graph.add_node("general", general_agent)
    graph.add_node("human", human_agent)
    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router",
        lambda state: state.get("intent", "general"),
        {
            "product": "product",
            "order": "order",
            "aftersales": "aftersales",
            "faq": "faq",
            "general": "general",
            "human": "human",
        },
    )
    for node in ("product", "order", "aftersales", "faq", "general", "human"):
        graph.add_edge(node, END)
    return graph.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_agent(
    session_id: str,
    customer_id: str,
    user_input: str,
    history: list[dict] | None = None,
    profile: dict | None = None,
) -> dict:
    state: ChatState = {
        "session_id": session_id,
        "customer_id": customer_id,
        "user_input": user_input,
        "history": history or [],
        "profile": profile or {},
        "tool_calls": [],
        "citations": [],
    }
    result = get_graph().invoke(state)
    return dict(result)
