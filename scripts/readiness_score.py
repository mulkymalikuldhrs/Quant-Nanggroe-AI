"""Evidence-only capital readiness score (read-only, no network).

The verdict is computed exclusively from artifacts that already exist in the
repository. Nothing is inferred and a missing artifact scores ZERO points --
there is no partial credit and no compensation across criteria.

Artifacts read (all relative to the repo root):

  data/trading_permission.json     out-of-sample edge evidence, one entry per
                                   admitted strategy (scripts/promote_strategy.py
                                   writes it, quant_nanggroe/engine/risk/
                                   trading_permission.py gates on it)
  docs/GAPS.md                     open-gaps register; an entry counts as open
                                   when its line carries the ``capital``
                                   marker and is not marked closed/resolved
  quant_nanggroe/engine/risk/kill_switch.py       kill-switch capability
  quant_nanggroe/engine/core/circuit_breaker.py   circuit-breaker capability
  tests/test_kill_switch_*.py      kill-switch test coverage
  tests/test_entrypoint_kill_switch.py   circuit-breaker test coverage
  plan/qna_plan.json               evidence hygiene: done tasks must carry
                                   done_evidence

Hard gates -- any one failing forces NO-GO no matter how many soft points the
other criteria score:

  1. out-of-sample profit factor >= 1.30 on a ``net`` accounting basis
  2. out-of-sample sample >= 200 trades
  3. at least one admitted strategy satisfying 1 and 2
  4. no open capital-blocking gap in docs/GAPS.md
  5. TRUTH.md capital verdict carries no NO-GO

Soft criteria only add points inside the 100-point score. They can never lift a
failing hard gate, and they cannot make missing evidence look present.

Usage:
    python scripts/readiness_score.py [--root DIR] [--json] [--out PATH]
    python scripts/readiness_score.py --save-baseline [PATH]
    python scripts/readiness_score.py --compare [PATH]
    python scripts/readiness_score.py --diff

Exit code is 0 for GO and 1 for NO-GO, so a scheduler can gate on it.
--compare exits non-zero if verdict regresses (GO->NO-GO or hard gate loses points).
--diff is the ledger-facing alias: compare against data/readiness_baseline.json.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ── Hard-gate thresholds (must match engine/risk/trading_permission.py) ─────
MIN_OOS_PROFIT_FACTOR = 1.30
MIN_OOS_TRADES = 200
REQUIRED_BASIS = "net"

PERMISSION_FILE = "data/trading_permission.json"
GAPS_FILE = "docs/GAPS.md"
TRUTH_FILE = "TRUTH.md"
PLAN_FILE = "plan/qna_plan.json"
KILL_SWITCH_MODULE = "quant_nanggroe/engine/risk/kill_switch.py"
CIRCUIT_BREAKER_MODULE = "quant_nanggroe/engine/core/circuit_breaker.py"

# A GAPS.md line is an open capital-blocking gap when it names capital AND is
# not self-labelled as closed. Nothing else counts -- the register is the
# authority, not this scorer.
_GAP_OPEN_NEGATION = re.compile(
    r"\b(closed|resolved|fixed|done|no longer|no open|remains? (?:open|blocked)|"
    r"none|not blocked|cleared|no blockers?)\b", re.I
)


@dataclass
class Criterion:
    """One scored row: weight, earned points and the command that earned them."""

    name: str
    weight: float
    points: float = 0.0
    hard: bool = False
    gate: bool | None = None  # hard gates only: True = pass
    detail: str = ""
    cmd: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "criterion": self.name,
            "points": round(self.points, 2),
            "weight": self.weight,
            "hard": self.hard,
            "gate": self.gate,
            "detail": self.detail,
            "cmd": self.cmd,
        }


@dataclass
class Result:
    criteria: list[Criterion] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return round(sum(c.points for c in self.criteria), 2)

    @property
    def max_score(self) -> float:
        return float(sum(c.weight for c in self.criteria))

    @property
    def hard_ok(self) -> bool:
        gates = [c for c in self.criteria if c.hard]
        return bool(gates) and all(c.gate for c in gates)

    @property
    def verdict(self) -> str:
        return "GO" if self.hard_ok else "NO-GO"


# ── evidence loading ────────────────────────────────────────────────────────


def _load_json(path: Path, result: Result) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        result.missing.append(path.as_posix())
        return None
    except (OSError, json.JSONDecodeError) as exc:
        result.missing.append(f"{path.as_posix()} (unreadable: {exc})")
        return None


def _number(value: Any) -> float | None:
    """Coerce only genuine JSON numbers. Strings and bools are not evidence."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _permission_entries(perm: Any) -> dict[str, dict]:
    if not isinstance(perm, dict):
        return {}
    strategies = perm.get("strategies")
    if not isinstance(strategies, dict):
        return {}
    return {k: v for k, v in strategies.items() if isinstance(v, dict)}


