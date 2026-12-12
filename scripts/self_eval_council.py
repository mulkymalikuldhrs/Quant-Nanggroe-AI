"""Self-Eval Council — 6 roles weekly review driver.

Thin driver over existing self-evaluation machinery. Each role reads evidence,
produces a verdict, and the council aggregates. ``--live`` spawns one
independent Hermes process per role; ``--dry-run`` (default) simulates verdicts
when no network/keys are available. A failed live role yields
``insufficient_data`` — absence of a verdict is a block, never a pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Reuse existing self-eval engine
from quant_nanggroe.engine.analytics.self_eval import (
    DEFAULT_STATE_PATH,
    STATE_INSUFFICIENT,
    api_payload,
    evaluate,
    read_state,
    record,
)

ROLES = [
    ("risk_officer", "Risk Officer", "Portfolio risk, drawdown, correlation limits"),
    ("performance_analyst", "Performance Analyst", "Strategy expectancy, win rate, profit factor"),
    ("regime_specialist", "Regime Specialist", "Market regime alignment, regime-specific edge"),
    ("execution_auditor", "Execution Auditor", "Slippage, fill quality, timing costs"),
    ("data_integrity_guard", "Data Integrity Guard", "OHLCV authenticity, lookahead bias, gaps"),
    ("governance_reviewer", "Governance Reviewer", "Constitution compliance, parameter drift, audit trail"),
]


def prompt_hash(role: str, prompt: str) -> str:
    """Hash of role + prompt for reproducibility."""
    return hashlib.sha256(f"{role}:{prompt}".encode()).hexdigest()[:16]


def load_evidence() -> dict[str, Any]:
    """Load all available evidence for the council."""
    evidence = {}
    
    # 1. Self-eval state
    try:
        state = read_state(DEFAULT_STATE_PATH, missing_ok=True)
        evidence["self_eval_state"] = (
            {**state, "available": True} if isinstance(state, dict) and state else {"available": False}
        )
    except Exception as e:
        evidence["self_eval_state"] = {"error": str(e), "available": False}
    
    # 2. Self-eval API payload (includes staleness, usability)
    try:
        payload = api_payload(DEFAULT_STATE_PATH, now=datetime.now(timezone.utc))
        evidence["self_eval_payload"] = {**payload, "available": True}
    except Exception as e:
        evidence["self_eval_payload"] = {"error": str(e), "available": False}
    
    # 3. Strategy stats if available
    stats_path = Path("data/strategy_stats")
    if stats_path.exists():
        evidence["strategy_stats"] = {"available": True, "path": str(stats_path)}
    else:
        evidence["strategy_stats"] = {"available": False}
    
    # 4. Paper trades
    paper_path = Path("data/paper_trades.csv")
    if paper_path.exists():
        evidence["paper_trades"] = {"available": True, "path": str(paper_path)}
    else:
        evidence["paper_trades"] = {"available": False}
    
    # 5. Walk-forward registry
    wf_path = Path("data/walk_forward_registry_prefix_fix.json")
    if wf_path.exists():
        evidence["walk_forward"] = {"available": True, "path": str(wf_path)}
    else:
        evidence["walk_forward"] = {"available": False}
    
    # 6. Readiness
    ready_path = Path("data/readiness.json")
    if ready_path.exists():
        evidence["readiness"] = {"available": True, "path": str(ready_path)}
    else:
        evidence["readiness"] = {"available": False}
    
    return evidence


def role_prompt(role_id: str, role_name: str, focus: str, evidence: dict | None = None) -> str:
    """Generate the prompt for a specific role, optionally carrying evidence."""
    evidence_block = ""
    if evidence is not None:
        evidence_block = (
            "\nEvidence JSON (review only this; do not invent values):\n"
            + json.dumps(evidence, default=str, sort_keys=True)
            + "\n"
        )
    return f"""You are {role_name}. Focus: {focus}.
{evidence_block}
Review the provided evidence and deliver a verdict:
- verdict: "ok" | "concern" | "critical" | "insufficient_data"
- reasoning: concise, evidence-backed
- evidence_read: list of evidence keys you consulted
- confidence: 0.0-1.0

