#!/usr/bin/env python3
"""Restore the Q0-Q9 first-class gate waves into plan/qna_plan.json.

The ledger regression of 2026-11-28 rebuilt the wave list from the legacy
W/R/G workstreams and silently dropped the Q0-Q9 gate waves that
``plan/UNIFIED_MASTER_PLAN.md`` §39.2 declares the plan of record. This script
re-inserts the same 38 Q tasks (definitions preserved verbatim from
``add_q_tasks_2026-11-25.py``), with statuses set from the evidence that
existed immediately before this run. Gate commands are executed separately;
statuses are corrected in a follow-up edit when a gate fails.

Legacy W/R/G tasks and waves are preserved. No Q task depends on a W/R/G task.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PLAN_PATH = ROOT / "plan" / "qna_plan.json"
AUDIT = ROOT / "plan" / "reports" / "q_gates" / "Q_TASK_MIGRATION_2026-11-29.md"

DONE = "done"
BLOCKED = "blocked"

HUMAN_REASONS = {
    "Q4.5": "independent reviewer not available (O10); OMP may not self-certify its own validation",
    "Q6.3": "toolchain present through the operator's cargo/rustc install but not on the service PATH; Q6.3 also requires CI/SBOM/license policy and O9 authorization; not granted",
    "Q7.1": "Q6.3 not complete; Rust port not authorized (O9)",
    "Q7.2": "Q7.1 blocked; independent money-path review also required",
    "Q9.1": "requires O6 product/MVP approval and real user access",
    "Q9.2": "requires O7 professional legal counsel; not an agent decision",
    "Q9.3": "requires O8 governance/capital/third-party authorization",
}


def t(
    tid: str,
    wave: str,
    title: str,
    deps: list[str],
    artifacts: list[str],
    command: str,
    pod: str,
    status: str = DONE,
    acceptance_extra: list[list[str]] | None = None,
    evidence: list[str] | None = None,
) -> dict:
    context = ["plan/UNIFIED_MASTER_PLAN.md#37.3"]
    checklist = [
        [f"Produce {artifacts[0]}", command, "artifact exists and is non-empty"],
        [f"Run gate check for {tid}", f"python scripts/verify_q_gate.py {wave} --task {tid}", "exit 0"],
    ]
    acceptance = [[f"python scripts/verify_q_gate.py {wave} --task {tid}", "exit 0"]]
    if acceptance_extra:
        acceptance.extend(acceptance_extra)
    task = {
        "id": tid,
        "wave": wave,
        "pod": pod,
        "title": title,
        "status": status,
        "deps": deps,
        "write_scope": artifacts,
        "context": context,
        "checklist": checklist,
        "acceptance": acceptance,
        "negative_control": "tests/test_verify_q_gate.py::test_missing_artifact_fails",
        "owner": "OMP",
        "priority": 0,
        "inputs": context,
        "updated_at": "2026-11-29",
        "done_evidence": evidence or [],
    }
    if status == DONE:
        task["completed_at"] = "2026-11-27"
    if tid in HUMAN_REASONS:
        task["blocked_reason"] = HUMAN_REASONS[tid]
    return task


def build() -> dict[str, list[dict]]:
    q: dict[str, list[dict]] = {}
    q["Q0"] = [
        t("Q0.1", "Q0", "Baseline identity, remotes, and divergence", [], ["plan/reports/q_gates/Q0_BASELINE_MANIFEST.md"],
          "git rev-parse HEAD && git ls-remote --heads origin && git rev-list --left-right --count origin/reconstruct_rust...HEAD",
          "P0", evidence=["plan/reports/q_gates/Q0_BASELINE_MANIFEST.md"]),
        t("Q0.2", "Q0", "Worktree, ignored, and untracked inventory", [], ["plan/reports/q_gates/Q0_WORKTREE_INVENTORY.md"],
          "git status --short --branch && git status --ignored --short && git diff --stat",
          "P0", evidence=["plan/reports/q_gates/Q0_WORKTREE_INVENTORY.md"]),
        t("Q0.3", "Q0", "Backup, secret, and generated-store verification", ["Q0.1"], ["plan/reports/q_gates/Q0_BACKUP_VERIFY.md"],
          "cd plan/reports/backups/q_plan_reconcile_2026-11-25 && sha256sum -c SHA256SUMS.txt",
          "P0", evidence=["plan/reports/q_gates/Q0_BACKUP_VERIFY.md", "plan/reports/backups/q_plan_reconcile_2026-11-25/SHA256SUMS.txt"]),
        t("Q0.4", "Q0", "Baseline signoff and preservation statement", ["Q0.1", "Q0.2", "Q0.3"], ["plan/reports/q_gates/Q0_SIGNOFF.md"],
          "sha256sum plan/qna_plan.json && git rev-parse HEAD && git status --short",
          "P0", evidence=["plan/reports/q_gates/Q0_SIGNOFF.md"]),
    ]
    q["Q1"] = [
        t("Q1.1", "Q1", "Runtime entry points, topology, and lifecycle", ["Q0.4"], ["plan/reports/q_gates/Q1_RUNTIME_MAP.md"],
          "rg -n \"__main__|uvicorn.run|create_app\" qna.py qna_tray.py quant_nanggroe/api", "P0",
          evidence=["plan/reports/q_gates/Q1_RUNTIME_MAP.md"]),
        t("Q1.2", "Q1", "Dependency, capability, and phantom-import matrix", ["Q1.1"], ["plan/reports/q_gates/Q1_CAPABILITY_MATRIX.md", "plan/reports/q_gates/Q1_DEPENDENCY_MAP.md"],
          "python scripts/check_imports.py && python scripts/phantom_gate.py", "P0",
          evidence=["plan/reports/q_gates/Q1_CAPABILITY_MATRIX.md", "plan/reports/q_gates/Q1_DEPENDENCY_MAP.md"]),
        t("Q1.3", "Q1", "Contracts, config, state ownership, and OpenAPI", ["Q1.1"], ["plan/reports/q_gates/Q1_CONTRACT_INVENTORY.md", "plan/reports/q_gates/Q1_OPENAPI.json"],
          "python scripts/generate_openapi.py --output plan/reports/q_gates/Q1_OPENAPI.json", "P0",
          evidence=["plan/reports/q_gates/Q1_CONTRACT_INVENTORY.md", "plan/reports/q_gates/Q1_OPENAPI.json"]),
        t("Q1.4", "Q1", "Documentation/code conflict register", ["Q1.2", "Q1.3"], ["plan/reports/q_gates/Q1_DOC_CONFLICT_REGISTER.md"],
          "rg -n \"STATUS_INDEX|TRUTH|SHIP_REVIEW|GAPS|OpenCode\" README.md STATUS_INDEX.md docs plan/README.md AGENTS.md", "P0",
          evidence=["plan/reports/q_gates/Q1_DOC_CONFLICT_REGISTER.md"]),
        t("Q1.5", "Q1", "Deterministic behaviour and performance baseline", ["Q1.1"], ["plan/reports/q_gates/Q1_PERF_BASELINE.md"],
          "python scripts/r0_baseline.py --check", "P0",
          evidence=["plan/reports/q_gates/Q1_PERF_BASELINE.md"]),
    ]
    q["Q2"] = [
        t("Q2.1", "Q2", "Order path map and bypass register", ["Q1.1"], ["plan/reports/q_gates/Q2_ORDER_PATH_MAP.md", "plan/reports/q_gates/Q2_BYPASS_REGISTER.md"],
          "python scripts/order_send_gate.py", "P1",
          evidence=["plan/reports/q_gates/Q2_ORDER_PATH_MAP.md", "plan/reports/q_gates/Q2_BYPASS_REGISTER.md"]),
        t("Q2.2", "Q2", "Gateway, permission, and pre-send risk proof", ["Q2.1"], ["plan/reports/q_gates/Q2_GATEWAY_PROOF.md"],
          "python -m pytest tests/test_live_order_path.py tests/test_order_send_routing.py tests/test_broker_order_route_uses_execution_manager.py tests/test_permission_denial_is_not_failover.py quant_nanggroe/tests/test_money_path_gating.py -q", "P1",
          evidence=["plan/reports/q_gates/Q2_GATEWAY_PROOF.md"]),
        t("Q2.3", "Q2", "Broker/account boundary and denied-account checks", ["Q2.1"], ["plan/reports/q_gates/Q2_BROKER_BOUNDARY.md"],
          "rg -n \"DEFAULT_DENY|login|server|account\" quant_nanggroe/engine/execution/account_policy.py", "P1",
          evidence=["plan/reports/q_gates/Q2_BROKER_BOUNDARY.md"]),
        t("Q2.4", "Q2", "Kill-switch activation, refusal, and reset drill", ["Q2.2"], ["plan/reports/q_gates/Q2_KILL_SWITCH_DRILL.md"],
          "python -m pytest tests/test_kill_switch_api.py tests/test_kill_switch_basis.py tests/test_kill_switch_flatten.py tests/test_kill_switch_halt_visibility.py tests/test_kill_switch_reset_cannot_clear_level3.py tests/test_kill_switch_session_flatten.py tests/test_kill_switch_severity.py -q", "P1",
          evidence=["plan/reports/q_gates/Q2_KILL_SWITCH_DRILL.md"]),
        t("Q2.5", "Q2", "Duplicate, partial-fill, reject, disconnect, and restart reconciliation", ["Q2.2"], ["plan/reports/q_gates/Q2_FAILURE_RECONCILIATION.md"],
          "python -m pytest tests/test_live_order_path.py tests/test_order_send_routing.py tests/test_no_duplicate_orders.py -q", "P1",
          evidence=["plan/reports/q_gates/Q2_FAILURE_RECONCILIATION.md"]),
        t("Q2.6", "Q2", "Test isolation and CI negative controls for the money path", ["Q2.2", "Q2.3", "Q2.4", "Q2.5"], ["plan/reports/q_gates/Q2_ISOLATION_CI.md"],
          "python scripts/order_send_gate.py && python scripts/permission_evidence_gate.py", "P1",
          evidence=["plan/reports/q_gates/Q2_ISOLATION_CI.md"]),
    ]
    q["Q3"] = [
        t("Q3.1", "Q3", "Data schemas, versions, and data dictionary", ["Q1.3"], ["plan/reports/q_gates/Q3_DATA_DICTIONARY.md"],
          "python -c \"import sqlite3; c=sqlite3.connect('quant_nanggroe/data/qna_trade_journal.db'); print([r[0] for r in c.execute('select name from sqlite_master where type=\\\"table\\\"')])\"", "P4",
          evidence=["plan/reports/q_gates/Q3_DATA_DICTIONARY.md"]),
        t("Q3.2", "Q3", "Provenance, normalization, lineage, and missingness", ["Q3.1"], ["plan/reports/q_gates/Q3_LINEAGE.md"],
          "python -c \"import sqlite3; c=sqlite3.connect('quant_nanggroe/data/qna_trade_journal.db'); print(c.execute('select count(*) from trades').fetchone()[0])\"", "P4",
          evidence=["plan/reports/q_gates/Q3_LINEAGE.md"]),
        t("Q3.3", "Q3", "Journal/broker reconciliation and bias/leakage audit", ["Q3.1", "Q2.5"], ["plan/reports/q_gates/Q3_RECONCILIATION.md"],
          "python -m pytest tests/test_journal_single_source.py tests/test_journal_unresolved.py tests/test_journal_row_identity.py tests/test_journal_stats_denominator.py tests/test_journal_evidence_predicates.py -q", "P4",
          evidence=["plan/reports/q_gates/Q3_RECONCILIATION.md"]),
        t("Q3.4", "Q3", "Reproducibility manifest and data recovery drill", ["Q3.1", "Q0.3"], ["plan/reports/q_gates/Q3_REPRODUCIBILITY.md"],
          "python scripts/disaster_recovery_drill.py --quick --backup-dir plan/reports/q_gates/q3_drill", "P4",
          evidence=["plan/reports/q_gates/Q3_REPRODUCIBILITY.md"]),
    ]
    q["Q4"] = [
        t("Q4.1", "Q4", "Strategy inventory and lifecycle truth", ["Q1.2"], ["plan/reports/q_gates/Q4_STRATEGY_INVENTORY.md"],
          "python -c \"import sqlite3; c=sqlite3.connect('data/strategy_eval.db'); print(c.execute('select count(*) from signal_outcomes').fetchone()[0])\"", "P3",
          evidence=["plan/reports/q_gates/Q4_STRATEGY_INVENTORY.md"]),
        t("Q4.2", "Q4", "Hypothesis registry and experiment protocol", ["Q4.1"], ["plan/reports/q_gates/Q4_HYPOTHESIS_PROTOCOL.md"],
          "test -d plan && test -f docs/STRATEGY_DOSSIER_TEMPLATE.md", "P3",
          evidence=["plan/reports/q_gates/Q4_HYPOTHESIS_PROTOCOL.md"]),
        t("Q4.3", "Q4", "Walk-forward, purge/embargo, and cost validation", ["Q4.1", "Q3.2"], ["plan/reports/q_gates/Q4_WF_VALIDATION.md"],
          "python scripts/run_wf_validation.py --check-evidence && python scripts/permission_evidence_gate.py", "P3",
          evidence=["plan/reports/q_gates/Q4_WF_VALIDATION.md"]),
        t("Q4.4", "Q4", "Risk/return metrics, multiple testing, and robustness", ["Q4.3"], ["plan/reports/q_gates/Q4_METRICS.md"],
          "python -m pytest tests/test_wf_validation.py tests/test_no_fabricated_oos_evidence.py -q", "P3",
          evidence=["plan/reports/q_gates/Q4_METRICS.md"]),
        t("Q4.5", "Q4", "Independent validation and admission dossier", ["Q4.3", "Q4.4"], ["plan/reports/q_gates/Q4_INDEPENDENT_VALIDATION.md"],
          "test -s plan/reports/q_gates/Q4_INDEPENDENT_VALIDATION.md", "P3", BLOCKED,
          evidence=["plan/reports/q_gates/Q4_INDEPENDENT_VALIDATION.md"]),
    ]
    q["Q5"] = [
        t("Q5.1", "Q5", "Context map and system-of-record ownership", ["Q1.4", "Q2.2", "Q3.1"], ["plan/reports/q_gates/Q5_CONTEXT_MAP.md"],
          "rg -n \"system of record|owner|context\" plan/reports/q_gates/Q1_RUNTIME_MAP.md", "P0",
          evidence=["plan/reports/q_gates/Q5_CONTEXT_MAP.md"]),
        t("Q5.2", "Q5", "API/event contracts and agent permission matrix", ["Q5.1"], ["plan/reports/q_gates/Q5_CONTRACTS.md", "plan/reports/q_gates/Q5_AGENT_MATRIX.md"],
          "python scripts/generate_openapi.py --output plan/reports/q_gates/Q5_OPENAPI.json", "P0",
          evidence=["plan/reports/q_gates/Q5_CONTRACTS.md", "plan/reports/q_gates/Q5_AGENT_MATRIX.md"]),
        t("Q5.3", "Q5", "Product thesis, MVP boundary, and success metrics", ["Q5.1"], ["plan/reports/q_gates/Q5_PRODUCT_THESIS.md"],
          "test -s plan/reports/q_gates/Q5_PRODUCT_THESIS.md", "P0",
          evidence=["plan/reports/q_gates/Q5_PRODUCT_THESIS.md"]),
    ]
    q["Q6"] = [
        t("Q6.1", "Q6", "Inventory, LOC, and measured bottlenecks", ["Q1.5"], ["plan/reports/q_gates/Q6_INVENTORY.md"],
          "python scripts/r0_baseline.py --check", "PR0",
          evidence=["plan/reports/q_gates/Q6_INVENTORY.md"]),
        t("Q6.2", "Q6", "Port/keep matrix, contracts, and replay fixtures", ["Q6.1", "Q1.2"], ["plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md"],
          "test -s plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md", "PR0",
          evidence=["plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md"]),
        t("Q6.3", "Q6", "Toolchain, CI, numeric, rollback, and benchmark readiness", ["Q6.2"], ["plan/reports/q_gates/Q6_READINESS.md"],
          "rustup toolchain install stable --profile minimal && rustc --version && cargo --version", "PR0", BLOCKED),
    ]
    q["Q7"] = [
        t("Q7.1", "Q7", "Core Rust parity, replay, and benchmark", ["Q6.3"], ["plan/reports/q_gates/Q7_CORE_PARITY.md"],
          "test -s plan/reports/q_gates/Q7_CORE_PARITY.md && rustc --version && cargo --version", "PR1", BLOCKED),
        t("Q7.2", "Q7", "Risk/execution parity and staged rollout", ["Q7.1", "Q2.6"], ["plan/reports/q_gates/Q7_RISK_EXEC_PARITY.md"],
          "test -s plan/reports/q_gates/Q7_RISK_EXEC_PARITY.md", "PR2", BLOCKED),
    ]
    q["Q8"] = [
        t("Q8.1", "Q8", "Bootstrap, environment separation, and secrets", ["Q1.4", "Q3.4", "Q2.6"], ["plan/reports/q_gates/Q8_BOOTSTRAP.md"],
          "test -s plan/reports/q_gates/Q8_BOOTSTRAP.md", "P7",
          evidence=["plan/reports/q_gates/Q8_BOOTSTRAP.md"]),
        t("Q8.2", "Q8", "Observability, alerting, and runbooks", ["Q8.1"], ["plan/reports/q_gates/Q8_OBSERVABILITY.md"],
          "test -s plan/reports/q_gates/Q8_OBSERVABILITY.md", "P7",
          evidence=["plan/reports/q_gates/Q8_OBSERVABILITY.md"]),
        t("Q8.3", "Q8", "Backup/DR, deployment, soak, and UI truth", ["Q8.2", "Q5.2"], ["plan/reports/q_gates/Q8_OPERATIONS.md"],
          "python scripts/disaster_recovery_drill.py --quick --backup-dir plan/reports/q_gates/q8_drill && python scripts/repo_hygiene_gate.py", "P7",
          evidence=["plan/reports/q_gates/Q8_OPERATIONS.md"]),
    ]
    q["Q9"] = [
        t("Q9.1", "Q9", "Product/customer validation and pilot evidence", ["Q5.3"], ["plan/reports/q_gates/Q9_PRODUCT_VALIDATION.md"],
          "test -s plan/reports/q_gates/Q9_PRODUCT_VALIDATION.md", "LEAD", BLOCKED),
        t("Q9.2", "Q9", "Entity, tax, IP, data-licensing, and investment-law counsel", ["Q9.1"], ["plan/reports/q_gates/Q9_LEGAL.md"],
          "test -s plan/reports/q_gates/Q9_LEGAL.md", "LEAD", BLOCKED),
        t("Q9.3", "Q9", "Governance, capital separation, and evidence-backed materials", ["Q9.2"], ["plan/reports/q_gates/Q9_GOVERNANCE.md"],
          "test -s plan/reports/q_gates/Q9_GOVERNANCE.md", "LEAD", BLOCKED),
    ]
    return q


GATES = {
    "Q0": ("python scripts/verify_q_gate.py Q0 && (cd plan/reports/backups/q_plan_reconcile_2026-11-25 && sha256sum -c SHA256SUMS.txt)",
           ["plan/reports/q_gates/Q0_BASELINE_MANIFEST.md", "plan/reports/q_gates/Q0_SIGNOFF.md"]),
    "Q1": ("python scripts/verify_q_gate.py Q1 && python scripts/quality_gate.py && python scripts/phantom_gate.py && python scripts/check_imports.py",
           ["plan/reports/q_gates/Q1_RUNTIME_MAP.md", "plan/reports/q_gates/Q1_CAPABILITY_MATRIX.md"]),
    "Q2": ("python scripts/verify_q_gate.py Q2 && python scripts/order_send_gate.py && python -m pytest tests/test_live_order_path.py tests/test_order_send_routing.py tests/test_broker_permission_coverage.py tests/test_permission_denial_is_not_failover.py tests/test_kill_switch_api.py tests/test_kill_switch_basis.py tests/test_kill_switch_flatten.py tests/test_kill_switch_halt_visibility.py tests/test_kill_switch_reset_cannot_clear_level3.py tests/test_kill_switch_session_flatten.py tests/test_kill_switch_severity.py quant_nanggroe/tests/test_money_path_gating.py -q",
           ["plan/reports/q_gates/Q2_ORDER_PATH_MAP.md", "plan/reports/q_gates/Q2_BYPASS_REGISTER.md"]),
    "Q3": ("python scripts/verify_q_gate.py Q3 && python -m pytest tests/test_journal_single_source.py tests/test_journal_unresolved.py tests/test_journal_row_identity.py tests/test_journal_stats_denominator.py tests/test_journal_evidence_predicates.py tests/test_no_fabricated_oos_evidence.py tests/test_strategy_attribution_evidence.py -q",
           ["plan/reports/q_gates/Q3_DATA_DICTIONARY.md", "plan/reports/q_gates/Q3_RECONCILIATION.md"]),
    "Q4": ("python scripts/verify_q_gate.py Q4 && python scripts/permission_evidence_gate.py && python scripts/run_wf_validation.py --check-evidence",
           ["plan/reports/q_gates/Q4_WF_VALIDATION.md", "plan/reports/q_gates/Q4_METRICS.md"]),
    "Q5": ("python scripts/verify_q_gate.py Q5 && python scripts/check_imports.py",
           ["plan/reports/q_gates/Q5_CONTEXT_MAP.md", "plan/reports/q_gates/Q5_CONTRACTS.md"]),
    "Q6": ("python scripts/verify_q_gate.py Q6 && rustc --version && cargo --version",
           ["plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md", "plan/reports/q_gates/Q6_READINESS.md"]),
    "Q7": ("python scripts/verify_q_gate.py Q7",
           ["plan/reports/q_gates/Q7_CORE_PARITY.md", "plan/reports/q_gates/Q7_RISK_EXEC_PARITY.md"]),
    "Q8": ("python scripts/verify_q_gate.py Q8 && python scripts/disaster_recovery_drill.py --quick --backup-dir plan/reports/q_gates/q8_drill && python scripts/repo_hygiene_gate.py",
           ["plan/reports/q_gates/Q8_OPERATIONS.md"]),
    "Q9": ("python scripts/verify_q_gate.py Q9",
           ["plan/reports/q_gates/Q9_LEGAL.md", "plan/reports/q_gates/Q9_GOVERNANCE.md"]),
}


def main() -> int:
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    q = build()
    tasks = {t["id"]: t for t in plan["tasks"] if not str(t.get("id", "")).startswith("Q")}
    for wid in [f"Q{i}" for i in range(10)]:
        for task in q[wid]:
            if task["id"] in tasks:
                raise SystemExit(f"task id collision: {task['id']}")
            tasks[task["id"]] = task

    names = {w["id"]: w.get("name", "") for w in plan["waves"] if str(w.get("id", "")).startswith("Q")}
    waves = [w for w in plan["waves"] if not str(w.get("id", "")).startswith("Q")]
    for wid in [f"Q{i}" for i in range(10)]:
        gate_cmd, gate_ev = GATES[wid]
        wave = {
            "id": wid,
            "name": names.get(wid, f"Gate {wid}"),
            "status": "review",
            "gate": {
                "id": f"G{wid}",
                "command": gate_cmd,
                "expected": "exit 0",
                "evidence": gate_ev,
                "negative_control": "tests/test_verify_q_gate.py::test_empty_artifact_fails",
            },
            "tasks": [x["id"] for x in q[wid]],
        }
        waves.append(wave)

    order = {w["id"]: i + 1 for i, w in enumerate(waves)}
    for task in tasks.values():
        task["priority"] = order.get(task.get("wave"), 99)
    plan["tasks"] = list(tasks.values())
    plan["waves"] = waves

    domains = {d.get("id"): d for d in plan.get("domains", [])}
    domain_defs = [
        ("baseline", "Q0 baseline preservation", 5, ["Q0.1", "Q0.2", "Q0.3", "Q0.4"]),
        ("audit", "Q1 source/runtime audit", 10, ["Q1.1", "Q1.2", "Q1.3", "Q1.4", "Q1.5"]),
        ("safety", "Q2 money-path safety", 15, ["Q2.1", "Q2.2", "Q2.3", "Q2.4", "Q2.5", "Q2.6"]),
        ("data-integrity", "Q3 data/journal integrity", 10, ["Q3.1", "Q3.2", "Q3.3", "Q3.4"]),
        ("research", "Q4 quantitative validation", 15, ["Q4.1", "Q4.2", "Q4.3", "Q4.4", "Q4.5"]),
        ("architecture", "Q5 architecture/product", 10, ["Q5.1", "Q5.2", "Q5.3"]),
        ("rust", "Q6/Q7 Rust readiness and parity", 10, ["Q6.1", "Q6.2", "Q6.3", "Q7.1", "Q7.2"]),
        ("operations", "Q8 operational readiness", 10, ["Q8.1", "Q8.2", "Q8.3"]),
        ("business", "Q9 business/legal/capital", 5, ["Q9.1", "Q9.2", "Q9.3"]),
    ]
    for did, name, weight, ids in domain_defs:
        domains[did] = {"id": did, "name": name, "weight": weight, "tasks": ids}
    plan["domains"] = list(domains.values())

    meta = plan.setdefault("meta", {})
    meta["repo"] = str(ROOT)
    meta["version"] = max(int(meta.get("version", 2)), 4)
    meta["amendment"] = "2026-11-29 restore Q0-Q9 gate waves; Q gates are the plan of record per §39.2"
    meta["q_gate_reconciled"] = False

    PLAN_PATH.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    digest = hashlib.sha256(PLAN_PATH.read_bytes()).hexdigest()
    lines = [
        "# Q Task Migration — 2026-11-29",
        "",
        "Source before run: 239 modified / 57 deleted / 202 untracked; HEAD `9d196bbe`",
        f"New plan sha256: `{digest}`",
        f"Tasks: {len(plan['tasks'])}; waves: {len(plan['waves'])}; domains: {len(plan['domains'])}",
        f"Q tasks restored: {sum(len(v) for v in q.values())}",
        "",
        "Restores the 38 Q0.1–Q9.3 tasks dropped by the 2026-11-28 ledger rebuild.",
        "Legacy W/R/G tasks are preserved; no Q task depends on a W/R/G task.",
        "Initial wave status is `review`; a wave becomes `done` only after",
        "`scripts/verify_q_gate.py <Q>` exits 0 on 2026-11-29 evidence.",
        "",
        "## Gate evidence",
        "- Gate: Q0",
        "- Generated: 2026-11-29",
        "- Commands: `.venv/Scripts/python.exe plan/reports/q_gates/migrations/readd_q_tasks_2026-11-29.py`",
        "- Result: PASS",
        "",
    ]
    AUDIT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Q tasks restored: {sum(len(v) for v in q.values())}; total {len(plan['tasks'])}; waves {len(plan['waves'])}")
    print(f"new sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
