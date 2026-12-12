"""Admission evidence v2: schema, fold structure, recomputability, verdicts.

The gate these tests defend is the one that decides whether a strategy may trade:
schema-v2 out-of-sample evidence, built from >= 3 walk-forward folds, whose
aggregate profit factor can be recomputed from the file's own per-fold numbers.

A file that merely *looks* like evidence is the failure mode: v1 files carried a
single OOS block and a verdict, and the verdict was never checked against the
numbers. Here each test removes one leg — schema, folds, arithmetic, honesty of
the verdict — and asserts the reader refuses.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_oos_evidence_v2", ROOT / "scripts" / "build_oos_evidence_v2.py")
assert SPEC and SPEC.loader
v2 = importlib.util.module_from_spec(SPEC)
sys.modules["build_oos_evidence_v2"] = v2
SPEC.loader.exec_module(v2)

EVIDENCE_DIR = ROOT / "data" / "oos_evidence"


def _fold(index: int, pf: float, trades: int, gp: float, gl: float) -> dict:
    return {
        "index": index,
        "train": {"start_bar": 0, "end_bar": 1000, "bars": 1000, "is_pf_net": 1.2, "is_trades": 40},
        "test": {"start_bar": 1000 + index * 500, "end_bar": 1500 + index * 500, "bars": 500,
                 "oos_pf_net": pf, "oos_trades": trades, "oos_net_pnl": gp - gl,
                 "oos_gross_profit": gp, "oos_gross_loss": gl},
    }


def _payload(**overrides) -> dict:
    folds = [_fold(0, 1.40, 80, 400.0, 285.0), _fold(1, 1.25, 70, 350.0, 280.0),
             _fold(2, 1.30, 60, 300.0, 230.0)]
    gp, gl, trades = 1050.0, 795.0, 210
    payload = {
        "schema": "qna.oos_evidence.v2",
        "strategy": "fixture",
        "symbol": "BTC-USD",
        "execution_model": {"entry_convention": "next_bar_open"},
        "data_source": {
            "sha256": "0" * 64, "venue_provenance": "VERIFIED",
            "authenticity_verdict": "CLEAN", "admission_eligible": True,
        },
        "folds": folds,
        "aggregate": {
            "oos_pf_net": round(gp / gl, 6), "oos_pf_gross": 1.4, "oos_trades": trades,
            "oos_net_pnl": gp - gl, "oos_gross_profit": gp, "oos_gross_loss": gl,
            "win_rate": 0.5, "is_pf_net": 1.2, "walk_forward_efficiency": 1.1,
            "min_fold_pf_net": 1.25, "max_fold_pf_net": 1.40,
        },
        "admission_decision": "GATE_PASSED",
        "verdict": "GATE_PASSED",
    }
    payload.update(overrides)
    return payload


def test_a_well_formed_v2_file_is_admissible():
    assert v2.validate_evidence(_payload()) == []
    assert v2.admission_allows(_payload()) is True


def test_same_bar_fill_is_refused():
    p = _payload(execution_model={"entry_convention": "same_bar_close"})
    assert any("next_bar_open" in problem for problem in v2.validate_evidence(p))


def test_v1_schema_is_refused():
    p = _payload(schema="qna.oos_evidence.v1")
    assert v2.validate_evidence(p)
    assert v2.admission_allows(p) is False


def test_two_folds_are_not_walk_forward():
    p = _payload()
    p["folds"] = p["folds"][:2]
    p["aggregate"]["oos_trades"] = 150
    assert any("folds" in problem for problem in v2.validate_evidence(p))
    assert v2.admission_allows(p) is False


def test_aggregate_pf_must_be_recomputable_from_per_fold_numbers():
    p = _payload()
    p["aggregate"]["oos_pf_net"] = 2.5  # claimed, not earned
    assert any("recomputable" in problem for problem in v2.validate_evidence(p))


def test_verdict_cannot_claim_pass_below_the_gate():
    p = _payload()
    p["aggregate"]["oos_trades"] = 120  # below MIN_OOS_TRADES
    for f in p["folds"]:
        f["test"]["oos_trades"] = 40
    problems = v2.validate_evidence(p)
    assert any("GATE_PASSED" in problem for problem in problems)
    assert v2.admission_allows(p) is False


def test_non_finite_fold_is_refused():
    p = _payload()
    p["folds"][1]["test"]["oos_pf_net"] = math.inf
    assert any("finite" in problem for problem in v2.validate_evidence(p))


@pytest.mark.parametrize("path", sorted(EVIDENCE_DIR.glob("*.json")), ids=lambda p: p.stem)
def test_committed_evidence_is_refused_for_unproven_data(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema"] == "qna.oos_evidence.v2"
    assert len(payload["folds"]) >= 3
    problems = v2.validate_evidence(payload)
    assert any("sha256" in p or "not admission eligible" in p for p in problems)
    assert v2.admission_allows(payload) is False
    assert payload["verdict"] == payload["admission_decision"]


def test_no_committed_file_claims_a_pass_it_did_not_earn():
    for path in EVIDENCE_DIR.glob("*.json"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload["admission_decision"] == "GATE_PASSED":
            assert v2.admission_allows(payload), path.name
