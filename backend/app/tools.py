from __future__ import annotations

import time
from typing import Any, Callable

from . import catalog, orders, rag, tickets
from .utils import truncate

# Tool schemas are kept alongside the Python registry so the same capabilities can
# later be exposed to a function-calling model without duplicating definitions.
TOOL_SCHEMAS: list[dict] = [
    {
        "name": "search_products",
        "description": "按关键词、品类和预算检索商品",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string"},
                "max_price": {"type": "number"},
                "top_k": {"type": "integer", "default": 3},
            },
        },
    },
    {
        "name": "check_stock",
        "description": "查询某商品在颜色/尺码下的库存",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string"},
                "color": {"type": "string"},
                "size": {"type": "string"},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "size_recommendation",
        "description": "根据身高体重与穿着偏好推荐尺码",
        "parameters": {
            "type": "object",
            "properties": {
                "height": {"type": "number"},
                "weight": {"type": "number"},
                "fit": {"type": "string"},
                "usual_size": {"type": "string"},
                "product_id": {"type": "string"},
            },
            "required": ["height", "weight"],
        },
    },
    {
        "name": "recommend_outfit",
        "description": "按场合和预算给出整套搭配",
        "parameters": {
            "type": "object",
            "properties": {"occasion": {"type": "string"}, "budget": {"type": "number"}},
        },
    },
    {
        "name": "list_orders",
        "description": "列出当前客户的订单",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "track_logistics",
        "description": "查询订单物流节点",
        "parameters": {
            "type": "object",
            "properties": {"order_number": {"type": "string"}},
            "required": ["order_number"],
        },
    },
    {
        "name": "check_return_policy",
        "description": "核对订单是否满足 7 天无理由/质量问题退换条件",
        "parameters": {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "reason": {"type": "string"},
                "requested_type": {"type": "string"},
            },
            "required": ["order_number"],
        },
    },
    {
        "name": "create_return",
        "description": "创建退换货售后单",
        "parameters": {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "reason": {"type": "string"},
                "requested_type": {"type": "string"},
            },
            "required": ["order_number", "reason"],
        },
    },
    {
        "name": "get_return_status",
        "description": "查询订单最新售后单状态",
        "parameters": {
            "type": "object",
            "properties": {"order_number": {"type": "string"}},
            "required": ["order_number"],
        },
    },
    {
        "name": "lookup_coupon",
        "description": "查询可用优惠券",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
    },
    {
        "name": "retrieve_knowledge",
        "description": "从商品与服务政策知识库检索依据（RAG）",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "top_k": {"type": "integer", "default": 3}},
            "required": ["query"],
        },
    },
    {
        "name": "create_ticket",
        "description": "创建人工协同工单并携带会话上下文",
        "parameters": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "subject": {"type": "string"},
                "reason": {"type": "string"},
                "order_number": {"type": "string"},
                "priority": {"type": "string"},
            },
            "required": ["session_id", "subject"],
        },
    },
]


def _dispatch(name: str, args: dict, customer_id: str | None) -> dict:
    if name == "search_products":
        return catalog.search_products(
            query=args.get("query", ""),
            category=args.get("category"),
            max_price=args.get("max_price"),
            top_k=int(args.get("top_k", 3)),
        )
    if name == "get_product":
        product = catalog.get_product(args["product_id"])
        return {"ok": bool(product), "product": product, "summary": product["name"] if product else "未找到商品"}
    if name == "check_stock":
        return catalog.check_stock(args["product_id"], args.get("color"), args.get("size"))
    if name == "size_recommendation":
        return catalog.size_recommendation(
            height=args.get("height"),
            weight=args.get("weight"),
            fit=args.get("fit", "常规"),
            usual_size=args.get("usual_size"),
            product_id=args.get("product_id"),
        )
    if name == "recommend_outfit":
        return catalog.recommend_outfit(args.get("occasion", ""), args.get("budget"))
    if name == "list_orders":
        return orders.list_orders(customer_id or "")
    if name == "get_order":
        return orders.get_order(args["order_number"], customer_id or "")
    if name == "track_logistics":
        return orders.track_logistics(args["order_number"], customer_id or "")
    if name == "check_return_policy":
        return orders.check_return_policy(
            args["order_number"],
            customer_id or "",
            args.get("reason", ""),
            args.get("requested_type", "退货退款"),
        )
    if name == "create_return":
        return orders.create_return(
            args["order_number"],
            customer_id or "",
            args.get("reason", "不喜欢"),
            args.get("requested_type"),
        )
    if name == "get_return_status":
        return orders.get_return_status(args["order_number"], customer_id)
    if name == "lookup_coupon":
        return orders.lookup_coupon(args.get("query", ""))
    if name == "retrieve_knowledge":
        return rag.retrieve(args.get("query", ""), top_k=int(args.get("top_k", 3)))
    if name == "create_ticket":
        return tickets.create_ticket(
            session_id=args["session_id"],
            customer_id=customer_id or "",
            subject=args["subject"],
            reason=args.get("reason", ""),
            order_number=args.get("order_number"),
            priority=args.get("priority", "普通"),
        )
    raise ValueError(f"未知工具: {name}")


def call_tool(
    name: str,
    args: dict | None = None,
    customer_id: str | None = None,
    *,
    include_result: bool = True,
) -> dict:
    args = args or {}
    started = time.perf_counter()
    try:
        result = _dispatch(name, args, customer_id)
        ok = bool(result.get("ok", True)) if isinstance(result, dict) else True
        summary = result.get("summary") if isinstance(result, dict) else ""
        trace = {
            "name": name,
            "arguments": args,
            "ok": ok,
            "summary": truncate(str(summary or ""), 140),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }
        if include_result:
            trace["result"] = result
        return trace
    except Exception as exc:  # defensive: a tool failure must not crash the graph
        return {
            "name": name,
            "arguments": args,
            "ok": False,
            "summary": f"工具执行失败：{exc}",
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "result": {"ok": False, "error": str(exc)},
        }


def public_tools() -> dict[str, Callable[..., dict]]:
    return {
        name: (lambda _name=name, **kwargs: call_tool(_name, kwargs))
        for name in [
            "search_products",
            "check_stock",
            "size_recommendation",
            "recommend_outfit",
            "list_orders",
            "track_logistics",
            "check_return_policy",
            "create_return",
            "get_return_status",
            "lookup_coupon",
            "retrieve_knowledge",
            "create_ticket",
        ]
    }
