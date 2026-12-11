"""Health & Readiness Probes — Monitoring Stubs.

Endpoints:
    GET /health   — System health (DB, data providers, LLM providers, engine modules)
    GET /metrics  — Prometheus-format metrics
    GET /ready    — Kubernetes readiness probe
    GET /live     — Kubernetes liveness probe

Intended to be mounted into the FastAPI app via include_router.
"""

from __future__ import annotations

import ast
import importlib
import logging
import time
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from quant_nanggroe.utils.market_calendar import (
    describe as describe_calendar,
)
from quant_nanggroe.utils.market_calendar import (
    session_verdict,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_start_time = time.time()


# ── Models ────────────────────────────────────────────────────────────────────

class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ComponentHealth(BaseModel):
    name: str
    status: HealthStatus
    latency_ms: float = 0.0
    message: str = ""
    details: dict[str, Any] = Field(default_factory=dict)
    # WHY it is in this state, in operator terms, and whether the system can
    # fix it without a human. Without these, a degraded component is a status
    # and a sentence and nothing else — an operator learns that something is
    # wrong but not what to do, which is the difference between a diagnosis
    # and an alarm. `remediation` is a human instruction; `fix_id`, when set,
    # names an action POST /api/system/doctor can apply on the operator's
    # explicit request. A component that needs a human sets neither.
    remediation: str = ""
    fix_id: Optional[str] = None


class HealthResponse(BaseModel):
    status: HealthStatus
    version: str = "5.1.0"
    uptime_seconds: float
    timestamp: str
    components: list[ComponentHealth] = Field(default_factory=list)


class ReadinessResponse(BaseModel):
    ready: bool
    status: HealthStatus
    timestamp: str
    checks: dict[str, str] = Field(default_factory=dict)


class LivenessResponse(BaseModel):
    alive: bool
    uptime_seconds: float
    timestamp: str


# ── Health Checks ─────────────────────────────────────────────────────────────

def _check_database() -> ComponentHealth:
    """Check database connectivity."""
    try:
        import sqlite3

        db_path = Path(__file__).resolve().parent.parent.parent.parent / "data" / "agentic.db"
        if db_path.exists():
            conn = sqlite3.connect(str(db_path), timeout=2)
            conn.execute("SELECT 1")
            conn.close()
            return ComponentHealth(name="database", status=HealthStatus.HEALTHY, message="SQLite OK")
        return ComponentHealth(
            name="database", status=HealthStatus.DEGRADED,
            message="Database file not found",
            remediation=(
                "data/agentic.db does not exist. Normal startup creates it via "
                "initialize_database(); if it is still missing the startup init "
                "raised, or the process is running from a directory whose "
                "data/ it cannot write. Check the startup log for "
                "services_database_init_failed."
            ),
            fix_id="reinit_database",
        )
    except Exception as e:
        return ComponentHealth(name="database", status=HealthStatus.UNHEALTHY, message=str(e))


def _check_data_providers() -> ComponentHealth:
    """Check data provider availability."""
    providers = {
        "yfinance": "yfinance",
        "ccxt": "ccxt",
        "httpx": "httpx",
    }
    available = []
    unavailable = []
    for name, module in providers.items():
        try:
            importlib.import_module(module)
            available.append(name)
        except ImportError:
            unavailable.append(name)

    if not unavailable:
        return ComponentHealth(
            name="data_providers",
            status=HealthStatus.HEALTHY,
            message=f"{len(available)} providers available",
            details={"available": available},
        )
    if available:
        return ComponentHealth(
            name="data_providers",
            status=HealthStatus.DEGRADED,
            message=f"{len(available)}/{len(providers)} available",
            details={"available": available, "unavailable": unavailable},
        )
    return ComponentHealth(name="data_providers", status=HealthStatus.UNHEALTHY, message="No providers available")


def _check_llm_providers() -> ComponentHealth:
    """Check LLM provider configuration."""
    import os
    configured = []
    keys_to_check = {
        "OpenAI": "OPENAI_API_KEY",
        "Anthropic": "ANTHROPIC_API_KEY",
        "Google": "GOOGLE_API_KEY",
        "OpenRouter": "OPENROUTER_API_KEY",
    }
    # Both the bare and the QNAI_-prefixed spellings are accepted. The shipped
    # .env.example / .env.template document ONLY the prefixed names, and no
    # runtime path reads those — so an operator who followed the documentation
    # exactly got a permanent DEGRADED with no clue why. Accepting either keeps
    # the check honest about intent without changing what the provider clients
    # themselves read.
    for provider, env_var in keys_to_check.items():
        if os.environ.get(env_var) or os.environ.get(f"QNAI_{env_var}"):
            configured.append(provider)

    # The dashboard/CLI settings file is a first-class source: a custom
    # OpenAI-compatible endpoint often has no generic provider env var.
    try:
        from quant_nanggroe.llm.provider_settings import public_view
        view = public_view()
        if view.get("api_key_set") and "Configured provider" not in configured:
            configured.append("Configured provider")
    except Exception:  # noqa: BLE001 — health must not fail on settings IO
        pass

    if configured:
        return ComponentHealth(
            name="llm_providers",
            status=HealthStatus.HEALTHY,
            message=f"{len(configured)} providers configured",
            details={"configured": configured},
        )
    return ComponentHealth(
        name="llm_providers",
        status=HealthStatus.DEGRADED,
        message="No LLM API keys configured",
        remediation=(
            "No LLM credential is present in this process. Open Dashboard → "
            "Settings → LLM Provider (or run `qna.py llm set --api-key ...`) to "
            "store one. Environment variables still override the stored file. "
            "There is NO automatic fix for this: a key is a human decision, and "
            "this component will stay degraded until one is supplied."
        ),
        fix_id=None,
    )


def _check_engine_modules() -> ComponentHealth:
    """Check engine module availability."""
    modules = {
        "kelly": "quant_nanggroe.engine.kelly",
        "regime": "quant_nanggroe.engine.regime",
        "stress_testing": "quant_nanggroe.engine.stress_testing",
        "backtest": "quant_nanggroe.engine.backtest",
        "risk": "quant_nanggroe.engine.risk",
        "data": "quant_nanggroe.engine.data",
        "decision": "quant_nanggroe.engine.decision",
    }
    available = []
    failed = []
    for name, mod_path in modules.items():
        try:
            importlib.import_module(mod_path)
            available.append(name)
        except Exception:
            failed.append(name)

    if not failed:
        return ComponentHealth(
            name="engine_modules",
            status=HealthStatus.HEALTHY,
            message=f"{len(available)} modules loaded",
            details={"loaded": available},
        )
    return ComponentHealth(
        name="engine_modules",
        status=HealthStatus.DEGRADED if available else HealthStatus.UNHEALTHY,
        message=f"{len(available)}/{len(modules)} loaded",
        details={"loaded": available, "failed": failed},
    )


def _check_dependencies() -> ComponentHealth:
    """Check the small allowlist of runtime packages a repair can install.

    Only registered ``install_*`` fix ids are advertised; an unknown missing
    package is a human decision, not an automatic one.
    """
    import importlib.util

    required = {
        "openai": "openai",
        "httpx": "httpx",
        "pandas": "pandas",
        "numpy": "numpy",
        "pydantic": "pydantic",
    }
    missing = [name for name in required if importlib.util.find_spec(name) is None]
    if not missing:
        return ComponentHealth(
            name="dependencies",
            status=HealthStatus.HEALTHY,
            message=f"{len(required)} runtime packages importable",
        )
    fix_ids = [f"install_{name}" for name in missing if f"install_{name}" in SAFE_FIXES]
    return ComponentHealth(
        name="dependencies",
        status=HealthStatus.DEGRADED,
        message=f"missing packages: {', '.join(missing)}",
        details={"missing": missing, "auto_fixable": fix_ids},
        remediation=(
            f"Install the missing packages ({', '.join(missing)}) with "
            "`qna.py doctor --fix` or `pip install -r requirements.txt`."
        ),
        fix_id=fix_ids[0] if fix_ids and len(fix_ids) == len(missing) else None,
    )


def _check_security() -> ComponentHealth:
    """Check security subsystem.

    The import below used to be `from quant_nanggroe.security import KeyVault`,
    which could NEVER succeed. security/__init__.py is a PEP 562 lazy
    __getattr__ that resolves submodule names only ("keyvault"), so the class
    name was never importable and this check reported DEGRADED every single
    time — a health check that cannot pass is the same failure mode as a
    protection that cannot fire. KeyVault itself is real
    (security/keyvault.py) and always was; only the import path was wrong.
    """
    try:
        from quant_nanggroe.security.keyvault import KeyVault
        vault = KeyVault()
        return ComponentHealth(name="security", status=HealthStatus.HEALTHY, message="KeyVault available")
    except ImportError:
        return ComponentHealth(name="security", status=HealthStatus.DEGRADED, message="Security module not installed")
    except Exception as e:
        return ComponentHealth(name="security", status=HealthStatus.UNHEALTHY, message=str(e))


def _check_hedge_fund_bridge() -> ComponentHealth:
    """Report whether the hedge-fund vote subsystem is actually able to vote.

    This check exists because the degradation was invisible. The bridge was
    imported with a symbol (`get_hf_signal`) that never existed, so the import
    failed; a later revision fixed the import but left `get_signal()` as a
    body of nothing but `raise RuntimeError`. Either way the only trace was a
    log line, while every other signal here read "healthy" to an operator and a
    whole decision input was inert.

    Two independent things must both hold before this reports HEALTHY, and the
    distinction matters to whoever has to fix it:

      * SHAPE (static, from source): the module imports, and `get_signal()` is
        not a raise-only stub. A function body that is nothing but `raise`
        cannot produce a vote.
      * SUBSTANCE (measured, in-process): the provider registry resolved to at
        least one provider. `get_signal()` can be perfectly well written and
        still abstain forever if `ALL_PROVIDERS` is empty or unimportable —
        shape alone would have called that HEALTHY, which is exactly the
        false-confidence failure this probe was written to prevent.

    Substance is read, never computed: `resolved_provider_count()` returns None
    when the registry has not been resolved yet in this process. Unresolved is
    reported as DEGRADED with `providers_known: False` — NOT as 0 providers,
    because "nobody has asked yet" and "we asked and there are none" are
    different states and must not look the same.

    DEGRADED, never HEALTHY, when inert: an inert signal source is not a healthy
    one. It is not UNHEALTHY either — a dead vote source must not stop the
    system from serving traffic or trading on its remaining, genuinely-live
    signals.

    STATIC-BY-DEFAULT: the probe reads the module SOURCE and inspects an
    already-resolved in-process count. It never constructs the bridge and never
    triggers the registry import, so calling /health can never open an MT5
    session or block for the ~12s that import costs.
    """
    try:
        spec = importlib.util.find_spec("quant_nanggroe.agents.hedge_fund_bridge")
    except Exception as exc:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=f"hedge fund bridge probe failed ({type(exc).__name__}: {exc})",
        )
    if spec is None or not spec.origin:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message="hedge_fund_bridge module not found — vote signals disabled",
            details={"class_unavailable": True},
        )

    try:
        src = Path(spec.origin).read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=f"hedge fund bridge source unreadable ({type(exc).__name__}: {exc})",
            details={"unreadable": True},
        )

    details: dict[str, Any] = {"class_unavailable": False}
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=f"hedge fund bridge unparseable ({exc})", details=details,
        )

    # Does get_signal actually return, or is it a fail-closed stub that raises?
    # A function body that is nothing but `raise` cannot produce a vote.
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "get_signal":
            raises_only = bool(node.body) and all(
                isinstance(st, (ast.Raise, ast.Expr)) and (
                    isinstance(st, ast.Raise)
                    or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant))
                )
                for st in node.body
            )
            details["signal_capable"] = not raises_only
            if raises_only:
                return ComponentHealth(
                    name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
                    message=("HedgeFundBridge.get_signal() is a fail-closed stub that "
                             "raises — no vote can be produced; the bridge is "
                             "loaded but cannot influence a decision"),
                    details=details,
                )
            break
    else:
        details["signal_capable"] = False
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message="HedgeFundBridge has no get_signal() — vote path cannot run",
            details=details,
        )

    # ── Substance: is there anyone to ask? ──────────────────────────────
    # Read only. Importing the registry instantiates every registered strategy
    # (~12s), so this must not be done inside a health request.
    try:
        from quant_nanggroe.agents.hedge_fund_bridge import resolved_provider_count

        count = resolved_provider_count()
    except Exception as exc:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=("hedge fund bridge provider count unreadable "
                     f"({type(exc).__name__}: {exc}) — vote readiness NOT measured"),
            details={**details, "providers_known": False},
        )

    if count is None:
        details["providers_known"] = False
        details["providers"] = None
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=("HedgeFundBridge.get_signal() is implemented, but the provider "
                     "registry has not been resolved in this process yet — vote "
                     "readiness is NOT MEASURED (this is not '0 providers')"),
            details=details,
        )

    details["providers_known"] = True
    details["providers"] = count
    if count <= 0:
        return ComponentHealth(
            name="hedge_fund_bridge", status=HealthStatus.DEGRADED,
            message=("HedgeFundBridge.get_signal() is implemented but resolved to 0 "
                     "providers — every call abstains and no vote can be produced"),
            details=details,
        )

    return ComponentHealth(
        name="hedge_fund_bridge", status=HealthStatus.HEALTHY,
        message=(f"HedgeFundBridge.get_signal() is implemented and wired to "
                 f"{count} real providers"),
        details=details,
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/health", response_model=HealthResponse)
async def health_endpoint() -> HealthResponse:
    """Full system health check."""
    components = [
        _check_database(),
        _check_data_providers(),
        _check_llm_providers(),
        _check_engine_modules(),
        _check_dependencies(),
        _check_security(),
        _check_hedge_fund_bridge(),
    ]

    statuses = [c.status for c in components]
    if all(s == HealthStatus.HEALTHY for s in statuses):
        overall = HealthStatus.HEALTHY
    elif any(s == HealthStatus.UNHEALTHY for s in statuses):
        overall = HealthStatus.UNHEALTHY
    else:
        overall = HealthStatus.DEGRADED

    return HealthResponse(
        status=overall,
        uptime_seconds=round(time.time() - _start_time, 1),
        timestamp=datetime.now(timezone.utc).isoformat(),
        components=components,
    )


# ── Doctor ────────────────────────────────────────────────────────────────────
#
# The question `/health` cannot answer: not "what is broken" but "what do I
# do about it, and can this system do it for me". Every component above now
# carries a `remediation` sentence; this endpoint is where those sentences
# become one ordered, actionable list, and where the repairs that CAN be
# applied safely are actually applied.
#
# It is deliberately read-mostly. `GET /doctor` diagnoses and never mutates.
# `POST /doctor/fix` applies one named repair, on explicit request, and only
# from a fixed registry — a caller cannot pass a command, a path, or a module
# name into it. Anything not in that registry is reported as not fixable,
# with the human instruction instead.

#: The complete set of repairs this process will perform. Adding an entry here
#: is the only way to make a repair reachable over HTTP, which is the point:
#: the reachable set is auditable by reading one dict.
SAFE_FIXES: dict[str, dict[str, str]] = {
    "reinit_database": {
        "summary": "Create the SQLite schema if it is missing.",
        "risk": "low — creates tables in a local SQLite file; no data is dropped.",
    },
    "create_data_directory": {
        "summary": "Create the local data/ directory if it is missing.",
        "risk": "low — mkdir only; no existing file is touched.",
    },
    "create_config_directory": {
        "summary": "Create the local config/ directory if it is missing.",
        "risk": "low — mkdir only; no existing file is touched.",
    },
    "fix_llm_settings_permissions": {
        "summary": "Tighten config/llm_providers.json to owner-only (0600).",
        "risk": "low — permission bits only; contents are unchanged.",
    },
    "install_openai": {
        "summary": "Install the openai package into the current interpreter.",
        "risk": "medium — network install into .venv; version is not pinned here.",
    },
    "install_httpx": {
        "summary": "Install the httpx package into the current interpreter.",
        "risk": "medium — network install into .venv; version is not pinned here.",
    },
    "install_pandas": {
        "summary": "Install the pandas package into the current interpreter.",
        "risk": "medium — network install into .venv; version is not pinned here.",
    },
    "install_numpy": {
        "summary": "Install the numpy package into the current interpreter.",
        "risk": "medium — network install into .venv; version is not pinned here.",
    },
    "install_pydantic": {
        "summary": "Install the pydantic package into the current interpreter.",
        "risk": "medium — network install into .venv; version is not pinned here.",
    },
}

#: fix_id → exact pip requirement. Keys and values are static; a caller can
#: never supply either, so the subprocess cannot be parameterised over HTTP.
_INSTALLABLE: dict[str, str] = {
    "install_openai": "openai",
    "install_httpx": "httpx",
    "install_pandas": "pandas",
    "install_numpy": "numpy",
    "install_pydantic": "pydantic",
}


def _run_safe_fix(fix_id: str) -> dict[str, Any]:
    """Apply one registered repair. Never raises; always reports what happened."""
    spec = SAFE_FIXES.get(fix_id)
    if spec is None:
        return {
            "applied": False,
            "fix_id": fix_id,
            "error": f"unknown fix_id {fix_id!r}; nothing was applied",
            "available_fixes": sorted(SAFE_FIXES),
        }
    try:
        if fix_id == "reinit_database":
            from quant_nanggroe.database import initialize_database
            ok = initialize_database()
            return {
                "applied": bool(ok),
                "fix_id": fix_id,
                "summary": spec["summary"],
                "error": None if ok else "initialize_database() returned False",
            }
        if fix_id == "create_data_directory":
            from pathlib import Path
            Path("data").mkdir(parents=True, exist_ok=True)
            return {"applied": True, "fix_id": fix_id, "summary": spec["summary"]}
        if fix_id == "create_config_directory":
            from pathlib import Path
            Path("config").mkdir(parents=True, exist_ok=True)
            return {"applied": True, "fix_id": fix_id, "summary": spec["summary"]}
        if fix_id == "fix_llm_settings_permissions":
            from pathlib import Path

            from quant_nanggroe.llm.provider_settings import config_path
            target = Path(config_path())
            if not target.exists():
                return {"applied": False, "fix_id": fix_id, "summary": spec["summary"],
                        "error": f"{target} does not exist"}
            target.chmod(0o600)
            return {"applied": True, "fix_id": fix_id, "summary": spec["summary"]}
        if fix_id in _INSTALLABLE:
            import subprocess
            import sys
            requirement = _INSTALLABLE[fix_id]
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", requirement,
                 "--quiet", "--disable-pip-version-check"],
                capture_output=True, text=True, timeout=300,
            )
            ok = proc.returncode == 0
            return {
                "applied": ok,
                "fix_id": fix_id,
                "summary": spec["summary"],
                "error": None if ok else (proc.stderr or proc.stdout).strip()[-400:],
            }
    except Exception as exc:  # noqa: BLE001 — a failed repair must not 500 the doctor
        logger.warning("doctor fix %s failed: %s", fix_id, exc)
        return {
            "applied": False,
            "fix_id": fix_id,
            "summary": spec["summary"],
            "error": f"{type(exc).__name__}: {exc}",
        }
    return {
        "applied": False,
        "fix_id": fix_id,
        "summary": spec["summary"],
        "error": "fix_id has no implementation branch",
    }