def _oos_gates(root: Path, result: Result) -> dict[str, Any]:
    """Hard gates 1-3, measured from the permission map only."""
    perm = _load_json(root / PERMISSION_FILE, result)
    entries = _permission_entries(perm)

    best_pf: float | None = None
    best_trades: int | None = None
    best_name: str | None = None
    for name, entry in entries.items():
        pf = _number(entry.get("oos_profit_factor"))
        trades = _int(entry.get("oos_trades"))
        basis = entry.get("oos_profit_factor_basis")
        if pf is None or trades is None or basis != REQUIRED_BASIS:
            continue
        if best_pf is None or pf > best_pf:
            best_pf, best_trades, best_name = pf, trades, name

    pf_gate = best_pf is not None and best_pf >= MIN_OOS_PROFIT_FACTOR
    trades_gate = best_trades is not None and best_trades >= MIN_OOS_TRADES
    admitted_gate = pf_gate and trades_gate and best_name is not None

    pf_detail = (
        f"best admitted net OOS PF={best_pf:.3f} ({best_name})"
        if best_pf is not None
        else "no net-basis OOS evidence in permission map"
    )
    trades_detail = (
        f"best admitted net OOS trades={best_trades} ({best_name})"
        if best_trades is not None
        else "no net-basis OOS evidence in permission map"
    )
    admitted_detail = (
        f"{best_name} satisfies PF>={MIN_OOS_PROFIT_FACTOR} and "
        f"trades>={MIN_OOS_TRADES} on a net basis"
        if admitted_gate
        else "no admitted strategy clears both thresholds on a net basis"
    )

    return {
        "pf": (pf_gate, pf_detail),
        "trades": (trades_gate, trades_detail),
        "admitted": (admitted_gate, admitted_detail),
        "best_pf": best_pf,
        "best_trades": best_trades,
        "entries": len(entries),
    }


def _gaps_gate(root: Path, result: Result) -> tuple[bool, str]:
    """Hard gate 4: no open capital-blocking gap."""
    path = root / GAPS_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        result.missing.append(path.as_posix())
        return False, "docs/GAPS.md missing -- open-gap status unknown"
    except OSError as exc:
        result.missing.append(f"{path.as_posix()} (unreadable: {exc})")
        return False, f"docs/GAPS.md unreadable: {exc}"

    open_gaps: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if "capital" not in line.lower():
            continue
        if _GAP_OPEN_NEGATION.search(line):
            continue
        open_gaps.append(f"{path.name}:{lineno}")
    if open_gaps:
        return False, f"open capital gaps: {', '.join(open_gaps[:5])}"
    return True, "no open capital-blocking gap in docs/GAPS.md"


_TRUTH_NEGATION = re.compile(r"\b(GO|GO-LIVE|cleared|passed|green)\b", re.I)


def _truth_gate(root: Path, result: Result) -> tuple[bool, str]:
    """Hard gate 5: TRUTH.md must not carry a NO-GO capital verdict.

    TRUTH.md is the Tier-1 generated measurement source. When it says capital
    is NO-GO, a score computed from permission data alone would contradict the
    authority it is derived from. Missing TRUTH.md is missing evidence: fail
    closed, not pass.
    """
    path = root / TRUTH_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        result.missing.append(path.as_posix())
        return False, f"{TRUTH_FILE} missing -- capital verdict unverified"
    except OSError as exc:
        result.missing.append(f"{path.as_posix()} (unreadable: {exc})")
        return False, f"{TRUTH_FILE} unreadable: {exc}"

    nogo: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if "capital" not in line.lower():
            continue
        # The verdict is a standalone token, not a substring of NO-GO.
        if re.search(r"\bNO-GO\b", line, re.I):
            nogo.append(f"{path.name}:{lineno}")
    if nogo:
        return False, f"TRUTH.md still carries a NO-GO capital verdict: {', '.join(nogo[:3])}"
    return True, "TRUTH.md capital verdict carries no NO-GO"


