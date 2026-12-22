"""Application configuration.

Only the Python standard library is used here so the settings can be imported
from tests, CLI scripts and the runtime with zero optional dependencies.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
_TENANT_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader (KEY=VALUE, optional quotes and comments)."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        # A real process environment always wins over a file value.
        os.environ.setdefault(key, value)


_load_dotenv(PROJECT_DIR / ".env")
_load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    app_name: str = "织语 · 服装智能电商客服平台"
    brand_name: str = "织语 ZHIYU"
    version: str = "1.0.0"
    model_name: str = os.getenv("MODEL_NAME", "deepseek-chat")
    base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    llm_enabled: bool = field(
        default_factory=lambda: bool(os.getenv("DEEPSEEK_API_KEY", "")) and _bool("LLM_ENABLED", True)
    )
    qa_use_llm: bool = field(default_factory=lambda: _bool("QA_USE_LLM", False))
    # Business data is stored per tenant; auth.db is shared by the control plane.
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", str(PROJECT_DIR / "data"))).resolve()
    )
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
    frontend_dist: Path = field(default_factory=lambda: PROJECT_DIR / "frontend" / "dist")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    qa_pass: float = 88.0
    qa_review: float = 76.0
    return_window_days: int = 7

    @property
    def auth_db_path(self) -> Path:
        return self.data_dir / "auth.db"

    @property
    def tenants_dir(self) -> Path:
        return self.data_dir / "tenants"

    @property
    def legacy_db_path(self) -> Path:
        """Single-tenant database from v1; used once when migrating tenant runs."""
        return self.data_dir / "zhiyu.db"

    def tenant_db_path(self, tenant_id: str) -> Path:
        if not _TENANT_ID.match(tenant_id or ""):
            raise ValueError("invalid tenant id")
        return self.tenants_dir / f"{tenant_id}.db"

    @property
    def cors_origins(self) -> list[str]:
        raw = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
        )
        return [o.strip() for o in raw.split(",") if o.strip()]

    def public_llm(self) -> dict:
        return {
            "enabled": self.llm_enabled,
            "model": self.model_name if self.llm_enabled else None,
            "mode": "model" if self.llm_enabled else "offline",
        }


settings = Settings()
