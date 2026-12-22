from __future__ import annotations

import json
import logging
import re

import httpx

from .config import settings

logger = logging.getLogger("zhiyu.llm")


def is_enabled() -> bool:
    return bool(settings.llm_enabled and settings.api_key)


def chat(
    messages: list[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int = 700,
    timeout: float = 45.0,
) -> str | None:
    """OpenAI-compatible chat completion. Returns None when offline/failed."""
    if not is_enabled():
        return None
    url = settings.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {settings.api_key}",
        "Content-Type": "application/json",
    }
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:  # pragma: no cover - depends on external service
        logger.warning("LLM request failed: %s", exc)
        return None


def _parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except ValueError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except ValueError:
                return None
    return None


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.1,
    max_tokens: int = 900,
    timeout: float = 60.0,
) -> dict | None:
    if not is_enabled():
        return None
    text = chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )
    return _parse_json(text)
