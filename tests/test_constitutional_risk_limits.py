"""G-15 — the constitution must say the same thing the code does.

`CANONICAL.md` §3 called every risk limit constitutional while
`quant_nanggroe/engine/risk/constants.py` reloaded most of them from
`config/risk_config.json` at runtime, and `_parse_limit` accepted any finite
non-negative number. The `ge`/`le` bounds in `settings.py` constrained the
*setting object*; nothing constrained the file.

That is the same defect class the permission gate avoids by hard-coding its
thresholds (`trading_permission.py:8-11`): a safety ceiling must not be movable
by the same interface that moves the limits it guards.

The resolution is two-tier, not one thing:

* **Constitutional** (maxRiskPerTrade, maxDailyLoss, maxWeeklyLoss,
  maxDrawdown) — a fixed policy ceiling read from the `le` bound on the
  matching Settings field. Tightenable at runtime; never widenable below the
  Settings layer.
* **Operator-tunable** (maxPositionSize, maxLeverage, maxDailyTrades) —
  genuinely editable both ways. Calling these constitutional was never true,
  and the doc must not say so.

Every test below pins observable behavior — what the gate enforces and what the
API accepts — not the presence of a particular line of code.
"""

from __future__ import annotations

import importlib
import json
import math
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[1]


# ── helpers ────────────────────────────────────────────────────────────────


def _load_constants_with_config(config: dict, tmp_path: Path):
    """Import `constants` fresh against a synthetic `config/risk_config.json`.

    Mirrors what an operator's file actually does: `constants.py` resolves the
    path relative to itself and to the cwd, so the scratch tree + chdir is how
    the module is made to observe a specific file. Follows the convention in
    `tests/test_risk_limit_fail_closed.py`.
    """
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "risk_config.json").write_text(json.dumps(config), encoding="utf-8")

    for name in list(sys.modules):
        if name == "quant_nanggroe.engine.risk.constants":
            del sys.modules[name]

    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        return importlib.import_module("quant_nanggroe.engine.risk.constants")
    finally:
        os.chdir(cwd)
        # Restore the canonical module for every later test in this file.
        del sys.modules["quant_nanggroe.engine.risk.constants"]
        importlib.import_module("quant_nanggroe.engine.risk.constants")


@pytest.fixture()
def route(tmp_path, monkeypatch):
    """The risk_config route with its file redirected into a scratch dir.

    `_CONFIG_PATH` is module-level, so the redirect has to happen on the module
    itself; monkeypatch restores it. Nothing touches the operator's real
    `config/risk_config.json`.
    """
    import quant_nanggroe.api.routes.risk_config as risk_config

    monkeypatch.setattr(risk_config, "_CONFIG_PATH", tmp_path / "risk_config.json")
    return risk_config


class _AdminRequest:
    """Stand-in for the Request FastAPI injects, carrying an ADMIN role.

    `update_risk_config` is fail-closed since P1-6: an in-process call with
    no Request is refused, so the write-path tests below must present a real
    principal rather than inherit trust by omission.
    """

    def __init__(self, role):
        self.state = type("S", (), {"user_role": role})()


def _put(rc, body: dict, role=None):
    from quant_nanggroe.security.auth import UserRole

    return rc.update_risk_config(
        dict(body), request=_AdminRequest(role or UserRole.ADMIN)
    )


# ── 1. the constitutional ceiling is real, and it binds ────────────────────


def test_a_file_cannot_widen_a_constitutional_limit_past_its_ceiling(tmp_path):
    """The load-bearing case: `maxDrawdown` is the one constitutional key whose
    schema range (0.05-0.30) is WIDER than its ceiling (0.20).

    Before the fix `_parse_limit` accepted 0.25 and the gate then enforced a
    25% drawdown — looser than the owner approved — with no error anywhere.
    """
    constants = _load_constants_with_config({"maxDrawdown": 0.25}, tmp_path)

    assert constants.MAX_DRAWDOWN_PCT == pytest.approx(0.10), (
        "a hand-edited risk_config.json widened a constitutional limit past its "
        "ceiling; the gate is now enforcing a looser drawdown than the owner set"
    )