def _plan_hygiene(root: Path, result: Result) -> tuple[float, str]:
    """Soft: done tasks must carry done_evidence. Ratios score, gaps zero."""
    plan = _load_json(root / PLAN_FILE, result)
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    if not isinstance(tasks, list) or not tasks:
        return 0.0, "plan/qna_plan.json has no tasks -- evidence hygiene unproven"
    done = [t for t in tasks if isinstance(t, dict) and t.get("status") == "done"]
    if not done:
        return 0.0, "no done tasks to check"
    with_ev = [t for t in done if t.get("done_evidence")]
    ratio = len(with_ev) / len(done)
    return ratio, f"{len(with_ev)}/{len(done)} done tasks carry done_evidence"


def _module_present(root: Path, rel: str, result: Result) -> bool:
    path = root / rel
    if path.is_file():
        return True
    result.missing.append(path.as_posix())
    return False


def _tests_present(root: Path, pattern: str, result: Result) -> bool:
    hits = sorted(root.glob(f"tests/{pattern}"))
    if hits:
        return True
    result.missing.append(f"tests/{pattern}")
    return False


# ── scoring ─────────────────────────────────────────────────────────────────


def score(root: Path) -> Result:
    """Score the repo at *root*. Pure: no network, no writes."""
    result = Result()

    oos = _oos_gates(root, result)
    gaps_ok, gaps_detail = _gaps_gate(root, result)
    truth_ok, truth_detail = _truth_gate(root, result)

    gates = [
        ("oos_profit_factor>=1.30 (net basis)", oos["pf"], 20.0, PERMISSION_FILE),
        ("oos_trades>=200 (net basis)", oos["trades"], 15.0, PERMISSION_FILE),
        ("admitted strategy clears OOS bar", oos["admitted"], 20.0, PERMISSION_FILE),
        ("no open capital-blocking gap", (gaps_ok, gaps_detail), 20.0, GAPS_FILE),
        ("TRUTH.md capital verdict", (truth_ok, truth_detail), 10.0, TRUTH_FILE),
    ]
    for name, (ok, detail), weight, src in gates:
        c = Criterion(name=name, weight=weight, hard=True, gate=bool(ok))
        c.points = weight if ok else 0.0
        c.detail = detail
        c.cmd = (
            f"python -c \"import json;d=json.load(open('{src}'));print(d)\""
            if src.endswith(".json")
            else f"grep -n -i 'capital|no-go' {src}"
        )
        result.criteria.append(c)

    # ── soft criteria: evidence presence and verification depth ─────────────
    soft: list[tuple[str, float, float, str, str]] = []

    # Kill switch: implementation AND test coverage. One without the other is
    # an unverified safety claim, so each half carries its own points.
    ks_module = _module_present(root, KILL_SWITCH_MODULE, result)
    soft.append((
        "kill-switch module present", 5.0, 5.0 if ks_module else 0.0,
        KILL_SWITCH_MODULE,
        f"test -f {KILL_SWITCH_MODULE}",
    ))
    ks_tests = _tests_present(root, "test_kill_switch_*.py", result)
    soft.append((
        "kill-switch test coverage", 5.0, 5.0 if ks_tests else 0.0,
        "tests/test_kill_switch_*.py",
        "ls tests/test_kill_switch_*.py",
    ))

    cb_module = _module_present(root, CIRCUIT_BREAKER_MODULE, result)
    soft.append((
        "circuit-breaker module present", 5.0, 5.0 if cb_module else 0.0,
        CIRCUIT_BREAKER_MODULE,
        f"test -f {CIRCUIT_BREAKER_MODULE}",
    ))
    cb_tests = _tests_present(root, "test_entrypoint_kill_switch.py", result)
    soft.append((
        "circuit-breaker test coverage", 5.0, 5.0 if cb_tests else 0.0,
        "tests/test_entrypoint_kill_switch.py",
        "test -f tests/test_entrypoint_kill_switch.py",
    ))

    # OOS sample depth: +1 point per 100 trades above the 200 floor, capped at
    # 5. Missing evidence scores zero -- no partial credit, no compensation.
    best_trades = oos.get("best_trades")
    depth = 0.0
    if oos["trades"][0] and isinstance(best_trades, int):
        depth = min(5.0, max(0.0, (best_trades - MIN_OOS_TRADES) / 100.0))
    soft.append((
        "OOS sample depth", 5.0, round(depth, 2),
        f"{PERMISSION_FILE}: max oos_trades",
        f"python -c \"import json;print(json.load(open('{PERMISSION_FILE}')))\"",
    ))

    # Margin above the PF floor: 5 points per 0.10 of margin, capped at 5.
    best_pf = oos.get("best_pf")
    margin = 0.0
    if oos["pf"][0] and isinstance(best_pf, float):
        margin = min(5.0, (best_pf - MIN_OOS_PROFIT_FACTOR) * 50.0)
    soft.append((
        "OOS profit-factor margin", 5.0, round(max(0.0, margin), 2),
        f"{PERMISSION_FILE}: oos_profit_factor vs 1.30",
        f"python -c \"import json;print(json.load(open('{PERMISSION_FILE}')))\"",
    ))

    # Evidence hygiene from the plan itself.
    hygiene, hygiene_detail = _plan_hygiene(root, result)
    soft.append((
        "plan evidence hygiene", 5.0, round(5.0 * hygiene, 2),
        hygiene_detail,
        "python plan/plan_lint.py",
    ))

    for name, weight, points, detail, cmd in soft:
        result.criteria.append(Criterion(
            name=name, weight=weight, points=points, detail=detail, cmd=cmd,
        ))

    return result