def _collect_findings() -> list[dict[str, Any]]:
    """Every unhealthy thing, each with what to do about it and who can do it."""
    findings: list[dict[str, Any]] = []

    for component in (
        _check_database(),
        _check_data_providers(),
        _check_llm_providers(),
        _check_engine_modules(),
        _check_dependencies(),
        _check_security(),
        _check_hedge_fund_bridge(),
    ):
        if component.status == HealthStatus.HEALTHY:
            continue
        findings.append({
            "source": "health",
            "component": component.name,
            "severity": component.status.value,
            "detail": component.message,
            "remediation": component.remediation
            or "No remediation is recorded for this component — treat the "
               "message as the diagnosis and read the module directly.",
            "fix_id": component.fix_id,
            "auto_fixable": component.fix_id in SAFE_FIXES,
        })

    # Trading-availability blockers that `/health` deliberately does not model:
    # no tradable account means no trading, and a shut permission gate means no
    # trading, but neither is a broken COMPONENT. An operator needs them here.
    try:
        verdict = session_verdict()
        if not verdict.may_open:
            findings.append({
                "source": "market_calendar",
                "component": "trading_session",
                "severity": "degraded" if verdict.should_reduce else "unhealthy",
                "detail": verdict.detail,
                "remediation": (
                    "New exposure is refused until the venue reopens. Open "
                    "positions are still managed; nothing needs fixing."
                    if verdict.should_reduce else
                    "The venue is closed. This resolves on its own; no action."
                ),
                "fix_id": None,
                "auto_fixable": False,
            })
    except Exception as exc:  # noqa: BLE001
        findings.append({
            "source": "market_calendar",
            "component": "trading_session",
            "severity": "unhealthy",
            "detail": f"session verdict unavailable: {type(exc).__name__}: {exc}",
            "remediation": (
                "The calendar could not decide. Treated as closed — no new "
                "exposure. Inspect quant_nanggroe/utils/market_calendar.py."
            ),
            "fix_id": None,
            "auto_fixable": False,
        })

    try:
        import os as _os

        from quant_nanggroe.engine.execution.account_policy import _parse_login_set
        if not _parse_login_set(_os.environ.get("QNA_TRADABLE_ACCOUNTS")):
            findings.append({
                "source": "account_policy",
                "component": "tradable_accounts",
                "severity": "unhealthy",
                "detail": (
                    "QNA_TRADABLE_ACCOUNTS is unset, so no MT5 account is "
                    "permitted to trade (fail-closed by design)."
                ),
                "remediation": (
                    "Set QNA_TRADABLE_ACCOUNTS to the comma-separated logins "
                    "QNA may trade, or store them via the credentials UI. "
                    "Until then every discovered account is refused and no "
                    "order can be placed. This is a human decision — there is "
                    "no automatic fix, and deliberately so."
                ),
                "fix_id": None,
                "auto_fixable": False,
            })
    except Exception as exc:  # noqa: BLE001
        logger.debug("doctor: account policy probe failed: %s", exc)

    # Sorted HERE rather than only in the endpoint, so every caller -- and
    # every test -- reads the same order. An operator reads this list
    # top-down, and "degraded" listed above "unhealthy" is a list nobody reads
    # to the bottom.
    order = {"unhealthy": 0, "degraded": 1, "healthy": 2}
    findings.sort(key=lambda f: order.get(f.get("severity", "healthy"), 3))
    return findings


