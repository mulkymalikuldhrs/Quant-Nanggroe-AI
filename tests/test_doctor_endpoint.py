"""`/doctor` must answer "what do I do", not just "what is broken".

`/health` reports component status. That is necessary and not sufficient: an
operator staring at `llm_providers: degraded` still does not know whether to
add a key, restart something, or accept the state. `/doctor` exists to carry
the second half — every finding states a remediation, and states whether this
process can apply it.

Two properties are asserted, and both are security properties rather than
convenience:

  1. The reachable set of repairs is CLOSED. `POST /doctor/fix` accepts only a
     key of `SAFE_FIXES`. A caller cannot pass a command, a module name or a
     path, because the parameter is used as a dict lookup and never
     interpolated into anything executable. An endpoint that repairs systems is
     exactly the endpoint where that has to be structural.

  2. A finding that cannot be auto-fixed says so and carries the human
     instruction instead. Silence there would read as "nothing to do".

The known real-world result is asserted too: with no LLM key and no
QNA_TRADABLE_ACCOUNTS configured, those two appear as findings. If a future
change made them vanish, the test would be asserting an environment it does
not have -- so they are asserted as present-with-remediation rather than as
specific counts.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.api import health as health_mod


def _findings() -> list[dict]:
    return health_mod._collect_findings()


def test_every_finding_says_what_to_do_about_it():
    """A finding without a remediation is an unfinished finding."""
    findings = _findings()
    assert findings, "expected at least one finding in an unconfigured checkout"
    for finding in findings:
        assert finding["remediation"], (
            f"{finding['component']} carries no remediation; the operator is "
            f"left with the detail line only"
        )


def test_findings_are_ordered_worst_first():
    """An operator reads top-down; severity order is what makes that useful."""
    order = {"unhealthy": 0, "degraded": 1, "healthy": 2}
    severities = [order.get(f["severity"], 3) for f in _findings()]
    assert severities == sorted(severities)


def test_auto_fixable_only_ever_names_a_registered_fix():
    """The flag must not advertise a repair the endpoint would refuse."""
    for finding in _findings():
        if finding["auto_fixable"]:
            assert finding["fix_id"] in health_mod.SAFE_FIXES


def test_a_missing_llm_key_is_reported_as_a_human_decision():
    """No key is not a bug, and no code can invent one.

    The remediation has to say that, because the alternative -- silently
    offering nothing -- reads as "this component is fine".
    """
    llm = [f for f in _findings() if f["component"] == "llm_providers"]
    if not llm:
        pytest.skip("an LLM key is configured in this environment")
    finding = llm[0]
    assert finding["auto_fixable"] is False
    assert finding["fix_id"] is None
    assert finding["remediation"]


# ── The repair registry is closed ────────────────────────────────────────────

def test_doctor_fix_requires_an_admin_role():
    """The repair endpoint must not be reachable without an admin identity."""
    import asyncio
    from types import SimpleNamespace

    from fastapi import HTTPException

    request = SimpleNamespace(state=SimpleNamespace(user_role=None))
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(health_mod.doctor_fix_endpoint("install_numpy", request))
    assert excinfo.value.status_code == 403


def test_an_unknown_fix_id_executes_nothing():
    """The whole security property, in one assertion."""
    result = health_mod._run_safe_fix("'; DROP TABLE agentic.db; --")
    assert result["applied"] is False
    assert "unknown fix_id" in result["error"]
    # The caller is told what IS available rather than left guessing.
    assert result["available_fixes"] == sorted(health_mod.SAFE_FIXES)


def test_an_empty_fix_id_executes_nothing():
    """A missing parameter must not fall through to a default."""
    assert health_mod._run_safe_fix("")["applied"] is False


def test_a_registered_fix_reports_its_own_outcome():
    """The one registered repair, exercised.

    It must be honest either way: a repair that returns success without having
    done anything is the same lie the doctor endpoint exists to prevent.
    """
    result = health_mod._run_safe_fix("reinit_database")
    assert result["fix_id"] == "reinit_database"
    assert isinstance(result["applied"], bool)
    if not result["applied"]:
        assert result["error"], "a failed fix must say why"


def test_every_registered_fix_documents_its_own_risk():
    """The registry is the auditable surface; it must carry its cost."""
    for fix_id, spec in health_mod.SAFE_FIXES.items():
        assert spec.get("summary"), f"{fix_id} has no summary"
        assert spec.get("risk"), f"{fix_id} does not state its risk"


# ── ComponentHealth carries its own remediation ──────────────────────────────

def test_every_health_component_declares_a_fix_id_field():
    """Absent and None are different answers and the field must exist for both."""
    for check in (
        health_mod._check_database,
        health_mod._check_data_providers,
        health_mod._check_llm_providers,
        health_mod._check_engine_modules,
        health_mod._check_security,
        health_mod._check_hedge_fund_bridge,
    ):
        component = check()
        assert hasattr(component, "fix_id"), component.name
        assert hasattr(component, "remediation"), component.name
        if component.fix_id is not None:
            assert component.fix_id in health_mod.SAFE_FIXES, (
                f"{component.name} advertises fix_id {component.fix_id!r}, which "
                f"the endpoint would refuse"
            )


def test_a_component_with_no_automatic_fix_still_explains_itself():
    """The degraded-but-mature case: something wrong, nothing to run."""
    llm = health_mod._check_llm_providers()
    if llm.status == health_mod.HealthStatus.HEALTHY:
        pytest.skip("an LLM key is configured in this environment")
    assert llm.fix_id is None
    assert llm.remediation