def test_the_whole_file_is_abandoned_when_one_key_exceeds_the_ceiling(tmp_path):
    """All-or-nothing still holds, now for the ceiling rule as well as for NaN.

    Applying a good key while rejecting a bad one leaves a limit set that never
    existed as a coherent whole — the torn-commit defect this function was
    already written to prevent.
    """
    constants = _load_constants_with_config(
        {"maxDrawdown": 0.25, "maxDailyLoss": 0.03}, tmp_path
    )

    assert constants.MAX_DRAWDOWN_PCT == pytest.approx(0.10)
    # 0.03 is a legitimate tightening and would have been applied — the proof
    # that the file was discarded wholesale rather than key-by-key.
    assert constants.MAX_DAILY_LOSS == pytest.approx(0.02), (
        "a rejected key must abort the entire load, leaving constitutional "
        "defaults rather than a torn half-applied limit set"
    )


def test_tightening_a_constitutional_limit_is_still_honoured(tmp_path):
    """A ceiling must not become a floor.

    Refusing everything is indistinguishable, from outside, to a correct guard.
    Lowering a constitutional limit is a legitimate risk reduction and must
    reach the gate — including the kill-switch threshold derived from it.
    """
    constants = _load_constants_with_config(
        {"maxDailyLoss": 0.01, "maxWeeklyLoss": 0.015}, tmp_path
    )

    assert constants.MAX_DAILY_LOSS == pytest.approx(0.01)
    assert constants.MAX_WEEKLY_LOSS == pytest.approx(0.015)
    # The 80% early-warning buffer must follow the tightened limit, not a
    # stale one — a kill switch armed at the old threshold would fire late.
    assert constants.KILL_SWITCH_DAILY_PNL == pytest.approx(-0.008)
    assert constants.KILL_SWITCH_WEEKLY_PNL == pytest.approx(-0.012)


def test_the_ceiling_is_read_from_settings_not_hardcoded_here(tmp_path):
    """The ceiling must not be a second, silently-drifting copy of the bound.

    If `_CONSTITUTIONAL_CEILINGS` restated `le=5.0` as a literal, changing the
    Settings bound would leave the enforcement behind — exactly the drift this
    reads the field to prevent. Asserted against the live field metadata.
    """
    import quant_nanggroe.engine.risk.constants as constants
    from quant_nanggroe.config.settings import Settings

    for field_name, key in (
        ("risk_max_per_trade", "maxRiskPerTrade"),
        ("risk_max_daily_loss", "maxDailyLoss"),
        ("risk_max_weekly_loss", "maxWeeklyLoss"),
        ("risk_max_drawdown", "maxDrawdown"),
    ):
        upper = None
        for constraint in Settings.model_fields[field_name].metadata:
            if getattr(constraint, "le", None) is not None:
                upper = float(constraint.le) / 100.0
                break
        assert upper is not None, f"{field_name} declares no `le` ceiling"
        assert constants._CONSTITUTIONAL_CEILINGS[key] == pytest.approx(upper), (
            f"{key} ceiling {constants._CONSTITUTIONAL_CEILINGS[key]} has drifted "
            f"from the Settings bound {upper}"
        )


# ── 2. the prior fail-closed fix is not regressed ──────────────────────────