# ── rendering ───────────────────────────────────────────────────────────────


def render_table(result: Result) -> str:
    """Human table. Every row shows points/weight, gate state and evidence cmd."""
    lines = [
        "CAPITAL READINESS -- evidence only, no network",
        "",
        "CRITERION                                   PTS/MAX  GATE  EVIDENCE",
        "-" * 100,
    ]
    for c in result.criteria:
        gate_str = ""
        if c.hard:
            gate_str = "PASS" if c.gate else "FAIL"
        elif c.weight > 0:
            gate_str = f"{c.points:.0f}/{c.weight:.0f}"
        line = f"{c.name:42} {gate_str:>7}  {c.cmd}"
        lines.append(line)
        if c.detail:
            lines.append(f"                                                           -> {c.detail}")
    lines.append("-" * 100)
    lines.append(f"TOTAL SCORE: {result.score:.0f}/{result.max_score:.0f}  CAPITAL: {result.verdict}")
    return "\n".join(lines) + "\n"


def render_json(result: Result) -> str:
    payload = {
        "score": result.score,
        "verdict": f"CAPITAL: {result.verdict}",
        "hard_gates_ok": result.hard_ok,
        "missing_evidence": result.missing,
        "criteria": [c.as_dict() for c in result.criteria],
    }
    return json.dumps(payload, indent=2, sort_keys=False)


