"""Monthly Council — 50 roles monthly review driver.

Thin driver over existing machinery. 50 specialized roles covering the full
trading system lifecycle. Works in --dry-run mode with simulated verdicts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from quant_nanggroe.engine.agentic.committee.vote_chamber import (
    VoteChamber,
    resolve_committee_threshold,
)
from quant_nanggroe.engine.agentic.self_improvement import (
    SelfImprovementOrchestrator,
    build_orchestrator_from_pipeline,
)

# Reuse existing components
from quant_nanggroe.engine.analytics.self_eval import (
    DEFAULT_STATE_PATH,
    api_payload,
    read_state,
)

# 50 specialized roles for monthly council
MONTHLY_ROLES = [
    # Core Strategy Review (8)
    ("strategy_architect", "Strategy Architect", "Strategy design, logic soundness, edge validity"),
    ("alpha_researcher", "Alpha Researcher", "Signal quality, factor exposure, decay detection"),
    ("regime_classifier", "Regime Classifier", "Regime detection accuracy, transition handling"),
    ("position_sizer", "Position Sizer", "Kelly sizing, risk parity, concentration limits"),
    ("risk_budget_allocator", "Risk Budget Allocator", "Risk budget allocation across strategies"),
    ("correlation_monitor", "Correlation Monitor", "Cross-strategy correlation, tail dependence"),
    ("drawdown_controller", "Drawdown Controller", "Max drawdown limits, recovery dynamics"),
    ("tail_risk_analyst", "Tail Risk Analyst", "Extreme event preparation, stress scenarios"),
    
    # Execution & Microstructure (7)
    ("execution_quality_auditor", "Execution Quality Auditor", "Fill rates, slippage, implementation shortfall"),
    ("market_impact_modeler", "Market Impact Modeler", "Square-root law, temporary/permanent impact"),
    ("liquidity_analyst", "Liquidity Analyst", "Order book depth, spread dynamics, toxicity"),
    ("timing_optimizer", "Timing Optimizer", "Entry/exit timing, VWAP/TWAP benchmarking"),
    ("venue_analyst", "Venue Analyst", "Exchange selection, routing, fragmentation"),
    ("fee_optimizer", "Fee Optimizer", "Maker/taker optimization, rebate capture"),
    ("counterparty_risk_officer", "Counterparty Risk Officer", "Broker/venue credit risk, segregation"),
    
    # Data & Infrastructure (6)
    ("data_quality_guardian", "Data Quality Guardian", "OHLCV integrity, gaps, adjustments, splits"),
    ("lookahead_auditor", "Lookahead Auditor", "Temporal leakage, survivorship bias, forward fill"),
    ("infrastructure_reliability_engineer", "Infrastructure Reliability Engineer", "Uptime, latency, failover, disaster recovery"),
    ("model_registry_curator", "Model Registry Curator", "Model versioning, lineage, reproducibility"),
    ("feature_store_steward", "Feature Store Steward", "Feature freshness, drift, schema evolution"),
    ("pipeline_observability_lead", "Pipeline Observability Lead", "Metrics, traces, alerts, SLOs"),
    
    # Research & Development (7)
    ("research_methodologist", "Research Methodologist", "Experimental design, p-hacking prevention, multiple testing"),
    ("walk_forward_validator", "Walk-Forward Validator", "Purged K-fold, embargo gaps, OOS integrity"),
    ("overfitting_detector", "Overfitting Detector", "In-sample/out-of-sample gap, complexity penalties"),
    ("hyperparameter_governor", "Hyperparameter Governor", "Search space, validation protocol, selection bias"),
    ("ensemble_architect", "Ensemble Architect", "Diversity, weighting, stacking, meta-learning"),
    ("alternative_data_curator", "Alternative Data Curator", "Data licensing, quality, signal extraction"),
    ("backtest_realism_engineer", "Backtest Realism Engineer", "Transaction costs, latency, partial fills"),
    
    # Governance & Compliance (6)
    ("constitution_guardian", "Constitution Guardian", "Risk limits, position limits, kill switches"),
    ("audit_trail_keeper", "Audit Trail Keeper", "Decision logs, parameter changes, approvals"),
    ("regulatory_liaison", "Regulatory Liaison", "Reporting obligations, rule changes, examinations"),
    ("model_risk_officer", "Model Risk Officer", "Model validation, independent review, challenger models"),
    ("operational_risk_manager", "Operational Risk Manager", "Process failures, key person risk, BCP"),
    ("ethics_compliance_officer", "Ethics Compliance Officer", "Conflicts, insider trading, market manipulation"),
    
    # Portfolio & Capital (6)
    ("capital_allocator", "Capital Allocator", "Strategy capacity, capital efficiency, scaling"),
    ("factor_neutrality_engineer", "Factor Neutrality Engineer", "Style neutrality, beta control, factor timing"),
    ("benchmark_analyst", "Benchmark Analyst", "Appropriate benchmarks, attribution, peer comparison"),
    ("tax_efficiency_optimizer", "Tax Efficiency Optimizer", "Tax-loss harvesting, holding periods, jurisdiction"),
    ("liquidity_manager", "Liquidity Manager", "Cash buffers, redemption risk, funding costs"),
    ("performance_attribution_lead", "Performance Attribution Lead", "Brinson, factor, security selection"),
    
    # Technology & Innovation (5)
    ("ml_platform_architect", "ML Platform Architect", "Training serving, monitoring, drift detection"),
    ("quant_library_maintainer", "Quant Library Maintainer", "Numerical stability, performance, testing"),
    ("cloud_cost_optimizer", "Cloud Cost Optimizer", "Compute, storage, network optimization"),
    ("security_architect", "Security Architect", "Secrets, encryption, access control, pentesting"),
    ("innovation_scout", "Innovation Scout", "New techniques, papers, vendor evaluation"),
    
    # Meta & Synthesis (5)
    ("council_chair", "Council Chair", "Agenda setting, consensus building, dissent capture"),
    ("devils_advocate", "Devil's Advocate", "Challenge consensus, stress test assumptions"),
    ("institutional_memory_keeper", "Institutional Memory Keeper", "Historical decisions, lessons learned, patterns"),
    ("strategic_planner", "Strategic Planner", "Quarterly/annual roadmap, resource allocation"),
    ("external_review_coordinator", "External Review Coordinator", "Third-party audits, academic partnerships"),
]


def prompt_hash(role: str, prompt: str) -> str:
    """Hash of role + prompt for reproducibility."""
    return hashlib.sha256(f"{role}:{prompt}".encode()).hexdigest()[:16]


def load_evidence() -> dict[str, Any]:
    """Load all available evidence for the monthly council."""
    evidence = {}
    
    # Self-eval
    try:
        state = read_state(DEFAULT_STATE_PATH, missing_ok=True)
        evidence["self_eval_state"] = state or {"available": False}
    except Exception as e:
        evidence["self_eval_state"] = {"error": str(e), "available": False}
    
    try:
        payload = api_payload(DEFAULT_STATE_PATH, now=datetime.now(timezone.utc))
        evidence["self_eval_payload"] = payload
    except Exception as e:
        evidence["self_eval_payload"] = {"error": str(e), "available": False}
    
    # Self-improvement state
    si_path = Path("data/self_improvement_state.json")
    if si_path.exists():
        try:
            evidence["self_improvement"] = json.loads(si_path.read_text())
            evidence["self_improvement"]["available"] = True
        except Exception as e:
            evidence["self_improvement"] = {"error": str(e), "available": False}
    else:
        evidence["self_improvement"] = {"available": False}
    
    # Walk-forward
    wf_path = Path("data/walk_forward_registry_prefix_fix.json")
    if wf_path.exists():
        evidence["walk_forward"] = {"available": True, "path": str(wf_path)}
    else:
        evidence["walk_forward"] = {"available": False}
    
    # Strategy eval DB
    eval_db = Path("data/strategy_eval.db")
    if eval_db.exists():
        evidence["strategy_eval_db"] = {"available": True, "path": str(eval_db)}
    else:
        evidence["strategy_eval_db"] = {"available": False}
    
    # Readiness
    ready_path = Path("data/readiness.json")
    if ready_path.exists():
        evidence["readiness"] = {"available": True, "path": str(ready_path)}
    else:
        evidence["readiness"] = {"available": False}
    
    # Committee/vote chamber config
    evidence["vote_chamber_config"] = {
        "quorum": 3,
        "confidence_threshold": 0.65,
        "veto_powers": ["risk_officer"],
        "available": True,
    }
    
    # Paper trades
    paper_path = Path("data/paper_trades.csv")
    if paper_path.exists():
        evidence["paper_trades"] = {"available": True, "path": str(paper_path)}
    else:
        evidence["paper_trades"] = {"available": False}
    
    # Agentic DB
    agentic_db = Path("data/agentic.db")
    if agentic_db.exists():
        evidence["agentic_db"] = {"available": True, "path": str(agentic_db)}
    else:
        evidence["agentic_db"] = {"available": False}
    
    return evidence


def role_prompt(role_id: str, role_name: str, focus: str) -> str:
    """Generate the prompt for a specific role."""
    return f"""You are {role_name}. Monthly Council Role. Focus: {focus}.