@pytest.mark.parametrize(
    "key, bad",
    [
        ("maxDailyLoss", float("nan")),
        ("maxDailyLoss", float("inf")),
        ("maxDailyLoss", -0.5),
        ("maxLeverage", "not-a-number"),
    ],
)
def test_unusable_limits_are_still_refused(tmp_path, key, bad):
    """`_parse_limit` must keep raising on NaN/infinite/negative/non-numeric.

    `float("nan")` is truthy and every ordered comparison against it is False,
    so a NaN limit silently disarms the daily kill switch. This behaviour
    predates the ceiling work and must survive it.
    """
    constants = _load_constants_with_config({key: bad}, tmp_path)

    values = {
        "MAX_DAILY_LOSS": constants.MAX_DAILY_LOSS,
        "MAX_WEEKLY_LOSS": constants.MAX_WEEKLY_LOSS,
        "MAX_DRAWDOWN_PCT": constants.MAX_DRAWDOWN_PCT,
        "MAX_LEVERAGE": constants.MAX_LEVERAGE,
    }
    for name, value in values.items():
        assert math.isfinite(value) and value >= 0, f"{name}={value!r} is unusable"

    # The kill switch must still arm below the constitutional daily limit.
    assert abs(constants.KILL_SWITCH_DAILY_PNL) < constants.MAX_DAILY_LOSS
    assert abs(constants.KILL_SWITCH_DAILY_PNL) > 0


# ── 3. the write paths honour the same ceiling ──────────────────────────────


def test_a_ui_write_above_the_constitutional_ceiling_is_rejected(route):
    """PUT may not park a constitutional key above its ceiling."""
    with pytest.raises(HTTPException) as exc:
        _put(route, {"maxDrawdown": 0.25})

    assert exc.value.status_code == 400
    assert "ceiling" in str(exc.value.detail), str(exc.value.detail)


def test_a_hand_edited_file_above_the_ceiling_is_not_reported_as_effective(route):
    """The read path enforces the ceiling too — this is the bypass.

    `_load()` is reached by `GET /risk-config` and, more importantly, by
    `check_trade`, which forwards whatever `_load()` returns straight to the
    live gate (`manager.py:907-911`). A file that a hand edit or an older
    release put above the ceiling must read back as the default, not as the
    value it claims.
    """
    route._CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    route._CONFIG_PATH.write_text(
        json.dumps({"version": 1, "maxDrawdown": 0.25}), encoding="utf-8"
    )

    effective = route.get_effective_config(symbol="EURUSD", strategy="ensemble")

    assert effective["maxDrawdown"] == pytest.approx(0.10), (
        "the effective config reported a drawdown limit the gate should never "
        "enforce; check_trade forwards this value to the execution gate"
    )


def test_a_per_symbol_override_cannot_smuggle_a_limit_past_the_ceiling(route):
    """Overrides are a nesting trick, not an exemption.

    `get_effective_config` layers per-symbol over global and `check_trade`
    forwards the result, so an override that skipped the ceiling would be a
    wider limit by another name. The override must land on the ceiling.
    """
    route._CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    route._CONFIG_PATH.write_text(
        json.dumps(
            {
                "version": 1,
                "perSymbol": {"EURUSD": {"maxDrawdown": 0.25}},
            }
        ),
        encoding="utf-8",
    )

    effective = route.get_effective_config(symbol="EURUSD")

    assert effective["maxDrawdown"] == pytest.approx(0.10), (
        "a per-symbol override raised a constitutional limit above its ceiling"
    )


def test_a_tightening_ui_write_is_accepted_and_persisted(route):
    """The ceiling must not make the field read-only."""
    result = _put(route, {"maxDailyLoss": 0.01})

    assert result["status"] == "saved"
    assert result["config"]["maxDailyLoss"] == pytest.approx(0.01)
    assert route._load()["maxDailyLoss"] == pytest.approx(0.01)


# ── 4. operator-tunable limits really are operator-tunable ─────────────────


@pytest.mark.parametrize(
    "key, value",
    [
        ("maxLeverage", 5.0),
        ("maxPositionSize", 0.25),
        ("maxDailyTrades", 12),
    ],
)
def test_operator_tunable_limits_still_move_in_both_directions(route, key, value):
    """The tier-2 dials must not have been frozen by the ceiling work.

    These three have no fixed-policy ceiling. They are exposure and throughput
    settings, and the UI is their legitimate control surface. A change that made
    every limit immutable would satisfy "constitutional" by making the operator
    unable to reduce risk either — which is not the property being asked for.
    """
    result = _put(route, {key: value})

    assert result["status"] == "saved"
    assert result["config"][key] == pytest.approx(value)
    assert route._load()[key] == pytest.approx(value)