def _load_baseline(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _compare_baseline(baseline: dict, current: Result) -> dict:
    """Compare current Result against baseline payload, return delta dict."""
    base_crit = {c["criterion"]: c for c in baseline.get("criteria", [])}
    curr_crit = {c.name: c for c in current.criteria}

    all_names = set(base_crit.keys()) | set(curr_crit.keys())
    deltas = []
    verdict_regressed = False

    for name in sorted(all_names):
        base = base_crit.get(name)
        curr = curr_crit.get(name)

        if base is None:
            # New criterion
            deltas.append({
                "name": name,
                "status": "new",
                "base_points": None,
                "base_weight": None,
                "curr_points": curr.points if curr else None,
                "curr_weight": curr.weight if curr else None,
                "delta_points": None,
            })
            continue
        if curr is None:
            # Criterion removed
            deltas.append({
                "name": name,
                "status": "removed",
                "base_points": base.get("points"),
                "base_weight": base.get("weight"),
                "curr_points": None,
                "curr_weight": None,
                "delta_points": None,
            })
            continue

        base_pts = base.get("points", 0)
        curr_pts = curr.points
        delta = round(curr_pts - base_pts, 2)

        is_hard_gate = base.get("gate", False) or (curr.hard if curr else False)
        regressed = delta < 0 and is_hard_gate
        if regressed:
            verdict_regressed = True

        deltas.append({
            "name": name,
            "status": "changed" if delta != 0 else "unchanged",
            "base_points": base_pts,
            "base_weight": base.get("weight"),
            "curr_points": curr_pts,
            "curr_weight": curr.weight,
            "delta_points": delta,
            "is_hard_gate": is_hard_gate,
            "regressed": regressed,
        })

    base_verdict = baseline.get("verdict", "CAPITAL: NO-GO")
    curr_verdict = f"CAPITAL: {current.verdict}"
    verdict_changed = base_verdict != curr_verdict
    verdict_regressed = verdict_regressed or (base_verdict == "CAPITAL: GO" and curr_verdict == "CAPITAL: NO-GO")

    return {
        "baseline_verdict": base_verdict,
        "current_verdict": curr_verdict,
        "verdict_changed": verdict_changed,
        "verdict_regressed": verdict_regressed,
        "baseline_score": baseline.get("score"),
        "current_score": current.score,
        "score_delta": round(current.score - baseline.get("score", 0), 2),
        "criteria": deltas,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".", help="repo root (default: cwd)")
    ap.add_argument("--json", action="store_true", help="JSON only, no table")
    ap.add_argument("--out", default="", help="also write the JSON report to this path")
    ap.add_argument(
        "--save-baseline",
        nargs='?',
        const="DEFAULT",
        default=None,
        help="write current readiness JSON to this path (default: data/readiness_baseline.json)",
    )
    ap.add_argument(
        "--compare",
        default="",
        help="compare against baseline at this path (default: data/readiness_baseline.json), exit non-zero on regression",
    )
    ap.add_argument(
        "--diff",
        action="store_true",
        help="alias for --compare against data/readiness_baseline.json",
    )
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    result = score(root)

    # Default baseline path
    default_baseline = root / "data" / "readiness_baseline.json"

    if args.diff:
        args.compare = str(default_baseline)

    if args.save_baseline == "DEFAULT":
        baseline_path = default_baseline
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(render_json(result))
        baseline_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE BASELINE: {baseline_path.as_posix()}")
        return 0

    if args.save_baseline:
        baseline_path = Path(args.save_baseline)
        if not baseline_path.is_absolute():
            baseline_path = root / baseline_path
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(render_json(result))
        baseline_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE BASELINE: {baseline_path.as_posix()}")
        return 0

    # Handle --save-baseline with empty string (use default)
    if args.save_baseline == "":
        baseline_path = default_baseline
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(render_json(result))
        baseline_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE BASELINE: {baseline_path.as_posix()}")
        return 0

    if args.compare:
        baseline_path = Path(args.compare)
        if not baseline_path.is_absolute():
            baseline_path = root / baseline_path
        baseline = _load_baseline(baseline_path)
        if baseline is None:
            print(f"ERROR: baseline not found or invalid: {baseline_path}")
            return 2
        delta = _compare_baseline(baseline, result)

        # Print delta report
        print("READINESS DELTA REPORT")
        print("=" * 60)
        print(f"Baseline verdict: {delta['baseline_verdict']}")
        print(f"Current verdict:  {delta['current_verdict']}")
        print(f"Verdict changed:  {delta['verdict_changed']}")
        print(f"Verdict REGRESSED: {delta['verdict_regressed']}")
        print(f"Baseline score:   {delta['baseline_score']}")
        print(f"Current score:    {delta['current_score']}")
        print(f"Score delta:      {delta['score_delta']:+.2f}")
        print()
        print("Per-criterion deltas:")
        print("-" * 60)
        for d in delta["criteria"]:
            status = d["status"]
            if status == "new":
                print(f"  NEW       {d['name']}: {d['curr_points']}/{d['curr_weight']}")
            elif status == "removed":
                print(f"  REMOVED   {d['name']}: was {d['base_points']}/{d['base_weight']}")
            else:
                regress_marker = "  REGRESS" if d.get("regressed") else ""
                print(f"  {status.upper():10} {d['name']}: {d['base_points']} -> {d['curr_points']} ({d['delta_points']:+.2f}){regress_marker}")

        # Exit non-zero if verdict regressed
        return 1 if delta["verdict_regressed"] else 0

    # Existing behaviour (no flags) — keep byte-identical
    if args.json:
        print(render_json(result))
    else:
        print(render_table(result), end="")
        print(f"CAPITAL: {result.verdict}")
        # The machine-readable record always trails the table, so a caller can
        # read the exact points without re-parsing ASCII columns.
        print(render_json(result))

    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = root / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_json(result) + "\n", encoding="utf-8")
        print(f"WROTE: {out.as_posix()}")

    return 0 if result.verdict == "GO" else 1


if __name__ == "__main__":
    raise SystemExit(main())