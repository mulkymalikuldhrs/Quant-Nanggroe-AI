#!/usr/bin/env python3
"""One-off ledger truth migration, 2026-11-25.

Rules:
- add owner/priority/inputs/updated_at to every task;
- keep only existing regular files in done_evidence;
- move prose to evidence_notes, lost-volume markers to evidence_lost;
- downgrade done tasks with no file evidence or non-done deps;
- downgrade done waves with non-done tasks or missing/empty gate evidence;
- never invent a completion time: use recorded updated_at, else evidence mtime.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PLAN_PATH = ROOT / "plan" / "qna_plan.json"
EXPECTED = "98753e493710bce25f23db9225233d8e916a49ba4a850f92d876d37865a802f9"
OUT_AUDIT = ROOT / "plan" / "reports" / "q_gates" / "PLAN_TRUTH_AUDIT.md"


def is_file(rel: object) -> bool:
    if not isinstance(rel, str) or not rel.strip():
        return False
    if rel.startswith(("graphify:", "report:", "new:", "cmd:", "unavailable:")):
        return False
    if "\n" in rel or "\r" in rel:
        return False
    return (ROOT / rel).is_file()


def iso_date(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()


def main() -> int:
    raw = PLAN_PATH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED:
        print(f"REFUSING: qna_plan sha256 is {digest}, expected {EXPECTED}")
        return 2
    plan = json.loads(raw.decode("utf-8"))
    waves = plan["waves"]
    order = {w["id"]: i + 1 for i, w in enumerate(waves)}
    changes: list[str] = []
    today = "2026-11-25"

    for t in plan["tasks"]:
        tid = t["id"]
        t.setdefault("owner", "OMP")
        t["owner"] = "OMP"
        t["priority"] = order.get(t.get("wave"), 99)
        t["inputs"] = list(t.get("context") or [])
        original_updated = t.get("updated_at")
        t["updated_at"] = original_updated or today
        if not t.get("write_scope"):
            t["write_scope"] = []

        ev = list(t.get("done_evidence") or [])
        good, notes, lost = [], list(t.get("evidence_notes") or []), list(t.get("evidence_lost") or [])
        for e in ev:
            if is_file(e):
                good.append(e)
            elif isinstance(e, str) and e.startswith("unavailable:"):
                lost.append(e)
            elif isinstance(e, str) and e.strip():
                notes.append(e)
        if ev:
            t["done_evidence"] = good
        if notes:
            t["evidence_notes"] = notes
        if lost:
            t["evidence_lost"] = lost

        if t.get("status") == "done":
            if not good:
                t["status"] = "blocked"
                t["blocked_reason"] = (
                    "no existing regular-file done_evidence; "
                    f"{len(notes)} prose note(s) moved to evidence_notes"
                )
                t["downgraded_from"] = "done"
                changes.append(f"{tid}: done -> blocked (no file evidence)")
            else:
                if not t.get("completed_at"):
                    src = "updated_at" if original_updated else "evidence_mtime"
                    if src == "updated_at":
                        t["completed_at"] = str(original_updated)[:10]
                    else:
                        ts = max((ROOT / e).stat().st_mtime for e in good)
                        t["completed_at"] = iso_date(ts)
                    t["completed_at_source"] = src

    # dependency closure: downgrade done tasks whose deps are not done, repeat
    by_id = {t["id"]: t for t in plan["tasks"]}
    for _ in range(10):
        changed = False
        for t in plan["tasks"]:
            if t.get("status") != "done":
                continue
            bad = [d for d in (t.get("deps") or []) if by_id.get(d, {}).get("status") != "done"]
            if bad:
                detail = ", ".join(f"{d}={by_id.get(d, {}).get('status')}" for d in bad)
                t["status"] = "blocked"
                t["blocked_reason"] = f"done task depends on non-done tasks: {detail}"
                t["downgraded_from"] = "done"
                changes.append(f"{t['id']}: done -> blocked (deps: {detail})")
                changed = True
        if not changed:
            break

    # waves
    for w in waves:
        gate = w.setdefault("gate", {})
        gate_ev = list(gate.get("evidence") or [])
        g_good, g_notes, g_lost = [], list(gate.get("evidence_notes") or []), list(gate.get("evidence_lost") or [])
        for e in gate_ev:
            if is_file(e):
                g_good.append(e)
            elif isinstance(e, str) and e.startswith("unavailable:"):
                g_lost.append(e)
            elif isinstance(e, str) and e.strip():
                g_notes.append(e)
        if gate_ev:
            gate["evidence"] = g_good
        if g_notes:
            gate["evidence_notes"] = g_notes
        if g_lost:
            gate["evidence_lost"] = g_lost

        if w.get("status") == "done":
            not_done = [tid for tid in w.get("tasks", []) if by_id.get(tid, {}).get("status") != "done"]
            empty = [e for e in g_good if (ROOT / e).stat().st_size == 0]
            if not_done or not g_good or empty:
                w["status"] = "blocked"
                bits = []
                if not_done:
                    bits.append(f"tasks not done: {not_done}")
                if not g_good:
                    bits.append("no existing gate evidence")
                if empty:
                    bits.append(f"empty gate evidence: {empty}")
                w["blocked_reason"] = "; ".join(bits)
                w["downgraded_from"] = "done"
                changes.append(f"wave {w['id']}: done -> blocked ({'; '.join(bits)})")

    plan["meta"]["q_gate_reconciled"] = False
    plan["meta"]["amendment"] = "2026-11-25 OMP-only execution; status truth migration"
    plan["meta"]["version"] = 3
    plan["meta"]["evidence_root"] = str(ROOT / "plan" / "reports" / "q_gates")

    # owner decisions
    decisions = plan.setdefault("owner_decisions", [])
    have = {d.get("id") for d in decisions}
    additions = [
        {"id": "O6", "text": "Product thesis, MVP boundary, and pilot approval", "blocks": ["Q5.3", "Q9.1"]},
        {"id": "O7", "text": "Indonesian legal/tax/IP and investment-law counsel", "blocks": ["Q9.2"]},
        {"id": "O8", "text": "Governance, capital separation, and third-party-fund authorization", "blocks": ["Q9.3"]},
        {"id": "O9", "text": "Rust toolchain installation and port go-ahead", "blocks": ["Q6.3", "Q7.1", "Q7.2"]},
        {"id": "O10", "text": "Independent validation reviewer for admitted strategies", "blocks": ["Q4.5"]},
    ]
    for d in additions:
        if d["id"] not in have:
            decisions.append(d)

    PLAN_PATH.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        "# Plan Truth Audit",
        "",
        "Generated: 2026-11-25",
        f"Source SHA-256 before migration: `{digest}`",
        f"Tasks: {len(plan['tasks'])}; waves: {len(waves)}",
        "",
        "## Changes",
        "",
    ]
    lines += [f"- {c}" for c in changes] or ["- none"]
    lines += [
        "",
        "## Counting rule",
        "",
        "A `done` task now requires an existing regular file in `done_evidence`, all deps `done`, and `completed_at`.",
        "Prose previously stored as evidence is in `evidence_notes`; lost-volume markers are in `evidence_lost`.",
        "A `done` wave now requires every task done and every gate evidence path to be a non-empty file.",
        "",
        "## Gate evidence",
        "- Gate: Q0",
        "- Generated: 2026-11-25",
        "- Commands: `.venv/Scripts/python.exe plan/reports/q_gates/migrations/migrate_plan_2026-11-25.py`",
        "- Result: PASS",
        "",
    ]
    OUT_AUDIT.parent.mkdir(parents=True, exist_ok=True)
    OUT_AUDIT.write_text("\n".join(lines), encoding="utf-8")
    print(f"migrated: {len(changes)} status changes")
    for c in changes:
        print(" ", c)
    print(f"new sha256: {hashlib.sha256(PLAN_PATH.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