def test_tier_2_limits_are_not_in_the_constitutional_ceiling_map():
    """The ceiling map must contain the constitutional keys and only those.

    A tier-2 key listed here would silently become un-widenable, which would
    make the map the single source of the classification and let the doc drift
    away from it.
    """
    from quant_nanggroe.engine.risk.constants import _CONSTITUTIONAL_CEILINGS

    assert set(_CONSTITUTIONAL_CEILINGS) == {
        "maxRiskPerTrade",
        "maxDailyLoss",
        "maxWeeklyLoss",
        "maxDrawdown",
    }

# ── 6. the risk-config WRITE surface is ADMIN-only, fail-closed ────────────
#     P1-6 / SEC-004 (docs/REVIEW_2026.md:183-186).


@pytest.mark.parametrize("role", ["viewer", "trader", "analyst"])
def test_a_non_admin_cannot_widen_a_constitutional_limit(route, role):
    """A VIEWER token must not be able to push maxDailyLoss back up."""
    from quant_nanggroe.security.auth import UserRole

    route._save({"maxDailyLoss": 0.005})  # operator tightened it first

    with pytest.raises(HTTPException) as exc:
        _put(route, {"maxDailyLoss": 0.04}, role=UserRole(role))

    assert exc.value.status_code == 403
    assert "Admin" in str(exc.value.detail)
    # And crucially: the tightening SURVIVED. A refused write must not leave
    # the loosened value in place.
    assert route._load()["maxDailyLoss"] == pytest.approx(0.005)


def test_a_non_admin_cannot_reset_the_limits(route):
    """The escalation that mattered: reset wrote _DEFAULTS over a tightening,
    and `constants.py:161-163` re-derives the kill-switch P&L thresholds from
    exactly those three keys on the next reload."""
    from quant_nanggroe.security.auth import UserRole

    route._save({"maxDailyLoss": 0.005, "maxWeeklyLoss": 0.01})

    with pytest.raises(HTTPException) as exc:
        route.reset_risk_config(request=_AdminRequest(UserRole.VIEWER))

    assert exc.value.status_code == 403
    assert route._load()["maxDailyLoss"] == pytest.approx(0.005)
    assert route._load()["maxWeeklyLoss"] == pytest.approx(0.01)


@pytest.mark.parametrize("call", ["put", "reset"])
def test_an_absent_request_fails_closed_rather_than_defaulting_to_allow(route, call):
    """The default-allow hole: `request=None` used to skip the role check
    entirely. An unproven principal must be refused, not trusted by omission."""
    if call == "put":
        with pytest.raises(HTTPException) as exc:
            route.update_risk_config({"maxDailyLoss": 0.02}, request=None)
    else:
        with pytest.raises(HTTPException) as exc:
            route.reset_risk_config(request=None)

    assert exc.value.status_code == 403


def test_an_admin_may_still_reset(route):
    """The gate must refuse without freezing: an ADMIN reset still works."""
    from quant_nanggroe.security.auth import UserRole

    route._save({"maxDailyLoss": 0.005})

    result = route.reset_risk_config(request=_AdminRequest(UserRole.ADMIN))

    assert result["status"] == "reset"
    assert result["config"]["maxDailyLoss"] == pytest.approx(route._DEFAULTS["maxDailyLoss"])


