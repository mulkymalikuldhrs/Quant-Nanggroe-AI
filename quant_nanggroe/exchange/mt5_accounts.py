"""Auto-register MT5 accounts (Exness / Valutrades / etc) into ExchangeManager.

Baca config/mt5_accounts.yaml, buat MT5Broker per akun, register ke
ExchangeManager. Dipanggil dari app lifespan startup — non-fatal kalau MT5
terminal belum jalan (broker tetap terdaftar, connect ditunda).
"""

from __future__ import annotations

import logging
import os
from typing import List

logger = logging.getLogger(__name__)

_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "config", "mt5_accounts.yaml",
)


def load_mt5_accounts(em) -> List[str]:
    """Register all MT5 accounts from YAML into the given ExchangeManager.

    Returns list of registered account names.
    """
    try:
        import yaml
    except ImportError:
        logger.warning("PyYAML missing — skip MT5 account auto-load")
        return []

    if not os.path.exists(_CONFIG_PATH):
        logger.info("No mt5_accounts.yaml found at %s — skip", _CONFIG_PATH)
        return []

    with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
        raw = f.read()
    # ponytail: expand ${VAR} from env so tracked config holds no real secrets
    data = yaml.safe_load(os.path.expandvars(raw)) or {}

    accounts = data.get("accounts") or []
    if not accounts:
        return []

    from quant_nanggroe.engine.execution.account_policy import evaluate_account
    from quant_nanggroe.exchange.factory import ExchangeFactory

    registered: List[str] = []
    for acc in accounts:
        name = acc.get("name")
        if not name:
            continue
        if name in em._registrations:
            continue
        # Fail-closed: a config-yaml account is a SECOND entry point, so it
        # must pass the same identity policy as terminal discovery. Without this
        # gate a funded/analysis-only account listed in yaml would be registered
        # and traded. (Regression pin: tests/test_account_policy.py.)
        _cfg_server = str(acc.get("server") or "")
        try:
            _verdict = evaluate_account(int(acc.get("login")), _cfg_server)
        except (TypeError, ValueError):
            logger.warning("build_execution_manager: skipping account %r — login is not a valid integer", acc.get("login"))
            continue
        if not _verdict.may_trade:
            logger.warning("ACCOUNT POLICY REFUSAL (config yaml): %s", _verdict)
            continue
        try:
            broker = ExchangeFactory().create(
                "mt5",
                api_key=acc.get("login"),
                api_secret=acc.get("password"),
                passphrase=acc.get("server"),
            )
            em.register(name, broker, role=acc.get("role", "primary"))
            registered.append(name)
            logger.info("Registered MT5 account: %s", name)
        except Exception as exc:
            logger.warning("Failed to register MT5 account %s: %s", name, exc)

    return registered