Review the provided evidence and deliver a verdict:
- verdict: "ok" | "concern" | "critical" | "insufficient_data"
- reasoning: concise, evidence-backed, specific to your domain
- evidence_read: list of evidence keys you consulted
- confidence: 0.0-1.0
- recommendations: list of actionable items (max 3)

Return JSON only."""


def run_role(role_id: str, role_name: str, focus: str, evidence: dict, dry_run: bool) -> dict:
    """Run a single monthly council role."""
    prompt = role_prompt(role_id, role_name, focus)
    p_hash = prompt_hash(role_id, prompt)
    
    if dry_run:
        available_evidence = [k for k, v in evidence.items() if v.get("available", True) and "error" not in v]
        
        if not available_evidence:
            verdict = "insufficient_data"
            reasoning = "No evidence sources available in dry-run mode"
            confidence = 0.0
            recommendations = []
        else:
            verdict = "insufficient_data"
            reasoning = f"Dry-run simulation: {role_name} would review {len(available_evidence)} evidence sources ({', '.join(available_evidence[:3])}{'...' if len(available_evidence) > 3 else ''})"
            confidence = 0.25
            recommendations = [f"Review {k}" for k in available_evidence[:2]]
        
        return {
            "role": role_id,
            "role_name": role_name,
            "prompt_hash": p_hash,
            "verdict": verdict,
            "reasoning": reasoning,
            "evidence_read": available_evidence,
            "confidence": confidence,
            "recommendations": recommendations,
            "simulated": True,
        }
    
    # Real mode placeholder
    return {
        "role": role_id,
        "role_name": role_name,
        "prompt_hash": p_hash,
        "verdict": "insufficient_data",
        "reasoning": "Real agent execution not implemented; network/keys required",
        "evidence_read": [],
        "confidence": 0.0,
        "recommendations": [],
        "simulated": True,
    }


def aggregate_verdicts(role_results: list[dict]) -> dict:
    """Aggregate 50 role verdicts into council decision."""
    verdicts = [r["verdict"] for r in role_results]
    critical_count = verdicts.count("critical")
    concern_count = verdicts.count("concern")
    ok_count = verdicts.count("ok")
    insufficient_count = verdicts.count("insufficient_data")
    
    # Weighted by confidence
    weighted_score = 0.0
    total_weight = 0.0
    for r in role_results:
        weight = r["confidence"]
        if r["verdict"] == "critical":
            weighted_score -= 2 * weight
        elif r["verdict"] == "concern":
            weighted_score -= 1 * weight
        elif r["verdict"] == "ok":
            weighted_score += 1 * weight
        total_weight += weight
    
    avg_weighted = weighted_score / total_weight if total_weight > 0 else 0.0
    
    if critical_count > 2:
        overall = "critical"
    elif critical_count > 0 or concern_count > 5:
        overall = "concern"
    elif ok_count > len(role_results) * 0.6:
        overall = "ok"
    else:
        overall = "insufficient_data"
    
    avg_confidence = sum(r["confidence"] for r in role_results) / len(role_results) if role_results else 0.0
    
    # Collect all recommendations
    all_recs = []
    for r in role_results:
        all_recs.extend(r.get("recommendations", []))
    
    # Top recommendations by frequency
    from collections import Counter
    rec_counts = Counter(all_recs)
    top_recs = [r for r, _ in rec_counts.most_common(5)]
    
    return {
        "overall_verdict": overall,
        "role_verdicts": {r["role"]: r["verdict"] for r in role_results},
        "counts": {
            "critical": critical_count,
            "concern": concern_count,
            "ok": ok_count,
            "insufficient_data": insufficient_count,
        },
        "average_confidence": round(avg_confidence, 3),
        "weighted_score": round(avg_weighted, 3),
        "all_simulated": all(r.get("simulated", False) for r in role_results),
        "top_recommendations": top_recs,
    }


def write_artifacts(output_dir: Path, council_result: dict, evidence: dict) -> tuple[Path, Path]:
    """Write JSON and Markdown artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # JSON artifact
    json_path = output_dir / "monthly_council.json"
    artifact = {
        "council_type": "monthly_50_agent",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "roles_count": len(MONTHLY_ROLES),
        "evidence_summary": {k: v.get("available", False) for k, v in evidence.items()},
        "roles": council_result["roles"],
        "aggregate": council_result["aggregate"],
    }
    json_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    
    # Markdown artifact
    md_path = output_dir / "monthly_council.md"
    lines = [
        "# Monthly Council — 50-Agent Review",
        f"**Date**: {datetime.now(timezone.utc).isoformat()}",
        f"**Roles**: {len(MONTHLY_ROLES)}",
        f"**Overall Verdict**: {council_result['aggregate']['overall_verdict'].upper()}",
        f"**Average Confidence**: {council_result['aggregate']['average_confidence']}",
        f"**Weighted Score**: {council_result['aggregate']['weighted_score']}",
        f"**Mode**: {'SIMULATED' if council_result['aggregate']['all_simulated'] else 'LIVE'}",
        "",
        "## Evidence Availability",
    ]
    for k, v in evidence.items():
        status = "✅" if v.get("available", False) else "❌"
        lines.append(f"- {status} {k}")
    
    lines.append("")
    lines.append("## Aggregate Counts")
    for k, v in council_result["aggregate"]["counts"].items():
        lines.append(f"- {k}: {v}")
    
    lines.append("")
    lines.append("## Top Recommendations")
    for rec in council_result["aggregate"]["top_recommendations"]:
        lines.append(f"- {rec}")
    
    lines.append("")
    lines.append("## Role Verdicts (Summary)")
    # Group by category for readability
    categories = {
        "Core Strategy": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[:8]]],
        "Execution & Microstructure": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[8:15]]],
        "Data & Infrastructure": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[15:21]]],
        "Research & Development": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[21:28]]],
        "Governance & Compliance": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[28:34]]],
        "Portfolio & Capital": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[34:40]]],
        "Technology & Innovation": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[40:45]]],
        "Meta & Synthesis": [r for r in council_result["roles"] if r["role"] in [x[0] for x in MONTHLY_ROLES[45:]]],
    }
    
    for cat, roles in categories.items():
        if not roles:
            continue
        lines.append(f"### {cat}")
        for role in roles:
            sim = " (simulated)" if role.get("simulated") else ""
            lines.append(f"- **{role['role_name']}**: {role['verdict']} (conf={role['confidence']}){sim}")
        lines.append("")
    
    md_path.write_text("\n".join(lines), encoding="utf-8")
    
    return json_path, md_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Monthly Council (50 roles) — monthly review")
    ap.add_argument("--dry-run", action="store_true", help="Run in simulation mode (no network/keys)")
    ap.add_argument("--out", type=Path, help="Output directory (default: data/council/<date>/)")
    args = ap.parse_args()
    
    # Default output path
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_dir = args.out or Path("data/council") / date_str / "monthly"
    
    # Load evidence
    evidence = load_evidence()
    
    # Run each role
    role_results = []
    for role_id, role_name, focus in MONTHLY_ROLES:
        result = run_role(role_id, role_name, focus, evidence, args.dry_run)
        role_results.append(result)
    
    # Aggregate
    aggregate = aggregate_verdicts(role_results)
    
    council_result = {
        "roles": role_results,
        "aggregate": aggregate,
    }
    
    # Write artifacts
    json_path, md_path = write_artifacts(out_dir, council_result, evidence)
    
    # Print summary
    print("Monthly Council complete")
    print(f"  Output: {json_path}")
    print(f"  Markdown: {md_path}")
    print(f"  Overall: {aggregate['overall_verdict']}")
    print(f"  Roles: {len(role_results)}")
    print(f"  Simulated: {aggregate['all_simulated']}")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())