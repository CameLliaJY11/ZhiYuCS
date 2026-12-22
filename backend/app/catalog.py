from __future__ import annotations

import re
from typing import Any

from .db import query_all, query_one
from .utils import jloads


FIELD_WEIGHTS = {
    "name": 6.0,
    "subtitle": 2.0,
    "category": 2.0,
    "tag": 2.0,
    "selling_points": 2.5,
    "description": 1.2,
    "fabric": 1.0,
    "colors": 1.0,
}

STOP_TOKENS = {
    "的", "了", "吗", "呢", "我", "你", "请问", "怎么", "如何", "可以", "一下", "这个", "这件", "有没有",
    "想", "要", "找", "帮", "推荐", "什么", "适合", "比较", "一点", "需要", "请问一下", "你们", "还有",
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", (text or "").lower())


def _tokens(text: str) -> list[str]:
    text = _normalize(text)
    if not text:
        return []
    tokens: list[str] = []
    for ascii_word in re.findall(r"[a-z0-9]+", text):
        tokens.append(ascii_word)
    for chunk in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(chunk) == 1:
            tokens.append(chunk)
        else:
            tokens.extend(chunk[i : i + 2] for i in range(len(chunk) - 1))
            tokens.append(chunk)
        tokens.extend(list(chunk))
    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        if token and token not in STOP_TOKENS and token not in seen:
            seen.add(token)
            result.append(token)
    return result


def parse_product(row: dict | None) -> dict | None:
    if not row:
        return None
    product = dict(row)
    for key, fallback in [
        ("colors", []),
        ("sizes", []),
        ("stock", {}),
        ("selling_points", []),
    ]:
        product[key] = jloads(product.get(key), fallback)
    product["is_new"] = bool(product.get("is_new"))
    product["stock_total"] = sum(
        int(qty) for sizes in product["stock"].values() for qty in sizes.values()
    )
    product["in_stock"] = product["stock_total"] > 0
    return product


def list_products(category: str | None = None, query_text: str | None = None) -> list[dict]:
    if query_text:
        return search_products(query_text, category=category, top_k=20)["products"]
    rows = query_all("SELECT * FROM products ORDER BY is_new DESC, rating DESC, reviews DESC")
    products = [parse_product(r) for r in rows]
    if category:
        products = [p for p in products if p["category"] == category or category in p.get("tag", "")]
    return products


def get_product(product_id: str) -> dict | None:
    return parse_product(query_one("SELECT * FROM products WHERE id = ?", (product_id,)))


def _field_text(product: dict, field: str) -> str:
    value = product.get(field)
    if isinstance(value, list):
        return _normalize(" ".join(str(v) for v in value))
    return _normalize(str(value or ""))


def search_products(
    query: str = "",
    category: str | None = None,
    max_price: float | None = None,
    top_k: int = 3,
) -> dict:
    """Keyword + field-weighted product retrieval over the local catalogue.

    This intentionally stays small, deterministic and dependency-free. Product
    descriptions live in the same database; the knowledge retriever complements
    this with policy/FAQ hybrid search.
    """
    rows = query_all("SELECT * FROM products ORDER BY is_new DESC, rating DESC, reviews DESC")
    products = [parse_product(r) for r in rows]
    if category:
        products = [
            p
            for p in products
            if category in (p["category"], p.get("tag", "")) or category in p["name"] or category in p["subtitle"]
        ]
    if max_price is not None:
        products = [p for p in products if p["price"] <= max_price]

    q = _normalize(query)
    tokens = _tokens(query)
    generic = not tokens or any(word in q for word in ["推荐", "有什么", "精选", "热销", "新品"])

    scored: list[tuple[float, dict]] = []
    for p in products:
        score = 0.0
        if q:
            if _normalize(p["name"]) in q or (len(q) >= 2 and q in _normalize(p["name"])):
                score += 28.0
            for token in tokens:
                if len(token) < 1:
                    continue
                for field, weight in FIELD_WEIGHTS.items():
                    if token in _field_text(p, field):
                        score += weight
            # A full phrase hit in any descriptive field is a strong signal.
            if len(q) >= 2 and q in _normalize(
                " ".join(
                    [
                        p["name"],
                        p["subtitle"],
                        p["tag"],
                        p["category"],
                        " ".join(p["selling_points"]),
                        " ".join(p["colors"]),
                        p["description"],
                    ]
                )
            ):
                score += 9.0
        if generic:
            score += 1.0 + p["rating"] * 0.6 + min(p["reviews"], 400) / 400
        scored.append((score, p))

    if tokens and not generic:
        filtered = [(s, p) for s, p in scored if s > 0.5]
        if filtered:
            scored = filtered
    scored.sort(key=lambda item: (item[0], item[1]["rating"], item[1]["reviews"]), reverse=True)
    picked = [p for _, p in scored[: max(1, top_k)]]
    for p in picked:
        p["match_reason"] = p["selling_points"][0] if p["selling_points"] else p["subtitle"]

    summary = f"从 {len(products)} 款在售商品中召回 {len(picked)} 款"
    if q:
        summary += f"（与「{query}」相关）"
    return {"products": picked, "summary": summary, "total": len(picked)}


def check_stock(product_id: str, color: str | None = None, size: str | None = None) -> dict:
    product = get_product(product_id)
    if not product:
        return {"ok": False, "summary": "未找到商品", "error": f"商品 {product_id} 不存在"}
    stock: dict = product["stock"]
    if color and size:
        if color not in stock:
            return {
                "ok": False,
                "summary": "颜色无货",
                "error": f"「{color}」暂无该颜色，可选颜色：{'、'.join(stock.keys())}",
                "product": product,
            }
        if size not in stock[color]:
            return {
                "ok": True,
                "summary": "尺码无货",
                "in_stock": False,
                "quantity": 0,
                "product": product,
                "message": f"「{color}」{size} 码暂时无货，可选尺码：{'、'.join(stock[color].keys())}",
            }
        qty = int(stock[color].get(size, 0))
        return {
            "ok": True,
            "in_stock": qty > 0,
            "quantity": qty,
            "color": color,
            "size": size,
            "summary": f"{product['name']} {color} {size} 码库存 {qty} 件",
            "product": product,
        }
    if color and color in stock:
        sizes = stock[color]
        qty = sum(int(v) for v in sizes.values())
        return {
            "ok": True,
            "in_stock": qty > 0,
            "quantity": qty,
            "color": color,
            "summary": f"{product['name']} {color} 总库存 {qty} 件",
            "product": product,
            "by_size": sizes,
        }
    if size and not color:
        if size not in product.get("sizes", []):
            return {
                "ok": True,
                "in_stock": False,
                "quantity": 0,
                "size": size,
                "product": product,
                "message": f"该款没有 {size} 码，可选尺码：{'、'.join(product.get('sizes', []))}。",
            }
        by_color = {name: int(sizes.get(size, 0)) for name, sizes in stock.items()}
        qty = sum(by_color.values())
        if qty == 0:
            return {
                "ok": True,
                "in_stock": False,
                "quantity": 0,
                "size": size,
                "by_color": by_color,
                "product": product,
                "message": f"{product['name']} {size} 码暂时全部无货，可选尺码：{'、'.join(product.get('sizes', []))}。",
            }
        return {
            "ok": True,
            "in_stock": True,
            "quantity": qty,
            "size": size,
            "by_color": by_color,
            "summary": f"{product['name']} {size} 码总库存 {qty} 件（{'、'.join(f'{name} {n} 件' for name, n in by_color.items())}）",
            "product": product,
        }
    return {
        "ok": True,
        "in_stock": product["stock_total"] > 0,
        "quantity": product["stock_total"],
        "summary": f"{product['name']} 总库存 {product['stock_total']} 件",
        "product": product,
    }


def size_recommendation(
    height: float | int | None = None,
    weight: float | int | None = None,
    fit: str = "常规",
    usual_size: str | None = None,
    product_id: str | None = None,
) -> dict:
    product = get_product(product_id) if product_id else None
    if product and product["sizes"] == ["均码"]:
        return {
            "ok": True,
            "recommended_size": "均码",
            "summary": "该款为均码",
            "message": f"{product['name']} 为均码（披肩式版型），不挑身材，日常披搭即可。",
            "product": product,
        }
    if not height or not weight:
        return {
            "ok": False,
            "summary": "缺少身高体重",
            "error": "请告诉我身高、体重和平时常穿码，我才能给出更准确的尺码建议。",
            "product": product,
        }
    try:
        h = float(height)
        w = float(weight)
    except (TypeError, ValueError):
        return {"ok": False, "summary": "身高体重格式有误", "error": "请用数字告诉我身高（cm）和体重（kg）。"}

    # A compact, explainable size heuristic for this demo catalogue. It is
    # deliberately documented in docs/architecture.md rather than presented
    # as a black-box ML model.
    if h <= 158 or w <= 48:
        size = "S"
    elif h <= 166 and w <= 57:
        size = "M"
    elif h <= 172 and w <= 64:
        size = "L"
    else:
        size = "XL"
    if fit in {"宽松", "oversize", "Oversize", "落肩"}:
        try:
            order = ["XS", "S", "M", "L", "XL", "XXL"]
            size = order[min(order.index(size) + 1, len(order) - 1)]
        except ValueError:
            pass
    alternatives = ["S", "M", "L", "XL"]
    try:
        idx = alternatives.index(size)
        alternative = alternatives[idx + 1] if idx + 1 < len(alternatives) else None
    except ValueError:
        alternative = None

    message = (
        f"按身高 {int(h)}cm、体重 {int(w)}kg、{fit}穿着偏好，建议选 {size} 码。"
        f"如果您喜欢更宽松的效果，可以考虑{('大一码 ' + alternative) if alternative else '相近的大一码'}；"
        "这款按日常常穿码选择即可。"
    )
    if usual_size and usual_size.upper() != size:
        message += f"您平时穿 {usual_size.upper()}，若更信任常穿码，也可以优先参考常穿码。"
    if product:
        message = f"{product['name']}：" + message
    return {
        "ok": True,
        "recommended_size": size,
        "alternative": alternative,
        "summary": f"建议 {size} 码",
        "message": message,
        "product": product,
    }


def recommend_outfit(occasion: str = "", budget: float | None = None) -> dict:
    q = (occasion or "").lower()
    product_map = {p["id"]: p for p in list_products()}
    if any(word in q for word in ["礼服", "年会", "晚宴", "婚礼", "约会", "派对"]):
        plan = ["P1004", "P1002"]
        note = "缎面礼服裙负责主视觉，奶油杏钩花披肩可以在空调房或户外做轻外搭，整体不抢裙子的光泽。"
    elif any(word in q for word in ["冬", "冷", "保暖", "大衣", "过年"]):
        plan = ["P1005", "P1002", "P1003"]
        note = "双面呢大衣做外层，披肩叠穿中层，烟粉束脚裤降低正式感，适合通勤和周末。"
    elif any(word in q for word in ["度假", "海边", "周末", "拍照", "旅行"]):
        plan = ["P1002", "P1001", "P1003"]
        note = "奶油杏钩花披肩配海盐蓝衬衫，再用烟粉工装裤提亮，松弛又有层次。"
    else:
        plan = ["P1001", "P1003", "P1005"]
        note = "海盐蓝亚麻衬衫配烟粉束脚裤是清爽的通勤组合，降温时加一件焦糖驼大衣。"
    items = [product_map[i] for i in plan if i in product_map]
    if budget is not None:
        total = sum(p["price"] for p in items)
        if total > budget:
            # Keep the key piece and the most affordable layering piece.
            items = items[:1] + sorted(items[1:], key=lambda p: p["price"])[:1] if len(items) > 2 else items
    for item in items:
        item["match_reason"] = item["selling_points"][0]
    total = sum(p["price"] for p in items)
    return {
        "ok": True,
        "items": items,
        "summary": f"已搭配 {len(items)} 件，参考总价 ¥{total:.0f}",
        "message": note,
        "styling_note": note,
        "total_price": total,
    }


def get_product_stock_breakdown(product_id: str) -> list[dict]:
    product = get_product(product_id)
    if not product:
        return []
    result = []
    for color, sizes in product["stock"].items():
        for size, qty in sizes.items():
            result.append({"color": color, "size": size, "quantity": qty})
    return result