@router.get("/doctor")
async def doctor_endpoint() -> dict[str, Any]:
    """Diagnose the system and say what to do about each finding.

    Read-only. Returns findings ordered by severity, each carrying the
    remediation and whether this process can apply it.
    """
    findings = _collect_findings()
    return {
        "ok": not findings,
        "finding_count": len(findings),
        "auto_fixable_count": sum(1 for f in findings if f["auto_fixable"]),
        "findings": findings,
        "available_fixes": sorted(SAFE_FIXES),
        "market_calendar": describe_calendar(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/doctor/fix")
async def doctor_fix_endpoint(fix_id: str, request: Request) -> dict[str, Any]:
    """Apply ONE registered repair. Explicit request only.

    `fix_id` must be a key of `SAFE_FIXES`. Nothing else is accepted, so this
    cannot be turned into arbitrary execution. ADMIN only: the registry can
    install packages, which is a different order of authority from a read.
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(request, minimum=UserRole.ADMIN)
    result = _run_safe_fix(fix_id)
    result["timestamp"] = datetime.now(timezone.utc).isoformat()
    return result


# ── Guardian: "fix it yourself" ─────────────────────────────────────────────
#
# `/doctor` can diagnose and can apply one registered repair. Neither answers
# the question an operator actually has when the health check says something
# is wrong and nobody is awake: can the system fix the rest of itself?
#
# `engine/guardian/` already could — every check carries a `hint` written as an
# agent instruction, `run_once()` writes each failure to a structured issue
# file, and it spawns a coding agent on that file. It was CLI-only with zero
# callers, so a fully-built self-healing subsystem sat unreachable from the API.
#
# These two endpoints are the seam, and the split is deliberate:
#
#   GET  /guardian          run the checks. Dispatch is DISABLED. Read-only.
#   POST /guardian/dispatch plan (and optionally execute) one agent dispatch.
#
# A repair changes running state through registered, audited, idempotent code.
# A dispatch starts an external process that writes source. Only the first is
# safe to expose as "apply this", so the second is default-dry-run, reports the
# exact argv it would run, and refuses outright when no agent is on PATH rather
# than reporting a success that dispatched nothing.




@router.get("/guardian")
async def guardian_endpoint() -> dict[str, Any]:
    """Run the self-healing checks. READ-ONLY — dispatch is disabled.

    Each failing check carries `hint`, the instruction an agent would be given.
    Nothing here can start a process: `run_guardian()` constructs the Guardian
    with `enable_dispatch=False`, so this endpoint cannot spawn an agent no
    matter how many times it is called.

    Run in a worker thread. `all_checks()` is synchronous and network-bound —
    six HTTP probes with 5–8s timeouts plus an MT5 initialise — so on a machine
    where the API or UI is down a single call blocks for the better part of a
    minute. Called directly from an async handler that would stall the whole
    event loop, taking the trading API down with it: a diagnostic endpoint
    causing the outage it is diagnosing.
    """
    import asyncio

    from quant_nanggroe.engine.guardian import dispatch as gdispatch

    started = time.perf_counter()
    guardian, results = await asyncio.to_thread(gdispatch.run_guardian)
    checks_ms = (time.perf_counter() - started) * 1000.0
    failed = gdispatch.failing(results)
    return {
        "guardian": {
            "run_count": guardian.run_count,
            "os": guardian.os_name,
            "dispatch_enabled": guardian.cfg.enable_dispatch,
            "checks_run": len(results),
            "failing": len(failed),
            "failing_names": [r.name for r in failed],
            "summary": guardian.summary(),
            "agent_available": gdispatch.available_agent(),
            "candidate_agents": list(gdispatch.CANDIDATE_AGENTS),
            "results": [r.to_dict() for r in results],
            # The guardian checks are READ-ONLY now: `check_journal` no longer
            # calls `mt5.initialize()`/`mt5.shutdown()` (it reads the canonical
            # journal `mode=ro`), and `check_mt5` probes `terminal_info()` off
            # the live session instead of creating one. Retained so a future
            # check that reintroduces a broker write cannot ship silently.
            "mt5_shutdown_guard": _mt5_shutdown_guarded(),
            "duration_ms": {
                "checks": round(checks_ms, 1),
                "total": round((time.perf_counter() - started) * 1000.0, 1),
            },
            "notes": [
                "Guardian checks perform no broker writes: no mt5.initialize(), "
                "no mt5.shutdown(), no order/position call.",
                "This endpoint performs no repair and starts no process.",
            ],
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _mt5_shutdown_guarded() -> bool:
    """Whether the process-wide mt5.shutdown() guard is currently installed."""
    try:
        import MetaTrader5 as _mt5mod

        return bool(getattr(_mt5mod, "_qna_shutdown_guarded", False))
    except Exception:  # noqa: BLE001 — MT5 not installed is itself an answer
        return False


@router.post("/guardian/dispatch")
async def guardian_dispatch_endpoint(check: str, request: Request) -> dict[str, Any]:
    """Plan — and with `execute=true`, run — ONE coding-agent dispatch.

    `check` names a failing check from a guardian run performed by THIS
    request. It is resolved against those results and is never interpolated
    into a command, so a typo resolves to "no such finding" rather than to a
    default. Without `execute=true` this only writes the issue file and returns
    the exact argv.

    ADMIN only. `require_role` is the fail-closed helper with no `hasattr`
    escape hatch — a missing role raises 403 rather than passing silently.
    This starts an external process that edits source code, which is a
    different order of authority from anything else under `/api/system`.
    """
    import asyncio

    from quant_nanggroe.engine.guardian import dispatch as gdispatch
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(request, minimum=UserRole.ADMIN)

    execute = request.query_params.get("execute", "").lower() == "true"
    guardian, results = await asyncio.to_thread(gdispatch.run_guardian)
    failed = gdispatch.failing(results)
    target = gdispatch.find_check(results, check)

    if target is None:
        return {
            "dispatched": False,
            "error": f"no check named {check!r} in this run",
            "available_failing_checks": [r.name for r in failed],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    plan = gdispatch.plan_dispatch(target, gdispatch.project_root_default())
    if not execute:
        return {
            "dispatched": False,
            "dry_run": True,
            "note": "re-call with execute=true to run this command",
            "plan": plan.to_dict(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    result = gdispatch.execute_dispatch(plan)
    return {
        "dispatched": result.executed,
        "plan": result.to_dict(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _terminal_symbols():
    """(names, modes, server, login) read from the terminal, or None.

    Read straight from `MetaTrader5.symbols_get()` rather than from QNA's
    connector cache: the terminal is the authority on what it hosts, and its
    cache is only populated after a successful connect. A broker that has not
    connected must report "unresolved", not a default suffix.
    """
    try:
        import MetaTrader5 as mt5
    except Exception:  # noqa: BLE001 — MT5 absent is itself an answer
        return None
    if not mt5.initialize():
        return None
    try:
        raw = mt5.symbols_get() or []
        names = [s.name for s in raw if getattr(s, "name", None)]
        modes = {
            s.name: int(getattr(s, "trade_mode", 4))
            for s in raw if getattr(s, "name", None)
        }
        info = mt5.account_info()
        server = str(getattr(info, "server", "") or "") if info else ""
        login = int(getattr(info, "login", 0) or 0) if info else None
        return names, modes, server, login
    except Exception:  # noqa: BLE001
        return None


@router.get("/symbols")
async def broker_symbols_endpoint(request: Request) -> dict[str, Any]:
    """What this terminal actually calls the pairs, measured — not assumed.

    The same pair is `EURUSD`, `EURUSD.vx`, `EURUSDm` or `EURUSD.pro` depending
    on the broker, and a hardcoded guess sends orders to the wrong instrument or
    to a symbol the terminal will not trade. The list here is the terminal's
    own `symbols_get()` output, so the answer is measured on every call.

    A pair the terminal does not host comes back `resolved_ok: false`. It is not
    mapped onto a near-miss string, because a wrong suffix trades the wrong
    thing and looks successful doing it.
    """
    from quant_nanggroe.utils.broker_symbols import BrokerSymbolMap

    pairs = [p for p in request.query_params.get("pairs", "").split(",") if p.strip()]

    try:
        import asyncio

        # MT5 initialise is a blocking IPC call; keep it off the event loop.
        measured = await asyncio.to_thread(_terminal_symbols)
        if measured is None:
            return {
                "broker_symbols": {
                    "connected": False,
                    "detail": (
                        "The terminal did not answer. QNA will not guess a "
                        "suffix — every pair is unresolved until the terminal "
                        "reports its own symbol list."
                    ),
                    "resolved": 0,
                    "unresolved": len(pairs) or None,
                },
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        names, modes, server, login = measured
        symbol_map = BrokerSymbolMap.from_terminal(
            names, server=server, login=login, trade_modes=modes,
        )
        report = symbol_map.report(pairs) if pairs else {
            "total": len(names),
            "resolved": len(names),
            "unresolved": 0,
            "unresolved_pairs": [],
            "dominant_suffix": symbol_map.dominant_suffix,
            "suffixes": symbol_map.suffixes,
            "resolutions": [],
        }
        return {
            "broker_symbols": {
                "connected": True,
                "server": symbol_map.server,
                "login": symbol_map.login,
                "symbols_known": len(names),
                "suffixes": symbol_map.suffixes,
                "dominant_suffix": symbol_map.dominant_suffix,
                **report,
                "notes": [
                    "Suffixes are read from this terminal's own symbol list.",
                    "A DISABLED symbol (trade_mode 0) is never resolved as tradable.",
                ],
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "broker_symbols": {
                "connected": False,
                "detail": f"{type(exc).__name__}: {exc}",
                "note": "Suffix unknown — pairs are unresolved, not guessed.",
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


@router.get("/metrics")
async def metrics_endpoint() -> Response:
    """Prometheus-format metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_endpoint() -> ReadinessResponse:
    """Kubernetes readiness probe — are we ready to accept traffic?"""
    checks: dict[str, str] = {}
    ready = True

    # Database must be accessible
    db_health = _check_database()
    checks["database"] = db_health.status.value
    if db_health.status == HealthStatus.UNHEALTHY:
        ready = False

    # At least one data provider must be available
    dp_health = _check_data_providers()
    checks["data_providers"] = dp_health.status.value
    if dp_health.status == HealthStatus.UNHEALTHY:
        ready = False

    # Engine modules must be loaded
    em_health = _check_engine_modules()
    checks["engine_modules"] = em_health.status.value
    if em_health.status == HealthStatus.UNHEALTHY:
        ready = False

    # Hedge-fund vote subsystem must be reported so an operator sees it is off.
    # Deliberately does NOT flip `ready`: a dead vote source must not take the
    # API out of rotation, but it must still be visible as "degraded" rather
    # than silently absent from the probe.
    checks["hedge_fund_bridge"] = _check_hedge_fund_bridge().status.value

    return ReadinessResponse(
        ready=ready,
        status=HealthStatus.HEALTHY if ready else HealthStatus.UNHEALTHY,
        timestamp=datetime.now(timezone.utc).isoformat(),
        checks=checks,
    )


@router.get("/live", response_model=LivenessResponse)
async def liveness_endpoint() -> LivenessResponse:
    """Kubernetes liveness probe — is the process alive?"""
    return LivenessResponse(
        alive=True,
        uptime_seconds=round(time.time() - _start_time, 1),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
