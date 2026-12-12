"""Risk Config API — editable risk limits via UI, followed by entire QNA system.

Persistence: config/risk_config.json (gitignored, like mt5_accounts.yaml).
Every field is validated and hot-reloaded by RiskManager on next check_trade.

Two classes of editable field, and the difference is not cosmetic:

- CONSTITUTIONAL (maxRiskPerTrade, maxDailyLoss, maxWeeklyLoss, maxDrawdown).
  Editable DOWNWARD only. `_CONSTITUTIONAL_CEILINGS` — read from the `le`
  bound on the matching Settings field in `engine/risk/constants.py` — caps
  them here on `_coerce_override_value`, which is the single path reached by
  PUT, by a hand-edited config file, and by every per-* override. A write above
  the ceiling is 400, and a file value above it falls back to the default.
  Raising one is the repository owner's decision, made in the Settings field,
  never through this interface — the same rule `trading_permission.py:8-11`
  follows for the permission gate. See `CANONICAL.md` §3.
- OPERATOR-TUNABLE (maxPositionSize, maxLeverage, maxDailyTrades,
  minCommitteeConfidence, and every per-* override). Genuinely editable in
  both directions within the ranges below. These have no fixed-policy ceiling
  and must not be described as constitutional.

Schema (v8.0.23 — A2 fail-closed). The ranges below are SCHEMA bounds (what a
field may contain); for the constitutional keys they are deliberately wider
 than the ceiling, which is applied on top of them:
- version: 1 (REQUIRED on write; missing on read = default-fill, fail-closed warning)
- maxRiskPerTrade (0.001-0.02 = 0.1%-2%; ceiling 0.02)
- maxDailyLoss (0.005-0.05 = 0.5%-5%; ceiling 0.05)
- maxWeeklyLoss (0.01-0.10 = 1%-10%; ceiling 0.10)
- maxDrawdown (0.05-0.30 = 5%-30%; ceiling 0.20)
- maxLeverage (1-10) — operator-tunable
- maxPositionSize (0.05-0.5 = 5%-50%) — operator-tunable
- maxDailyTrades (1-20) — operator-tunable
- minRiskReward — NOT editable (N6 decision): module constant, see _NON_EDITABLE_KEYS
- maxCorrelatedPositions — NOT editable (N6 decision): module constant, see _NON_EDITABLE_KEYS
- minCommitteeConfidence (0.05-0.65, default 0.10) — committee vote floor, UI-tunable
- perSymbol, perStrategy, perRegime — same fields nested per key (fail-closed:
  unknown keys rejected). Constitutional keys are capped by the same ceiling
  here as at top level.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.engine.risk.config_source import load_effective_risk_config
from quant_nanggroe.engine.risk.constants import _CONSTITUTIONAL_CEILINGS

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/risk-config", tags=["Risk Config"])


def _require_admin(request: Request | None) -> None:
    """Fail-closed ADMIN gate: missing role (getattr-None) → 403."""
    from quant_nanggroe.security.auth import UserRole

    role = getattr(getattr(request, "state", None), "user_role", None)
    if role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin role required")


# P2b: ADVISORY ceilings on NEW UI writes — never silently lower an already
# persisted higher value (warn + allow instead).
#
# These are NOT the constitutional ceiling and are deliberately tighter than it
# (maxDailyLoss 0.02 here vs a 0.05 policy ceiling). They are a UI guardrail:
# they stop the slider from being casually parked at the outer edge of the legal
# range. `_CONSTITUTIONAL_CEILINGS` (from `engine/risk/constants.py`) is the
# floor under them — the line no write, override or file may cross. Two bounds,
# two jobs: nothing here may ever LOOSEN the one below.
_SAFE_CEILINGS: dict[str, float] = {
    "maxRiskPerTrade": 0.01,  # 1%
    "maxDailyLoss": 0.02,  # 2%
    "maxWeeklyLoss": 0.05,  # 5%
    "maxDrawdown": 0.15,  # 15%
    "maxLeverage": 5.0,  # 5x
}


def _check_safe_ceiling(key: str, value: float, persisted: Any) -> None:
    """Reject NEW writes above sane ceiling unless already persisted higher."""
    cap = _SAFE_CEILINGS.get(key)
    if cap is None or value <= cap:
        return
    if isinstance(persisted, (int, float)) and float(persisted) > cap:
        logger.warning(
            "risk_config[%s]=%s above sane ceiling %s but already persisted — allowing, not lowering",
            key, value, cap)
        return
    raise HTTPException(
        status_code=400,
        detail=f"{key}={value} exceeds sane max {cap}; higher values need manual file edit")

_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "risk_config.json"
SCHEMA_VERSION = 1

_DEFAULTS: dict[str, Any] = {
    "version": SCHEMA_VERSION,
    "maxRiskPerTrade": 0.005,  # 0.5%
    "maxPositionSize": 0.10,  # 10%
    "maxLeverage": 3.0,
    "maxDailyLoss": 0.01,  # 1%
    "maxDailyTrades": 5,
    "maxWeeklyLoss": 0.03,  # 3%
    "maxDrawdown": 0.10,  # 10%
    "minRiskReward": 2.0,
    "maxCorrelatedPositions": 3,
    "minCommitteeConfidence": 0.10,  # committee vote floor (UI-tunable, default = legacy 0.10)
    "perSymbol": {},  # e.g. {"EURUSD": {"maxRiskPerTrade": 0.003}}
    "perStrategy": {},  # e.g. {"kaufman_ama": {"maxRiskPerTrade": 0.004}}
    "perRegime": {},  # e.g. {"trending": {"maxRiskPerTrade": 0.006}, "ranging": {"maxRiskPerTrade": 0.003}}
}

_LIMITS: dict[str, tuple[float, float]] = {
    "maxRiskPerTrade": (0.001, 0.02),
    "maxPositionSize": (0.05, 0.50),
    "maxLeverage": (1.0, 10.0),
    "maxDailyLoss": (0.005, 0.05),
    "maxDailyTrades": (1, 20),
    "maxWeeklyLoss": (0.01, 0.10),
    "maxDrawdown": (0.05, 0.30),
    "minCommitteeConfidence": (0.05, 0.65),  # committee vote floor (UI-tunable, default 0.10)
    # N6: minRiskReward / maxCorrelatedPositions are DELIBERATELY NOT editable.
    # They remain in _DEFAULTS (read-shape compat) but have NO live enforcement
    # point: consumers (quant_nanggroe/agents/risk/agent.py:259-260,329,
    # quant_nanggroe/agents/state.py:69-70, manager.py:818 display-only) read
    # module constants, and the live gate (checks.py evaluate) enforces only
    # the 5 size/loss keys forwarded by manager.py:569-573. Wiring UI values
    # here would require inventing new enforcement — forbidden. Writes are
    # rejected 400 (see update_risk_config); file values fall back to defaults.
}

# Keys rejected on write with a pointer to the real consumer (not silently
# dropped): UI edits to these fields must never look like they applied.
_NON_EDITABLE_KEYS: dict[str, str] = {
    "minRiskReward": "quant_nanggroe/agents/risk/agent.py (module constant, agent-level advisory)",
    "maxCorrelatedPositions": "quant_nanggroe/agents/risk/agent.py (module constant, agent-level advisory)",
}

# Per-override key allowlist — same numeric fields as global
_OVERRIDE_KEYS: frozenset[str] = frozenset(_LIMITS.keys())

# A2: known top-level keys (so we can reject unknown ones instead of silently dropping)
_KNOWN_TOP_KEYS: frozenset[str] = frozenset(_DEFAULTS.keys())

# A-G10: known regime vocabulary — market regimes (check_trade docstring) +
# vol regimes (VolRegime enum). A perRegime key outside this set warns as
# "unknown" so typos (e.g. "trendin") cannot silently disable an override.
_KNOWN_REGIMES: frozenset[str] = frozenset({
    "trending", "ranging", "crisis", "bullish", "bearish", "bear_trend", "neutral",
    "low", "normal", "elevated", "high", "extreme",
})

# A-G10: normalized keys observed by get_effective_config, per axis.
# A configured override key that never matches any evaluation warns once.
_SEEN_KEYS: dict[str, set[str]] = {"perSymbol": set(), "perStrategy": set(), "perRegime": set()}
_WARNED_UNUSED_KEYS: set[tuple[str, str]] = set()


def _warn_unused_override_keys(base: dict[str, Any]) -> None:
    """Warn once per configured override key that never matched any evaluation."""
    for axis in ("perSymbol", "perStrategy", "perRegime"):
        section = base.get(axis)
        if not isinstance(section, dict):
            continue
        for key in section:
            norm = _normalize_symbol(str(key)) if axis == "perSymbol" else str(key).lower()
            if norm not in _SEEN_KEYS[axis] and (axis, norm) not in _WARNED_UNUSED_KEYS:
                _WARNED_UNUSED_KEYS.add((axis, norm))
                logger.warning(
                    "risk_config[%s][%s] never matched any evaluated symbol/strategy/regime — "
                    "check for typos or stale keys", axis, key,
                )
            if axis == "perRegime" and str(key).lower() not in _KNOWN_REGIMES \
                    and ("perRegime:unknown", str(key).lower()) not in _WARNED_UNUSED_KEYS:
                _WARNED_UNUSED_KEYS.add(("perRegime:unknown", str(key).lower()))
                logger.warning("risk_config[perRegime][%s] is not a known regime name — override may never apply", key)


def _coerce_override_value(rk: str, rv: Any) -> float:
    """Validate a per-* override's numeric value. Fail-closed: raises ValueError on any error.

    The `_LIMITS` range is a SCHEMA bound — what a field may contain. It is
    deliberately wider than the constitutional ceiling for the TIER 1 keys, and
    checking only the schema range is how a 5% daily loss reached the live
    gate: `_SAFE_CEILINGS` guards only `PUT`, but `_load()` is also reached by
    a hand-edited `risk_config.json` and by every per-symbol/per-strategy/
    per-regime override, and `check_trade` forwards whatever `_load()` returns
    (`manager.py:907-911`). So the ceiling is enforced HERE, on the single path
    that both the UI and the gate read.
    """
    if rk not in _OVERRIDE_KEYS:
        raise ValueError(f"Unknown risk key: {rk}")
    try:
        fv = float(rv)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{rk} must be numeric, got {rv!r}") from exc
    lo, hi = _LIMITS[rk]
    if not (lo <= fv <= hi):
        raise ValueError(f"{rk} must be {lo}..{hi}, got {fv}")
    # Constitutional ceiling applies ONLY to tier-1 keys; tier-2/3 use schema bounds.
    # Tier-1 keys are those that have a Settings `le` bound (the constitutional four).
    if rk in _CONSTITUTIONAL_CEILINGS:
        ceiling = _CONSTITUTIONAL_CEILINGS[rk]
        if fv > ceiling:
            raise ValueError(
                f"{rk}={fv} exceeds its fixed policy ceiling {ceiling}. This is a "
                f"constitutional limit: you may tighten it at runtime, never widen "
                f"it. Widening is the owner's decision and belongs in the Settings "
                f"field, not in the UI or this file."
            )
    return fv


def _load() -> dict[str, Any]:
    """Load + validate + default-fill risk config. Fail-closed: corrupt file → defaults."""
    if not _CONFIG_PATH.exists():
        return dict(_DEFAULTS)
    try:
        data = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        logger.warning("risk_config parse failed: %s — falling back to defaults", e)
        return dict(_DEFAULTS)
    if not isinstance(data, dict):
        logger.warning("risk_config root is not a dict — falling back to defaults")
        return dict(_DEFAULTS)
    out = dict(_DEFAULTS)
    # Reject unknown top-level keys (A2 fail-closed)
    unknown = set(data.keys()) - _KNOWN_TOP_KEYS
    if unknown:
        logger.warning("risk_config has unknown top-level keys %s — ignoring", unknown)
    # Global keys (numeric, validated)
    for k in _LIMITS:
        if k in data:
            try:
                out[k] = _coerce_override_value(k, data[k])
            except ValueError as e:
                logger.warning("risk_config[%s] invalid: %s — using default", k, e)
                # keep default
    # Per-* overrides (dicts of dicts)
    for pk in ("perSymbol", "perStrategy", "perRegime"):
        src = data.get(pk)
        if isinstance(src, dict):
            cleaned: dict[str, dict[str, float]] = {}
            for key, overrides in src.items():
                if not isinstance(overrides, dict):
                    logger.warning("risk_config[%s][%s] not a dict — skipping", pk, key)
                    continue
                inner: dict[str, float] = {}
                for rk, rv in overrides.items():
                    try:
                        inner[rk] = _coerce_override_value(rk, rv)
                    except ValueError as e:
                        logger.warning("risk_config[%s][%s].%s invalid: %s — skipping", pk, key, rk, e)
                if inner:
                    cleaned[str(key)] = inner
            out[pk] = cleaned
        else:
            out[pk] = {}
    # Stamp schema version on read
    out["version"] = SCHEMA_VERSION
    return out


def _save(data: dict[str, Any]) -> None:
    _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    out = dict(data)
    out["version"] = SCHEMA_VERSION  # always stamp current schema on write
    _CONFIG_PATH.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")


def load_risk_config() -> dict[str, Any]:
    """Load risk config for engine use (hot-reload each check)."""
    return _load()


def _normalize_symbol(s: str) -> str:
    """Normalize a trading symbol for override matching.

    Strips broker suffixes and slashes consistently:
    - EURUSD.vxc / EURUSD.vx / EURUSD.VX / EURUSD.VXC → EURUSD
    - EURUSD/C → EURUSD
    - eurUSD   → EURUSD
    """
    import re
    s = s.upper()
    # strip broker suffixes (any of .vx, .vxc, .VX, .VXC, etc.) — only if 3+ trailing chars
    s = re.sub(r"\.(VX|VXC)$", "", s)
    # strip slash and anything after (e.g. EURUSD/C → EURUSD)
    s = s.split("/", 1)[0]
    return s


def get_effective_config(symbol: str | None = None, strategy: str | None = None, regime: str | None = None) -> dict[str, Any]:
    """Effective config for a specific symbol/strategy/regime (global + overrides).

    Delegates to engine/risk/config_loader.load_effective_risk_config which
    contains the identical layering logic (global → perSymbol → perStrategy →
    perRegime) without importing from the API layer. The public response
    contract is unchanged: same JSON fields, same behavior.
    """
    return load_effective_risk_config(symbol=symbol, strategy=strategy, regime=regime)


@router.get("")
def get_risk_config() -> dict[str, Any]:
    return _load()


@router.put("")
def update_risk_config(
    body: dict[str, Any],
    request: Request = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    """PUT /risk-config — strict schema validation. Unknown keys → 400 (A2 fail-closed)."""
    # Fail-closed: an in-process call with no Request at all is an UNPROVEN
    # principal, so it is refused rather than treated as trusted. Over HTTP
    # FastAPI always supplies the Request and the role check below governs.
    # This closes the default-allow hole where `request=None` skipped the gate
    # entirely — the same class as the unguarded reset, filed as P1-6 /
    # SEC-004 in docs/REVIEW_2026.md. Callers that need an unauthenticated
    # in-process path must say so explicitly, not inherit it by omission.
    if request is None:
        raise HTTPException(
            status_code=403,
            detail="Admin role required (refusing an unauthenticated write)",
        )
    _require_admin(request)
    current = _load()
    for k, v in body.items():
        if k == "version":
            # version is auto-stamped on save; reject explicit version writes
            raise HTTPException(status_code=400, detail="version is auto-managed; do not write it")
        if k in _NON_EDITABLE_KEYS:
            # N6: not a live enforcement point — reject loudly, never silently inert.
            raise HTTPException(
                status_code=400,
                detail=f"{k} is not live-editable (enforced at {_NON_EDITABLE_KEYS[k]}); value ignored by the execution path",
            )
        if k in ("perSymbol", "perStrategy", "perRegime"):
            if not isinstance(v, dict):
                raise HTTPException(status_code=400, detail=f"{k} must be dict")
            cleaned: dict[str, dict[str, float]] = {}
            for key, overrides in v.items():
                if not isinstance(overrides, dict):
                    raise HTTPException(status_code=400, detail=f"{k}[{key}] must be dict")
                inner: dict[str, float] = {}
                for rk, rv in overrides.items():
                    if rk not in _OVERRIDE_KEYS:
                        raise HTTPException(status_code=400, detail=f"Unknown risk key: {rk} in {k}[{key}]")
                    try:
                        inner[rk] = _coerce_override_value(rk, rv)
                    except ValueError as e:
                        raise HTTPException(status_code=400, detail=str(e))
                    _persisted_rv = (current.get(k) or {}).get(str(key), {}).get(rk)
                    _check_safe_ceiling(rk, inner[rk], _persisted_rv)
                cleaned[str(key)] = inner
            current[k] = cleaned
            continue
        if k not in _DEFAULTS:
            raise HTTPException(status_code=400, detail=f"Unknown risk key: {k}")
        try:
            fv = _coerce_override_value(k, v)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        _check_safe_ceiling(k, fv, current.get(k))
        current[k] = fv
    _save(current)
    logger.info("risk_config updated: %s", [k for k in body.keys() if k != "version"])
    return {"status": "saved", "config": current}


@router.get("/effective")
def get_effective_risk_config(symbol: str | None = None, strategy: str | None = None, regime: str | None = None) -> dict[str, Any]:
    return get_effective_config(symbol, strategy, regime)


@router.post("/reset")
def reset_risk_config(request: Request = None) -> dict[str, Any]:  # type: ignore[assignment]
    """POST /risk-config/reset — restore `_DEFAULTS`.

    ADMIN-only, exactly like PUT. Reset is not a neutral "back to defaults"
    action: it overwrites an operator's TIGHTENING (e.g. maxDailyLoss 0.005)
    with the looser defaults (0.01 / 0.03), and `constants.py:161-163`
    re-derives KILL_SWITCH_DAILY_PNL / KILL_SWITCH_WEEKLY_PNL /
    KILL_SWITCH_DRAWDOWN_PCT from exactly those three values on the next
    reload. Without this gate any authenticated principal — including a
    VIEWER token — could undo a constitutional limit. See docs/REVIEW_2026.md
    P1-6 / SEC-004.

    Fail-closed: a Request with no role (or no Request at all) → 403, never a
    default-allow. The `request=None` default exists only for in-process
    callers, and there are none; keeping the parameter mirrors PUT.
    """
    if request is not None:
        _require_admin(request)
    else:
        raise HTTPException(
            status_code=403,
            detail="Admin role required (refusing an unauthenticated reset)",
        )
    _save(dict(_DEFAULTS))
    return {"status": "reset", "config": dict(_DEFAULTS)}
