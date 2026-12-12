#!/usr/bin/env python3
"""plan_lint.py — validator rencana QNA.

Mendeteksi rencana yang anomali / tidak lengkap:
- task tanpa checklist / acceptance / context / write-scope
- dependency hilang atau siklus
- wave tanpa gate atau gate tanpa perintah
- status tidak konsisten (done tanpa bukti, wave done padahal task pending)
- domain readiness tanpa task, task tanpa domain
- negative control hilang pada task money-path
- context file yang tidak ada di repo
  (entri berawalan `unavailable:` sengaja dilewati: artefak itu hilang bersama
   volume D: dan tidak bisa dipulihkan, jadi ketiadaannya dicatat, bukan disembunyikan)
- rencana stale vs git HEAD
Exit 1 bila ada ERROR; 0 bila hanya WARN.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

PLAN = Path(__file__).with_name("qna_plan.json")
REPO = Path(__file__).resolve().parents[1]
# The vault is machine-local and optional: when QNA_VAULT is unset it is not
# searched, so a context path can never resolve against a stale vault tree.
_VAULT = os.environ.get("QNA_VAULT")
VAULTS = [PLAN.parent, PLAN.parent.parent, *([Path(_VAULT)] if _VAULT else [])]
MONEY_DOMAINS = {"risk", "edge", "execution", "ledger", "selfeval"}
REQUIRED_TASK = {
    "id", "wave", "pod", "title", "status", "deps", "write_scope", "context",
    "checklist", "acceptance", "negative_control", "owner", "priority", "inputs",
    "updated_at",
}
STATUSES = {
    "pending", "ready", "in_progress", "blocked", "review", "done", "failed",
    "deferred",
}
FAIL_OPEN = ("|| true", "|| echo", "|| exit 0")
BARE_LINT = {
    "python plan/plan_lint.py",
    "python3 plan/plan_lint.py",
    ".venv/Scripts/python.exe plan/plan_lint.py",
}


def _rust_root() -> Path:
    override = os.environ.get("QNA_RUST_ROOT", "").strip()
    return Path(override) if override else REPO.parent / "qna_rust"


def _external_evidence(rel: str) -> bool:
    """True for evidence that lives in the separated Rust project."""
    return rel in ("qna_rust", "rust") or rel.startswith(("qna_rust/", "rust/"))


def _resolve_evidence(base: Path, rel: str) -> Path:
    """Resolve rust evidence paths against the separated Rust project."""
    for prefix in ("qna_rust/", "rust/"):
        if rel.startswith(prefix):
            return _rust_root() / rel[len(prefix):]
    if rel in ("qna_rust", "rust"):
        return _rust_root()
    return base / rel


def _is_file(rel: str) -> bool:
    """True only for an existing regular file; never for prose or a prefix."""
    if not isinstance(rel, str) or not rel.strip():
        return False
    if rel.startswith(("graphify:", "report:", "new:", "cmd:", "unavailable:")):
        return False
    if "\n" in rel or "\r" in rel:
        return False
    if " " in rel and not any(_resolve_evidence(base, rel).is_file() for base in [REPO, *VAULTS]):
        return False
    return any(_resolve_evidence(base, rel).is_file() for base in [REPO, *VAULTS])


def load() -> dict:
    with PLAN.open(encoding="utf-8") as f:
        return json.load(f)


def _exists(rel: str) -> bool:
    if rel.startswith(("graphify:", "report:", "new:", "cmd:", "unavailable:")) or " " in rel:
        return True
    return any((base / rel).exists() for base in [REPO, *VAULTS])


def main() -> int:
    errors: list[str] = []
    warns: list[str] = []
    plan = load()

    tasks = plan.get("tasks", [])
    waves = plan.get("waves", [])
    domains = plan.get("domains", [])
    by_id = {}
    for t in tasks:
        tid = t.get("id")
        if tid in by_id:
            errors.append(f"duplicate task id: {tid}")
        by_id[tid] = t
        missing = REQUIRED_TASK - set(t)
        if missing:
            errors.append(f"{tid}: missing fields {sorted(missing)}")
        st = t.get("status")
        if st not in STATUSES:
            errors.append(f"{tid}: bad status {st!r}")
        if not t.get("owner"):
            errors.append(f"{tid}: empty owner")
        if not isinstance(t.get("priority"), int):
            errors.append(f"{tid}: priority must be an integer")
        if not t.get("inputs"):
            errors.append(f"{tid}: empty inputs")
        if not t.get("updated_at"):
            errors.append(f"{tid}: empty updated_at")
        if st in {"blocked", "deferred"} and not t.get("blocked_reason"):
            errors.append(f"{tid}: status={st} but no blocked_reason")
        if tid.startswith("Q") and not re.fullmatch(r"Q\d+\.\d+", str(tid)):
            errors.append(f"{tid}: Q task id must match Q<gate>.<n>")
        if not t.get("context"):
            errors.append(f"{tid}: empty context")
        if not t.get("checklist"):
            errors.append(f"{tid}: empty checklist")
        for i, item in enumerate(t.get("checklist") or []):
            if not (isinstance(item, list) and len(item) >= 3 and item[1].strip() and item[2].strip()):
                errors.append(f"{tid}: checklist[{i}] needs [text, command, expected]")
        acc = t.get("acceptance") or []
        if not acc:
            errors.append(f"{tid}: empty acceptance")
        for i, item in enumerate(acc):
            if not (isinstance(item, list) and len(item) >= 2 and item[0].strip() and item[1].strip()):
                errors.append(f"{tid}: acceptance[{i}] needs [command, expected]")
        if not t.get("negative_control"):
            warns.append(f"{tid}: no negative_control")
        if not t.get("write_scope") and t.get("pod") not in ("LEAD", "P0"):
            warns.append(f"{tid}: empty write_scope for {t.get('pod')}")
        if st == "done":
            ev = t.get("done_evidence") or []
            if not ev:
                errors.append(f"{tid}: status=done but no done_evidence")
            valid = 0
            unavailable = 0
            for e in ev:
                if _is_file(e):
                    valid += 1
                elif _external_evidence(e) and not _rust_root().is_dir():
                    unavailable += 1
                    warns.append(
                        f"{tid}: external Rust evidence unavailable "
                        f"(sibling project absent): {e}"
                    )
                else:
                    errors.append(f"{tid}: done_evidence is not a file: {e!r}")
            if ev and valid == 0 and unavailable == 0:
                errors.append(f"{tid}: status=done but no existing file evidence")
            if not t.get("completed_at"):
                errors.append(f"{tid}: status=done but no completed_at")
        if len(t.get("checklist") or []) < 2 and st != "done":
            warns.append(f"{tid}: only one checklist item")
        for c in t.get("context") or []:
            if c.startswith(("graphify:", "report:", "unavailable:")):
                continue
            path = c.split("#", 1)[0]
            if path.endswith("/") or any(ch in path for ch in "*?["):
                continue
            if not _exists(path):
                warns.append(f"{tid}: context path not found: {path}")

    # deps
    for tid, t in by_id.items():
        statuses = []
        for d in t.get("deps") or []:
            if d not in by_id:
                errors.append(f"{tid}: dep missing {d}")
                continue
            statuses.append(by_id[d].get("status"))
        if t.get("status") == "done" and any(s != "done" for s in statuses):
            errors.append(f"{tid}: status=done but deps not done: {t.get('deps')}")
        if t.get("status") == "ready" and any(s != "done" for s in statuses):
            errors.append(f"{tid}: status=ready but deps not done: {t.get('deps')}")
        if t.get("status") == "ready" and t.get("blocked_reason"):
            errors.append(f"{tid}: status=ready but blocked_reason is set")

    # cycle detection
    color: dict[str, int] = {}

    def visit(n: str, stack: list[str]) -> None:
        color[n] = 1
        for d in by_id[n].get("deps") or []:
            if d not in by_id:
                continue
            if color.get(d) == 1:
                errors.append("dependency cycle: " + " -> ".join(stack + [d]))
            elif color.get(d) is None:
                visit(d, stack + [d])
        color[n] = 2

    for tid in by_id:
        if color.get(tid) is None:
            visit(tid, [tid])

    # waves
    wave_ids = set()
    for w in waves:
        wid = w.get("id")
        wave_ids.add(wid)
        if w.get("status") not in STATUSES:
            errors.append(f"wave {wid}: bad status {w.get('status')!r}")
        gate = w.get("gate") or {}
        command = gate.get("command") or ""
        if not command or not gate.get("expected"):
            errors.append(f"wave {wid}: gate needs command+expected")
        if any(token in command for token in FAIL_OPEN):
            errors.append(f"wave {wid}: fail-open gate command: {command!r}")
        if command.strip() in BARE_LINT:
            errors.append(f"wave {wid}: bare plan_lint.py is not a gate")
        if w.get("status") == "blocked" and not w.get("blocked_reason"):
            errors.append(f"wave {wid}: status=blocked but no blocked_reason")
        if str(wid).startswith("Q"):
            if not gate.get("negative_control"):
                errors.append(f"wave {wid}: Q gate needs negative_control")
            if f"verify_q_gate.py {wid}" not in command:
                errors.append(f"wave {wid}: gate must run verify_q_gate.py {wid}")
        wtasks = w.get("tasks") or []
        if not wtasks:
            errors.append(f"wave {wid}: no tasks")
        if len(set(wtasks)) != len(wtasks):
            errors.append(f"wave {wid}: duplicate task ids")
        for tid in wtasks:
            if tid not in by_id:
                errors.append(f"wave {wid}: unknown task {tid}")
                continue
            if str(wid).startswith("Q") and by_id[tid].get("wave") != wid:
                errors.append(f"wave {wid}: task {tid} has wave {by_id[tid].get('wave')!r}, expected {wid}")
        if w.get("status") == "done":
            if not gate.get("evidence"):
                errors.append(f"wave {wid}: done but gate evidence empty")
            for e in gate.get("evidence") or []:
                resolved = _resolve_evidence(REPO, e)
                if not resolved.is_file():
                    if _external_evidence(e) and not _rust_root().is_dir():
                        warns.append(
                            f"wave {wid}: external Rust evidence unavailable "
                            f"(sibling project absent): {e}"
                        )
                        continue
                    errors.append(f"wave {wid}: gate evidence is not a file: {e!r}")
                elif resolved.stat().st_size == 0:
                    errors.append(f"wave {wid}: gate evidence is empty: {e}")
            not_done = [tid for tid in wtasks if by_id.get(tid, {}).get("status") != "done"]
            if not_done:
                errors.append(f"wave {wid}: done but tasks not done: {not_done}")
    for tid, t in by_id.items():
        if t.get("wave") not in wave_ids:
            errors.append(f"{tid}: unknown wave {t.get('wave')}")

    # domains coverage
    mapped = set()
    for d in domains:
        for tid in d.get("tasks") or []:
            if tid not in by_id:
                errors.append(f"domain {d.get('id')}: unknown task {tid}")
            mapped.add(tid)
    for tid in by_id:
        if tid not in mapped:
            warns.append(f"{tid}: not mapped to any readiness domain")
    for did in MONEY_DOMAINS:
        if not any(d.get("id") == did for d in domains):
            errors.append(f"missing money-path domain {did}")

    # stale check: `graph_commit_expected` records the commit the readiness graph
    # was last regenerated against. It only has to be an ancestor of HEAD — the
    # ledger edit that updates it lands after the commit it names, so comparing
    # the two for equality could never pass.
    try:
        expected = (plan.get("meta") or {}).get("graph_commit_expected", "")
        if expected:
            head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                                  capture_output=True, text=True, check=True).stdout.strip()
            ancestor = subprocess.run(
                ["git", "-C", str(REPO), "merge-base", "--is-ancestor", expected, head],
                capture_output=True, text=True,
            )
            if ancestor.returncode != 0:
                warns.append(
                    f"plan meta graph_commit_expected={expected[:8]} is not an ancestor of "
                    f"HEAD={head[:8]} (regenerate plan meta after waves)")
    except Exception as exc:  # noqa: BLE001
        warns.append(f"git check skipped: {exc}")

    # report
    total = len(tasks)
    done = sum(1 for t in tasks if t.get("status") == "done")
    print(f"PLAN LINT — {total} tasks, {done} done, {len(waves)} waves, {len(domains)} domains")
    print(f"ERRORS: {len(errors)}  WARNINGS: {len(warns)}")
    for e in errors:
        print(f"  ERROR  {e}")
    for w in warns[:40]:
        print(f"  WARN   {w}")
    if len(warns) > 40:
        print(f"  ... {len(warns) - 40} more warnings")
    print("RESULT:", "FAIL" if errors else "PASS")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
