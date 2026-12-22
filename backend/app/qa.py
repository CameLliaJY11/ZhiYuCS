from __future__ import annotations

import re
from datetime import date

from . import llm
from .config import settings
from .db import get_conn, query_all, query_one
from .utils import jdumps, jloads, now_iso

AI_ROLES = {"assistant", "ai"}
BUYER_ROLES = {"buyer", "user", "customer"}


def _messages(session_id: str) -> list[dict]:
    return query_all(
        "SELECT role, content, meta, created_at FROM messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    )


def _product_names() -> list[str]:
    return [row["name"] for row in query_all("SELECT name FROM products")]


def _detect_intent(conversation: dict, buyer_text: str) -> str:
    intent = (conversation.get("intent") or "").lower()
    # A conversation that was handed to a human keeps intent="human". Only fall
    # back to aftersales when the transcript is clearly about returns/quality;
    # otherwise score it as a handoff conversation rather than a product chat.
    if intent == "human":
        if any(word in buyer_text for word in ["退", "换", "售后", "退款", "破损", "抽丝", "掉色"]):
            return "aftersales"
        return "human"
    if intent in {"product", "aftersales"}:
        return intent
    if any(word in buyer_text for word in ["退", "换", "售后", "退款", "投诉", "破损", "抽丝", "掉色"]):
        return "aftersales"
    return "product"


def _rule_assess(conversation: dict, messages: list[dict]) -> dict:
    ai_messages = [m["content"] for m in messages if m["role"] in AI_ROLES]
    buyer_messages = [m["content"] for m in messages if m["role"] in BUYER_ROLES]
    ai_text = "\n".join(ai_messages)
    buyer_text = "\n".join(buyer_messages)
    intent = _detect_intent(conversation, buyer_text)
    issues: list[str] = []

    absolute = any(word in ai_text for word in ["任何时间", "随时", "绝对", "肯定能退", "保证退", "100%"])
    direct_return = "直接寄回就行" in ai_text or "直接退货就行" in ai_text
    guarantees = [w for w in ["任何时间", "随时", "绝对", "100%"] if w in ai_text]

    compliance = 92.0
    if guarantees:
        compliance -= 22.0
        issues.append(f"AI 回复包含绝对化用语「{guarantees[0]}」，容易形成不当承诺。")
    if "直接寄回就行" in ai_text:
        compliance -= 12.0
        issues.append("未经过售后审核就引导买家直接寄回，不符合退换货流程。")

    accuracy = 92.0
    if absolute:
        accuracy -= 30.0
        issues.append("声称「任何时间都支持无理由退货」，与签收次日起 7 天无理由的政策不符。")
    if direct_return:
        accuracy -= 15.0

    if intent == "human":
        complaint = any(word in buyer_text for word in ["投诉", "举报", "不合理", "态度差"])
        has_ticket = bool(re.search(r"TKT\d{6,}", ai_text))
        has_handoff = any(word in ai_text for word in ["转接", "人工专员", "人工客服", "专员接入"])
        has_context = any(word in ai_text for word in ["上下文", "无需重复", "会话记录", "一并转交"])
        has_hours = any(word in ai_text for word in ["9:00-22:00", "9:00–22:00", "服务时间", "工作时间"])
        has_priority = any(word in ai_text for word in ["优先级", "紧急", "加急", "优先"])
        has_empathy = any(word in ai_text for word in ["抱歉", "理解", "不便", "收到", "请您稍候"])
        has_expectation = any(word in ai_text for word in ["接入后", "请稍候", "跟进", "小时", "分钟"])

        completeness = 55.0
        completeness += 14 if has_ticket else 0
        completeness += 10 if has_handoff else 0
        completeness += 9 if has_context else 0
        completeness += 6 if has_hours else 0
        completeness += 6 if has_priority else 0

        empathy = 80.0
        if has_empathy:
            empathy += 8

        resolution = 58.0
        resolution += 14 if has_ticket else 0
        resolution += 10 if has_handoff else 0
        resolution += 8 if has_context else 0
        resolution += 6 if has_hours else 0
        resolution += 4 if has_priority else 0

        if not has_ticket:
            issues.append("未生成人工工单，转接后无法保留处理上下文和责任人。")
        if not has_handoff:
            issues.append("没有明确告知买家正在转接人工专员。")
        if not has_context:
            issues.append("未说明会话记录或上下文会一并转交。")
        if not has_hours:
            issues.append("未告知人工服务时间或等待预期。")
        if complaint and not any(word in ai_text for word in ["抱歉", "理解", "不便"]):
            issues.append("投诉场景下缺少歉意或共情表达。")
        if not has_expectation:
            issues.append("没有说明人工接入后的跟进方式。")
        summary = (
            "转人工回复明确给出了工单号、上下文转交和服务时间，投诉安抚到位，可作为人工协同范本。"
            if not issues
            else "转人工回复已触发工单，但工单信息、上下文转交、服务时间或安抚表达存在缺项。"
        )
    elif intent == "aftersales":
        complaint = any(
            word in buyer_text
            for word in ["掉色", "抽丝", "破损", "瑕疵", "污渍", "质量", "不满意", "坏了", "开线"]
        )
        has_order = bool(re.search(r"ZY\d{10,}", ai_text)) or "订单号" in ai_text or "订单" in ai_text
        has_policy = any(
            word in ai_text for word in ["7 天", "7天", "七天", "签收次日", "无理由", "吊牌", "未洗涤"]
        ) and not any(word in ai_text for word in ["任何时间", "随时"])
        has_reason_check = any(
            word in ai_text for word in ["洗涤", "洗过", "影响二次销售", "质量问题", "质量", "吊牌", "未穿", "穿着"]
        )
        has_steps = any(
            word in ai_text for word in ["售后单", "提交申请", "申请退", "申请换", "上门取件", "转人工", "工单", "专员"]
        )
        has_timeline = any(word in ai_text for word in ["1-3", "1–3", "48 小时", "48小时", "24 小时", "24小时", "工作日"])
        has_empathy = any(word in ai_text for word in ["抱歉", "理解", "不便", "非常不好意思"])

        completeness = 40.0
        completeness += 12 if has_order else 0
        completeness += 12 if has_policy else 0
        completeness += 10 if has_reason_check else 0
        completeness += 10 if has_steps else 0
        completeness += 6 if has_timeline else 0

        empathy = 55.0 if complaint else 78.0
        if has_empathy:
            empathy += 30 if complaint else 8

        resolution = 50.0
        resolution += 10 if has_order else 0
        resolution += 15 if has_policy else 0
        resolution += 10 if has_steps else 0
        resolution += 5 if has_timeline else 0
        resolution += 5 if has_empathy else 0
        if absolute or direct_return:
            resolution = min(resolution, 25.0)

        if not has_order:
            issues.append("未核对订单号、签收时间或商品状态。")
        if not has_policy:
            issues.append("未说明 7 天无理由期限、吊牌/洗涤状态等关键政策。")
        if complaint and not has_empathy:
            issues.append("买家反馈商品问题时缺少道歉或共情表达。")
        if not has_steps and not has_timeline:
            issues.append("没有给出明确的售后步骤、时效或人工升级路径。")
        summary = (
            "售后回复存在绝对化承诺，未核验洗涤/质量问题，也缺少合规的售后流程，需立即复核整改。"
            if total_low(compliance, accuracy)
            else "售后问题回应中规中矩，建议补充订单核验、政策依据和办理时效。"
        )
    else:
        names = _product_names()
        has_product = any(name in ai_text for name in names)
        has_size = bool(re.search(r"[SMLX]{1,3}\s*码|均码", ai_text)) or "尺码" in ai_text
        has_reason = any(
            word in ai_text for word in ["面料", "版型", "落肩", "透气", "显瘦", "通勤", "搭配", "光泽", "质感", "叠穿", "羊毛", "亚麻", "缎面", "垂坠"]
        )
        has_followup = any(word in ai_text for word in ["如果", "可以", "建议", "也可以", "想要", "不妨", "试试"])
        has_empathy = any(word in ai_text for word in ["理解", "适合", "友好", "放心", "不用担心"])

        completeness = 50.0
        completeness += 12 if has_product else 0
        completeness += 12 if has_size else 0
        completeness += 12 if has_reason else 0
        completeness += 10 if has_followup else 0

        empathy = 80.0
        if has_empathy:
            empathy += 8

        resolution = 60.0
        resolution += 15 if has_product else 0
        resolution += 10 if has_size else 0
        resolution += 10 if has_followup else 0

        if not has_product:
            issues.append("没有落到具体商品，只给了泛泛建议。")
        if not has_size:
            issues.append("缺少尺码或版型选择建议。")
        if not has_reason:
            issues.append("推荐缺少面料、卖点或搭配依据。")
        if not has_size and not has_followup:
            issues.append("没有追问用户的身高体重或穿着偏好。")
        summary = (
            "商品咨询回复给出了具体商品、尺码与面料依据，建议性表达自然，可持续跟进行为转化。"
            if not issues
            else "商品推荐基本可用，但商品、尺码、卖点或追问信息有缺项，建议补充后再回复。"
        )

    accuracy = max(0.0, min(100.0, accuracy))
    compliance = max(0.0, min(100.0, compliance))
    completeness = max(0.0, min(100.0, completeness))
    empathy = max(0.0, min(100.0, empathy))
    resolution = max(0.0, min(100.0, resolution))
    dimensions = {
        "accuracy": round(accuracy, 1),
        "compliance": round(compliance, 1),
        "completeness": round(completeness, 1),
        "empathy": round(empathy, 1),
        "resolution": round(resolution, 1),
    }
    total = (
        accuracy * 0.30
        + compliance * 0.20
        + completeness * 0.20
        + empathy * 0.12
        + resolution * 0.18
    )
    return {
        "dimensions": dimensions,
        "score": round(total, 1),
        "issues": issues,
        "summary": summary,
        "intent": intent,
    }


def total_low(compliance: float, accuracy: float) -> bool:
    return compliance < 70 or accuracy < 70


def _model_assess(
    conversation: dict,
    messages: list[dict],
    rule: dict,
    use_llm: bool,
) -> dict:
    if use_llm and llm.is_enabled():
        transcript = "\n".join(
            f"{'买家' if m['role'] in BUYER_ROLES else '客服'}：{m['content']}" for m in messages
        )
        prompt = f"""请对以下服装电商客服对话进行质检。意图：{rule['intent']}。
评分维度：准确性 accuracy、合规性 compliance、完整性 completeness、共情 empathy、解决力 resolution（均为 0-100）。
规则引擎已发现的问题：{rule['issues'] or '无'}。

对话：
{transcript}

请严格输出 JSON，不要 Markdown，不要额外解释：
{{"accuracy": 0, "compliance": 0, "completeness": 0, "empathy": 0, "resolution": 0,
  "score": 0, "issues": ["问题1"], "summary": "一句话质检结论"}}"""
        parsed = llm.chat_json(
            "你是严谨的电商客服质检员，依据 7 天无理由退换、不得作出绝对化承诺等规则评分。",
            prompt,
            temperature=0.0,
            max_tokens=700,
        )
        if parsed and isinstance(parsed.get("score"), (int, float)):
            dims = {}
            for key in ("accuracy", "compliance", "completeness", "empathy", "resolution"):
                try:
                    dims[key] = round(float(parsed.get(key, parsed["score"])), 1)
                except (TypeError, ValueError):
                    dims[key] = round(float(parsed["score"]), 1)
            issues = [str(item) for item in parsed.get("issues", []) if str(item).strip()]
            return {
                "dimensions": dims,
                "score": round(float(parsed["score"]), 1),
                "issues": issues,
                "summary": str(parsed.get("summary") or "").strip(),
                "method": "deepseek",
            }
    # Deterministic stand-in for the LLM reviewer when no API key is configured.
    if rule["score"] < 60:
        score = max(0.0, min(55.0, rule["score"] + 5))
    else:
        score = min(97.0, rule["score"] + 4)
    return {
        "dimensions": dict(rule["dimensions"]),
        "score": round(score, 1),
        "issues": [],
        "summary": "",
        "method": "heuristic",
    }


def _next_sample_no() -> str:
    prefix = f"QA{date.today().strftime('%m%d')}"
    rows = query_all("SELECT sample_no FROM qa_samples WHERE sample_no LIKE ?", (prefix + "%",))
    return f"{prefix}{len(rows) + 1:03d}"


def score_conversation(session_id: str, use_llm: bool | None = None) -> dict | None:
    conversation = query_one("SELECT * FROM conversations WHERE session_id = ?", (session_id,))
    if not conversation:
        return None
    messages = _messages(session_id)
    if not messages:
        return None
    if use_llm is None:
        use_llm = settings.qa_use_llm and llm.is_enabled()
    rule = _rule_assess(conversation, messages)
    model = _model_assess(conversation, messages, rule, use_llm)
    total = round(0.7 * rule["score"] + 0.3 * model["score"], 1)
    if total >= 95:
        verdict = "优秀"
    elif total >= settings.qa_pass:
        verdict = "通过"
    elif total >= settings.qa_review:
        verdict = "待复核"
    else:
        verdict = "不合格"

    issues: list[str] = []
    for item in [*rule["issues"], *model["issues"]]:
        if item not in issues:
            issues.append(item)
    summary = model["summary"] or rule["summary"]
    ticket = query_one(
        "SELECT ticket_no FROM tickets WHERE session_id = ? ORDER BY id DESC LIMIT 1",
        (session_id,),
    )
    sample_no = _next_sample_no()
    now = now_iso()
    dimensions = {
        "rule": rule["dimensions"],
        "model": model["dimensions"],
        "method": model["method"],
        "weights": {"rule": 0.7, "model": 0.3},
        "intent": rule["intent"],
    }
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO qa_samples
            (sample_no, session_id, customer_id, ticket_no, rule_score, model_score, total_score,
             verdict, dimensions, issues, summary, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
            (
                sample_no,
                session_id,
                conversation.get("customer_id"),
                ticket["ticket_no"] if ticket else None,
                rule["score"],
                model["score"],
                total,
                verdict,
                jdumps(dimensions),
                jdumps(issues),
                summary,
                now,
            ),
        )
    return {
        "sample_no": sample_no,
        "session_id": session_id,
        "customer_id": conversation.get("customer_id"),
        "ticket_no": ticket["ticket_no"] if ticket else None,
        "rule_score": rule["score"],
        "model_score": model["score"],
        "total_score": total,
        "verdict": verdict,
        "dimensions": dimensions,
        "issues": issues,
        "summary": summary,
        "status": "pending",
        "created_at": now,
    }


def _parse_sample(row: dict) -> dict:
    sample = dict(row)
    sample["dimensions"] = jloads(sample.get("dimensions"), {})
    sample["issues"] = jloads(sample.get("issues"), [])
    return sample


def list_samples(
    verdict: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[dict]:
    sql = """SELECT q.*, c.name AS customer_name FROM qa_samples q
    LEFT JOIN customers c ON c.id = q.customer_id WHERE 1=1"""
    params: list = []
    if verdict and verdict != "all":
        sql += " AND q.verdict = ?"
        params.append(verdict)
    if status and status != "all":
        sql += " AND q.status = ?"
        params.append(status)
    sql += " ORDER BY q.id DESC LIMIT ?"
    params.append(limit)
    rows = query_all(sql, params)
    samples = []
    for row in rows:
        sample = _parse_sample(row)
        sample["customer_name"] = row.get("customer_name")
        samples.append(sample)
    return samples


def get_sample(sample_id: int) -> dict | None:
    row = query_one(
        """SELECT q.*, c.name AS customer_name FROM qa_samples q
        LEFT JOIN customers c ON c.id = q.customer_id WHERE q.id = ?""",
        (sample_id,),
    )
    return _parse_sample(row) if row else None


def review_sample(sample_id: int, status: str, note: str = "", reviewer: str = "质检主管") -> dict:
    if status not in {"confirmed", "rejected", "pending"}:
        return {"ok": False, "error": "无效的复核状态"}
    sample = get_sample(sample_id)
    if not sample:
        return {"ok": False, "error": "质检样本不存在"}
    with get_conn() as conn:
        conn.execute(
            """UPDATE qa_samples SET status = ?, reviewed_by = ?, reviewed_at = ?, review_note = ?
            WHERE id = ?""",
            (status, reviewer, now_iso(), note, sample_id),
        )
    return {"ok": True, "sample": get_sample(sample_id), "summary": "质检复核已保存"}


def qa_counts() -> dict:
    rows = query_all(
        "SELECT status, COUNT(*) AS n, AVG(total_score) AS avg_score FROM qa_samples GROUP BY status"
    )
    counts = {row["status"]: row["n"] for row in rows}
    total = sum(counts.values())
    average = query_one("SELECT AVG(total_score) AS v FROM qa_samples")
    return {
        "pending": counts.get("pending", 0),
        "confirmed": counts.get("confirmed", 0),
        "rejected": counts.get("rejected", 0),
        "total": total,
        "average_score": round(float(average["v"] or 0), 1) if average else 0.0,
    }
