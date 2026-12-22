"""Startup bootstrap for the control plane and per-tenant business databases."""
from __future__ import annotations

import logging
import sqlite3

from . import auth
from .config import settings
from .db import init_db, tenant_scope
from .seed_data import seed_if_empty

logger = logging.getLogger("zhiyu.bootstrap")


def _copy_legacy_database(source, target) -> None:
    """Consistent SQLite snapshot of the v1 single-tenant demo database."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size == 0:
        target.unlink()
    src = sqlite3.connect(str(source), timeout=15)
    dst = sqlite3.connect(str(target), timeout=15)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def ensure_tenant_database(tenant_id: str) -> None:
    target = settings.tenant_db_path(tenant_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    # The v1 demo database belongs to the first flagship tenant. Copy it once
    # before opening the per-tenant file, so the demo history is preserved.
    if tenant_id == "zhiyu" and not target.exists():
        legacy = settings.legacy_db_path
        if legacy.exists() and legacy.stat().st_size > 0:
            try:
                _copy_legacy_database(legacy, target)
                logger.info("migrated legacy business database to tenant %s", tenant_id)
            except Exception:
                logger.exception("legacy database migration failed for tenant %s", tenant_id)
    with tenant_scope(tenant_id):
        init_db()
        seed_if_empty()


def bootstrap_platform() -> None:
    auth.init_auth_db()
    auth.seed_auth()
    for tenant in auth.list_tenants():
        ensure_tenant_database(tenant["id"])
    logger.info(
        "ZhiYu platform ready: auth=%s, tenants=%s",
        settings.auth_db_path,
        ", ".join(tenant["id"] for tenant in auth.list_tenants()),
    )