Return JSON only."""


VERDICTS = {"ok", "concern", "critical", "insufficient_data"}


class AgentUnavailable(RuntimeError):
    """No independent agent runtime could produce a verdict."""


def parse_agent_json(text: str, role_id: str) -> dict:
    """Parse the first JSON object in agent stdout and validate the verdict."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("agent output contains no JSON object")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("agent output is not a JSON object")
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        raise ValueError(f"invalid verdict {verdict!r}")
    try:
        confidence = float(data.get("confidence", 0.0))
    except (TypeError, ValueError) as exc:
        raise ValueError("confidence is not numeric") from exc
    evidence_read = data.get("evidence_read") or []
    if not isinstance(evidence_read, list):
        raise ValueError("evidence_read must be a list")
    return {
        "role": role_id,
        "verdict": verdict,
        "reasoning": str(data.get("reasoning") or "").strip(),
        "evidence_read": [str(item) for item in evidence_read],
        "confidence": min(max(confidence, 0.0), 1.0),
    }


def run_agent(prompt: str, timeout: float | None = None) -> str:
    """Run one independent agent through the configured LLM provider.

    Uses the same dashboard/CLI provider settings as every other agent call, so
    a custom base URL works without a code edit. The council is advisory only:
    the prompt is the sole input and the response is parsed as JSON by the
    caller. A non-2xx response or unparseable body raises ``AgentUnavailable``.
    """
    import urllib.error
    import urllib.request

    from quant_nanggroe.llm import provider_settings

    try:
        cfg = provider_settings.resolve()
    except ValueError as exc:
        raise AgentUnavailable(f"provider config invalid: {str(exc)[:200]}") from exc
    base_url = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
    limit = float(timeout if timeout is not None else cfg["timeout_seconds"])
    body = json.dumps(
        {
            "model": cfg["model"],
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 1500,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {cfg['api_key']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with provider_settings.open_no_redirect(request, timeout=limit) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise AgentUnavailable(f"provider HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AgentUnavailable(f"provider unreachable: {str(exc)[:200]}") from exc
    try:
        payload = json.loads(raw)
        return str(payload["choices"][0]["message"]["content"])
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise AgentUnavailable("provider response is not an OpenAI-compatible completion") from exc


def run_role(
    role_id: str,
    role_name: str,
    focus: str,
    evidence: dict,
    dry_run: bool,
    agent_runner=None,
) -> dict:
    """Run a single council role."""
    prompt = role_prompt(role_id, role_name, focus, evidence)
    p_hash = prompt_hash(role_id, prompt)
    
    if dry_run:
        # Simulated mode - no real agent spawning
        available_evidence = [k for k, v in evidence.items() if v.get("available", True) and "error" not in v]
        
        if not available_evidence:
            verdict = "insufficient_data"
            reasoning = "No evidence sources available in dry-run mode"
            confidence = 0.0
        else:
            # Simulate a role-specific check
            verdict = "insufficient_data"
            reasoning = f"Dry-run simulation: {role_name} would review {len(available_evidence)} evidence sources"
            confidence = 0.3
        
        return {
            "role": role_id,
            "role_name": role_name,
            "prompt_hash": p_hash,
            "verdict": verdict,
            "reasoning": reasoning,
            "evidence_read": available_evidence,
            "confidence": confidence,
            "simulated": True,
        }

    runner = agent_runner or run_agent
    try:
        parsed = parse_agent_json(runner(prompt), role_id)
    except (AgentUnavailable, ValueError, json.JSONDecodeError) as exc:
        return {
            "role": role_id,
            "role_name": role_name,
            "prompt_hash": p_hash,
            "verdict": "insufficient_data",
            "reasoning": f"Live agent unavailable: {exc}",
            "evidence_read": [],
            "confidence": 0.0,
            "simulated": False,
            "error": str(exc),
        }
    return {
        "role": role_id,
        "role_name": role_name,
        "prompt_hash": p_hash,
        **parsed,
        "simulated": False,
    }


def aggregate_verdicts(role_results: list[dict]) -> dict:
    """Aggregate individual role verdicts into council decision."""
    verdicts = [r.get("verdict", "insufficient_data") for r in role_results]
    critical_count = verdicts.count("critical")
    concern_count = verdicts.count("concern")
    ok_count = verdicts.count("ok")
    insufficient_count = verdicts.count("insufficient_data")
    
    if critical_count > 0:
        overall = "critical"
    elif concern_count > 0:
        overall = "concern"
    elif ok_count == len(role_results):
        overall = "ok"
    else:
        overall = "insufficient_data"
    
    avg_confidence = sum(r.get("confidence", 0.0) for r in role_results) / len(role_results) if role_results else 0.0
    
    return {
        "overall_verdict": overall,
        "role_verdicts": {r.get("role", "unknown"): r.get("verdict", "insufficient_data") for r in role_results},
        "counts": {
            "critical": critical_count,
            "concern": concern_count,
            "ok": ok_count,
            "insufficient_data": insufficient_count,
        },
        "average_confidence": round(avg_confidence, 3),
        "all_simulated": all(r.get("simulated", False) for r in role_results),
    }


def write_artifacts(output_dir: Path, council_result: dict, evidence: dict) -> tuple[Path, Path]:
    """Write JSON and Markdown artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # JSON artifact
    json_path = output_dir / "self_eval_council.json"
    artifact = {
        "council_type": "self_eval_weekly",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "roles_count": len(ROLES),
        "evidence_summary": {k: v.get("available", False) for k, v in evidence.items()},
        "roles": council_result["roles"],
        "aggregate": council_result["aggregate"],
    }
    json_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    
    # Markdown artifact
    md_path = output_dir / "self_eval_council.md"
    lines = [
        "# Self-Eval Council — Weekly Review",
        f"**Date**: {datetime.now(timezone.utc).isoformat()}",
        f"**Roles**: {len(ROLES)}",
        f"**Overall Verdict**: {council_result['aggregate']['overall_verdict'].upper()}",
        f"**Average Confidence**: {council_result['aggregate']['average_confidence']}",
        f"**Mode**: {'SIMULATED' if council_result['aggregate']['all_simulated'] else 'LIVE'}",
        "",
        "## Evidence Availability",
    ]
    for k, v in evidence.items():
        status = "✅" if v.get("available", False) else "❌"
        lines.append(f"- {status} {k}")
    
    lines.append("")
    lines.append("## Role Verdicts")
    for role in council_result["roles"]:
        sim = " (simulated)" if role.get("simulated") else ""
        lines.append(f"### {role['role_name']}{sim}")
        lines.append(f"- **Verdict**: {role['verdict']}")
        lines.append(f"- **Confidence**: {role['confidence']}")
        lines.append(f"- **Reasoning**: {role['reasoning']}")
        lines.append(f"- **Evidence Read**: {', '.join(role['evidence_read']) or 'none'}")
        lines.append(f"- **Prompt Hash**: {role['prompt_hash']}")
        lines.append("")
    
    md_path.write_text("\n".join(lines), encoding="utf-8")
    
    return json_path, md_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Self-Eval Council (6 roles) — weekly review")
    ap.add_argument("--dry-run", action="store_true", help="Run in simulation mode (no network/keys)")
    ap.add_argument("--live", action="store_true", help="Spawn a real agent per role (requires hermes on PATH)")
    ap.add_argument("--out", type=Path, help="Output directory (default: data/council/<date>/)")
    args = ap.parse_args()
    if args.live and args.dry_run:
        ap.error("--live and --dry-run are mutually exclusive")
    dry_run = not args.live
    
    # Default output path
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_dir = args.out or Path("data/council") / date_str / "self_eval"
    
    # Load evidence
    evidence = load_evidence()
    
    # Run each role
    role_results = []
    for role_id, role_name, focus in ROLES:
        result = run_role(role_id, role_name, focus, evidence, dry_run)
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
    print("Self-Eval Council complete")
    print(f"  Output: {json_path}")
    print(f"  Markdown: {md_path}")
    print(f"  Overall: {aggregate['overall_verdict']}")
    print(f"  Simulated: {aggregate['all_simulated']}")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())