def test_the_permission_thresholds_are_not_reachable_through_risk_config(route):
    """TASK 3: `trading_permission.py:8-10` keeps its thresholds as module
    constants precisely so this interface cannot move them. Proved by
    rejection, not by the absence of a crash — a silently-accepted key would
    look identical to a refused one from the UI."""
    for key in ("minOosProfitFactor", "minOosTrades", "min_oos_profit_factor"):
        with pytest.raises(HTTPException) as exc:
            _put(route, {key: 1})
        assert exc.value.status_code == 400
        assert "Unknown risk key" in str(exc.value.detail)

        with pytest.raises(HTTPException) as exc:
            _put(route, {"perSymbol": {"EURUSD": {key: 1}}})
        assert exc.value.status_code == 400
        assert "Unknown risk key" in str(exc.value.detail)


# ── 5. the document must agree with the code ───────────────────────────────


def test_canonical_section_3_cites_lines_that_say_what_it_claims():
    """Every `file:line` in §3 must resolve to a line naming that symbol.

    `CANONICAL.md` §6 requires it: the file is hand-written and must agree with
    the code it describes, which is the whole reason it cites lines. A citation
    that has drifted after a refactor is exactly the failure this catches —
    and the one that would have left §3 describing a `constants.py` that no
    longer exists.
    """
    canonical = (REPO_ROOT / "CANONICAL.md").read_text(encoding="utf-8")
    start = canonical.index("## 3. Constitutional risk limits")
    end = canonical.index("## 4. Kill switch")
    section = canonical[start:end]

    # (symbol the doc names, the citation it gives, the line that must contain it)
    citations = [
        ("MAX_RISK_PER_TRADE", 419, "MAX_RISK_PER_TRADE"),
        ("MAX_DAILY_LOSS_PCT", 411, "MAX_DAILY_LOSS_PCT"),
        ("MAX_WEEKLY_LOSS_PCT", 412, "MAX_WEEKLY_LOSS_PCT"),
        ("MAX_DRAWDOWN_PCT", 413, "MAX_DRAWDOWN_PCT"),
        ("MIN_RISK_REWARD", 316, "MIN_RISK_REWARD"),
        ("MAX_CORRELATED_POSITIONS", 318, "MAX_CORRELATED_POSITIONS"),
        ("_CONSTITUTIONAL_CEILINGS", 67, "_CONSTITUTIONAL_CEILINGS"),
        ("_settings_upper_bound", 45, "def _settings_upper_bound"),
    ]
    route_lines = (
        (REPO_ROOT / "quant_nanggroe" / "api" / "routes" / "risk_config.py")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    lines = (
        (REPO_ROOT / "quant_nanggroe" / "engine" / "risk" / "constants.py")
        .read_text(encoding="utf-8")
        .splitlines()
    )

    for symbol, cited, needle in citations:
        assert needle in lines[cited - 1], (
            f"CANONICAL.md §3 cites {symbol} at constants.py:{cited}, but that "
            f"line does not define it — the citation has drifted from the code"
        )
        assert f"constants.py:{cited}`" in section, (
            f"constants.py:{cited} is not actually cited in §3, so the section "
            f"points at a line that no longer supports its claim"
        )


def test_canonical_section_3_no_longer_calls_a_tunable_value_constitutional():
    """The original defect, pinned at the document.

    §3 previously opened with a single table of "constitutional" limits that
    included `MAX_LEVERAGE`, `MAX_POSITION_SIZE_PCT` and `MAX_DAILY_TRADES` —
    values the UI can move. The section must now name those as
    operator-tunable, or the code and the policy document contradict each
    other again.
    """
    canonical = (REPO_ROOT / "CANONICAL.md").read_text(encoding="utf-8")
    section = canonical[
        canonical.index("## 3. Constitutional risk limits") : canonical.index(
            "## 4. Kill switch"
        )
    ]

    assert "Operator-tunable" in section, (
        "§3 must state plainly which limits are fixed policy and which are "
        "operator-tunable runtime configuration"
    )
    # The known-divergence paragraph that recorded this as unresolved is gone:
    # leaving it would tell the reader the defect is still open.
    assert "Known divergence, not yet resolved" not in section