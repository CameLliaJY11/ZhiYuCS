from __future__ import annotations

import math
import re
from collections import Counter

from .db import query_all
from .utils import jloads, truncate

STOP = {
    "的", "了", "吗", "呢", "我", "你", "你们", "请问", "怎么", "如何", "可以", "一下", "这个", "这件",
    "有没有", "想", "要", "找", "帮", "推荐", "什么", "适合", "比较", "一点", "需要", "还有", "是",
    "在", "和", "就", "都", "也", "吗", "呀", "啊", "吧", "那", "这", "能", "不能", "是否",
}


def tokenize(text: str) -> list[str]:
    text = re.sub(r"\s+", "", (text or "").lower())
    if not text:
        return []
    tokens: list[str] = []
    tokens.extend(re.findall(r"[a-z0-9]+", text))
    for chunk in re.findall(r"[\u4e00-\u9fff]+", text):
        tokens.extend(chunk[i : i + 2] for i in range(max(0, len(chunk) - 1)))
        tokens.extend(list(chunk))
    return [t for t in tokens if t and t not in STOP]


def _doc_text(doc: dict) -> str:
    tags = doc.get("tags") or []
    if isinstance(tags, str):
        tags = jloads(tags, [])
    return " ".join(
        [
            doc.get("title", ""),
            doc.get("category", "") or "",
            " ".join(str(t) for t in tags),
            doc.get("content", ""),
        ]
    )


def _load_docs() -> list[dict]:
    return query_all("SELECT * FROM knowledge_docs ORDER BY id")


def _snippet(doc: dict, query_tokens: list[str], limit: int = 150) -> str:
    lines = [line.strip() for line in (doc.get("content") or "").splitlines() if line.strip()]
    best = ""
    best_hits = -1
    for line in lines:
        normalized = line.lower()
        hits = sum(1 for token in query_tokens if token in normalized)
        if hits > best_hits:
            best_hits = hits
            best = line
    if not best:
        best = doc.get("content", "")
    return truncate(best, limit)


def retrieve(query: str, top_k: int = 4, category: str | None = None, min_score: float = 0.0) -> dict:
    """Dependency-free BM25 retrieval over the product and policy knowledge base."""
    docs = _load_docs()
    if category:
        docs = [d for d in docs if d.get("category") == category]
    query_tokens = tokenize(query)
    if not docs:
        return {"citations": [], "summary": "知识库为空"}
    tokenized = [tokenize(_doc_text(doc)) for doc in docs]
    df: Counter[str] = Counter()
    for tokens in tokenized:
        df.update(set(tokens))
    n_docs = len(docs)
    avg_len = sum(len(tokens) for tokens in tokenized) / n_docs or 1.0
    k1, b = 1.5, 0.75
    q_weights = Counter(query_tokens)
    results: list[tuple[float, dict]] = []
    for doc, tokens in zip(docs, tokenized):
        tf = Counter(tokens)
        score = 0.0
        dl = len(tokens)
        for token, q_weight in q_weights.items():
            f = tf.get(token, 0)
            if not f:
                continue
            idf = math.log(1 + (n_docs - df[token] + 0.5) / (df[token] + 0.5))
            score += q_weight * idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / avg_len))
        # Product/policy docs whose title directly hits the request should rank higher.
        normalized_title = (doc.get("title") or "").lower()
        normalized_query = (query or "").lower()
        if normalized_title and normalized_title in normalized_query:
            score += 4.0
        if str(doc.get("id", "")) in normalized_query:
            score += 8.0
        if score > 0:
            results.append((score, doc))
    results.sort(key=lambda item: item[0], reverse=True)
    picked = [item for item in results if item[0] > min_score][:top_k]
    citations = []
    for score, doc in picked:
        tags = doc.get("tags") or []
        if isinstance(tags, str):
            tags = jloads(tags, [])
        citations.append(
            {
                "doc_id": doc["id"],
                "title": doc["title"],
                "scope": doc.get("scope"),
                "category": doc.get("category"),
                "product_id": doc.get("product_id"),
                "tags": tags,
                "snippet": _snippet(doc, query_tokens),
                "score": round(float(score), 3),
            }
        )
    if citations:
        summary = f"从知识库检索到 {len(citations)} 条依据"
    else:
        summary = "知识库暂无直接匹配内容，建议使用通用服务规范并谨慎回答"
    return {"citations": citations, "summary": summary, "query": query}


def build_context(citations: list[dict]) -> str:
    blocks = []
    for i, citation in enumerate(citations, start=1):
        blocks.append(
            f"[{i}] {citation['doc_id']}《{citation['title']}》\n{citation.get('snippet', '')}"
        )
    return "\n\n".join(blocks)


def list_docs() -> list[dict]:
    rows = query_all("SELECT * FROM knowledge_docs ORDER BY scope, category, title")
    for row in rows:
        row["tags"] = jloads(row.get("tags"), [])
    return rows


def get_doc(doc_id: str) -> dict | None:
    row = query_all("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))
    if not row:
        return None
    doc = row[0]
    doc["tags"] = jloads(doc.get("tags"), [])
    return doc
