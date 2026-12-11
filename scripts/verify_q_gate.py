#!/usr/bin/env python3
"""verify_q_gate.py — fail-closed checker for Q0-Q9 and Q10 gate artifacts.

A gate passes only when every task is done (or explicitly deferred with a
reason), every evidence file exists and is non-empty, and every artifact
contains a matching ``## Gate evidence`` block with ``- Result: PASS``.

Usage:
  python scripts/verify_q_gate.py Q2
  python scripts/verify_q_gate.py Q2 --task Q2.1
  python scripts/verify_q_gate.py Q2 --json

Exit codes: 0 pass, 1 gate failure, 2 usage/plan error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = ROOT / "plan" / "qna_plan.json"
PLACEHOLDERS = ("TODO", "TBD", "PLACEHOLDER")


def load_plan(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def gate_block_ok(text: str, gate: str) -> bool:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().lower() == "## gate evidence":
            start = i
            break
    if start is None:
        return False
    block = lines[start:start + 14]
    has_gate = any(re.match(rf"^- Gate:\s*{re.escape(gate)}\s*$", line.strip()) for line in block)
    has_result = any(re.match(r"^- Result:\s*PASS\s*$", line.strip()) for line in block)
    return has_gate and has_result


def check_task(task: dict, expected_wave: str, gate_tokens: list[str],
               root: Path) -> list[str]:
    tid = str(task.get("id"))
    problems: list[str] = []
    if task.get("wave") != expected_wave:
        problems.append(
            f"{tid}: wave is {task.get('wave')!r}, expected {expected_wave}")
    if task.get("status") == "deferred":
        if not task.get("blocked_reason"):
            problems.append(f"{tid}: deferred without blocked_reason")
        return problems
    evidence = task.get("done_evidence") or []
    if not evidence:
        problems.append(f"{tid}: no done_evidence")
        return problems
    block_found = False
    for rel in evidence:
        path = root / str(rel)
        if not path.is_file():
            problems.append(f"{tid}: evidence is not a file: {rel}")
            continue
        if path.stat().st_size == 0:
            problems.append(f"{tid}: evidence is empty: {rel}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in PLACEHOLDERS:
            if token in text:
                problems.append(f"{tid}: placeholder token {token} in {rel}")
        block_found = block_found or any(
            gate_block_ok(text, token) for token in gate_tokens)
    # The PASS summary belongs in an evidence report, not inside every file a
    # task touched. Requiring it per-file forced prose into source modules
    # (`plan/plan_lint.py`, `quant_nanggroe/api/routes/e_feature_surface.py`),
    # which is why 20 of 29 waves could not be checked at all before this.
    # Every listed file is still checked for existence, emptiness and
    # placeholders; at least one must carry the gate summary.
    if not block_found:
        tokens = " or ".join(f"'- Gate: {t}'" for t in gate_tokens)
        problems.append(
            f"{tid}: no done_evidence file contains '## Gate evidence' / "
            f"{tokens} / '- Result: PASS'")
    return problems


def resolve_wave(plan: dict, gate: str) -> dict | None:
    """Resolve a gate selector to its wave.

    The ledger mixes two namespaces: nine waves are keyed by ``Q0``..``Q9``
    (and gated ``GQ0``..``GQ9``), while the rest are keyed ``W0``..``W16``
    (gated ``G0``..``G16``). This checker only accepted ``Q[0-9]``, so it could
    not validate 20 of 29 waves at all — a verification gap, not a pass.
    Exact wave id wins (so ``Q0`` keeps its existing meaning), then a gate id.
    """
    for wave in plan.get("waves", []):
        if wave.get("id") == gate:
            return wave
    for wave in plan.get("waves", []):
        if (wave.get("gate") or {}).get("id") == gate:
            return wave
    return None


def check_gate(plan: dict, gate: str, root: Path, only_task: str | None = None) -> tuple[bool, list[str], list[str]]:
    wave = resolve_wave(plan, gate)
    if wave is None:
        return False, [f"unknown gate {gate}"], []
    expected_wave = str(wave.get("id"))
    # A selector may be the wave id, its gate id, or a Q-gate id; accept any of
    # them as the block token so the same artifact satisfies every spelling.
    gate_tokens = []
    for token in (gate, wave.get("id"), (wave.get("gate") or {}).get("id")):
        if token and token not in gate_tokens:
            gate_tokens.append(str(token))
    tasks = {t.get("id"): t for t in plan.get("tasks", [])}
    ids = [only_task] if only_task else list(wave.get("tasks") or [])
    if only_task and only_task not in (wave.get("tasks") or []):
        return False, [f"{only_task} is not in {gate}"], []
    problems: list[str] = []
    checked: list[str] = []
    for tid in ids:
        task = tasks.get(tid)
        if task is None:
            problems.append(f"{gate}: unknown task {tid}")
            continue
        if not only_task and task.get("status") not in ("done", "deferred"):
            problems.append(f"{tid}: status={task.get('status')} is not done/deferred")
        problems.extend(check_task(task, expected_wave, gate_tokens, root))
        checked.extend(str(e) for e in (task.get("done_evidence") or []))
    if not only_task:
        for rel in (wave.get("gate") or {}).get("evidence") or []:
            path = root / str(rel)
            if not path.is_file():
                problems.append(f"{gate}: gate evidence missing: {rel}")
            elif path.stat().st_size == 0:
                problems.append(f"{gate}: gate evidence empty: {rel}")
    return (not problems), problems, checked


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed QNN gate artifact checker")
    ap.add_argument("gate", help="Q0..Q10, a wave id (W0..W16), or a gate id (G0..G16)")
    ap.add_argument("--task", default=None, help="check only one task id")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--plan", default=str(DEFAULT_PLAN), help=argparse.SUPPRESS)
    ap.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if not re.fullmatch(r"(?:Q[0-9]+|G[0-9A-Za-z]+|W[A-Za-z0-9]+)", args.gate):
        print(f"invalid gate: {args.gate}", file=sys.stderr)
        return 2
    plan_path = Path(args.plan)
    if not plan_path.is_file():
        print(f"plan not found: {plan_path}", file=sys.stderr)
        return 2
    plan = load_plan(plan_path)
    ok, problems, checked = check_gate(plan, args.gate, Path(args.root), args.task)
    label = args.task or args.gate
    if args.json:
        print(json.dumps({"gate": label, "pass": ok, "problems": problems, "checked_files": checked}, indent=2))
    else:
        print(f"{label} GATE: {'PASS' if ok else 'FAIL'}")
        for problem in problems:
            print(f"  - {problem}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
