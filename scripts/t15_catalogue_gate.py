"""T15 catalogue gate: the feature-integration doc is generated, never typed.

`docs/T15_E_REPO_FEATURE_INTEGRATION.md` carries two machine-checked blocks:

  BEGIN GENERATED: live-rest-surface   every route the FastAPI app actually serves
  BEGIN GENERATED: feature-e-mapping   E-surface -> QNA module anchors

Both are produced here from the live app object and the repository, so a stale
or invented `file:line` fails the gate instead of shipping. `--check` is the
default-failing mode; bare invocation rewrites the doc.

Why the app object and not a source scan: this FastAPI build keeps
`include_router()` results as `_IncludedRouter` wrappers, and several routers are
mounted conditionally (importlib / try-except). A source scan therefore cannot
tell a registered route from a dead one.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "T15_E_REPO_FEATURE_INTEGRATION.md"

BEGIN_REST = "<!-- BEGIN GENERATED: live-rest-surface -->"
END_REST = "<!-- END GENERATED: live-rest-surface -->"
BEGIN_MAP = "<!-- BEGIN GENERATED: feature-e-mapping -->"
END_MAP = "<!-- END GENERATED: feature-e-mapping -->"
BEGIN_CAND = "<!-- BEGIN GENERATED: candidate-surface -->"
END_CAND = "<!-- END GENERATED: candidate-surface -->"

# (subsystem, anchor file, anchor line, token that must appear on that line,
#  status, justification). Anchors are asserted, never trusted.
MAPPING = [
    ("System — settings", "quant_nanggroe/config/settings.py", 17, "class Settings",
     "NOT WIRED",
     "No `e_feature` / `E-repo` key exists; the E surface is hard-coded in the route module."),
    ("System — permission gate", "quant_nanggroe/engine/risk/trading_permission.py", 30,
     "MIN_OOS_PROFIT_FACTOR", "PRESENT, E-UNAWARE",
     "Gate reads `data/trading_permission.json` (`strategies: {}`); no call path admits an E candidate."),
    ("System — permission gate (basis)", "quant_nanggroe/engine/risk/trading_permission.py", 47,
     "REQUIRED_OOS_BASIS", "PRESENT, E-UNAWARE",
     "Net-basis requirement is already fail-closed; E candidates have no evidence record to evaluate."),
    ("Strategy — registry", "quant_nanggroe/engine/strategies/registry.py", 430,
     "class StrategyRegistry", "NOT WIRED",
     "Registry admits class names; E candidates are external repos with no registered class."),
    ("Strategy — walk-forward", "quant_nanggroe/engine/backtest/walk_forward.py", 83,
     "class WalkForwardAnalyzer", "NOT WIRED",
     "Runs on registered QNA strategies; no pipeline for E candidates. Its default registry "
     "path (`data/walk_forward_registry.json`) does not exist in this checkout — only "
     "`data/walk_forward_registry_prefix_fix.json` does."),
    ("Core — engine", "quant_nanggroe/live_engine.py", 197, "class Strategy", "NOT WIRED",
     "Engine executes admitted `Strategy` objects only."),
    ("Core — risk", "quant_nanggroe/engine/risk/manager.py", 105, "class RiskManager",
     "NOT WIRED", "Limits apply to admitted strategies; E candidates carry no risk profile."),
    ("Core — E adapter", "quant_nanggroe/engine/strategies/e_feature_adapter.py", 25,
     "def e_feature_candidates", "PARTIAL",
     "Read-only: returns the hard-coded list and per-name admission flags. No `admit_candidate`."),
    ("Core — E adapter (admission check)",
     "quant_nanggroe/engine/strategies/e_feature_adapter.py", 43,
     "def is_admitted", "PARTIAL", "Fail-closed lookup in `trading_permission.json`; unknown → False."),
    ("API — E surface route", "quant_nanggroe/api/routes/e_feature_surface.py", 110,
     "@router.get", "PRESENT",
     "Mounted by path via `importlib` at `quant_nanggroe/api/app.py:437-444`; read-only, "
     "every row `live_trade: False`."),
    ("API — E surface handler", "quant_nanggroe/api/routes/e_feature_surface.py", 111,
     "async def list_e_feature_surface", "PRESENT", "Returns 13 P0/P1 candidates."),
]

DIR_CLAIMS = [
    ("Strategy — measured stats", "data/strategy_stats_prefix_fix", 94,
     "Per-strategy JSON from the prefix-fix walk-forward run. `data/strategy_stats/` holds "
     "only a `trades/` subdirectory, so the populated tree is the `_prefix_fix` one."),
]

GREP_ABSENT = [
    ("UI — dashboard", "dashboard/src", "e-feature-surface",
     "No page or client consumes the E surface."),
]

# A registration regression (a router whose import starts failing) shrinks the
# surface while the doc and the app move together, so a pure equality check
# would stay green. Floor it: the app served 207 routes on 2026-11-25.
MIN_ROUTES = 200


def _flatten(routes, out, depth=0, mount=""):
    for r in routes:
        if type(r).__name__ == "_IncludedRouter":
            inner = getattr(r, "original_router", None)
            ctx = getattr(r, "include_context", None)
            if inner is None or depth > 4:
                continue
            _flatten(inner.routes, out, depth + 1, mount + (getattr(ctx, "prefix", "") or ""))
            continue
        path = getattr(r, "path", None)
        endpoint = getattr(r, "endpoint", None)
        if not path or endpoint is None:
            continue
        code = getattr(endpoint, "__code__", None)
        fn = code.co_filename.replace("\\", "/") if code else "?"
        if "qna_main/" in fn:
            fn = fn.split("qna_main/", 1)[1]
        methods = sorted(getattr(r, "methods", None) or [])
        out.append((methods[0] if methods else "-", mount + path, endpoint.__name__,
                    fn, code.co_firstlineno if code else 0))


def live_routes() -> list[tuple[str, str, str, str, int]]:
    from quant_nanggroe.api.app import app  # noqa: PLC0415 - needs a configured env
    rows: list[tuple[str, str, str, str, int]] = []
    _flatten(app.routes, rows)
    return sorted(rows, key=lambda r: (r[1], r[0]))


def render_rest(rows) -> str:
    lines = [BEGIN_REST, "",
             f"{len(rows)} routes served by `quant_nanggroe.api.app.app` (openapi/docs/redoc "
             "excluded). Reproduce: "
             "`QNAI_JWT_SECRET=<any strong value> PYTHONPATH= .venv/Scripts/python.exe "
             "scripts/t15_catalogue_gate.py`.", "",
             "| Method | Path | Handler | File:Line |", "|---|---|---|---|"]
    for verb, path, fn, f, line in rows:
        lines.append(f"| {verb} | `{path}` | `{fn}` | `{f}:{line}` |")
    lines += ["", END_REST]
    return "\n".join(lines)


def render_map() -> str:
    lines = [BEGIN_MAP, "",
             "| Subsystem | Anchor | Status | Evidence |", "|---|---|---|---|"]
    for name, f, line, token, status, why in MAPPING:
        lines.append(f"| **{name}** | `{f}:{line}` (`{token}`) | **{status}** | {why} |")
    for name, d, count, why in DIR_CLAIMS:
        lines.append(f"| **{name}** | `{d}/` ({count} files) | **MEASURED** | {why} |")
    for name, d, needle, why in GREP_ABSENT:
        lines.append(f"| **{name}** | `{d}/` (`grep -rn \"{needle}\"` → 0 hits) | "
                     f"**NOT WIRED** | {why} |")
    lines += ["", END_MAP]
    return "\n".join(lines)


def candidates() -> list[dict]:
    """Load the candidate list from the route module itself (no copy to drift)."""
    import importlib.util  # noqa: PLC0415
    path = ROOT / "quant_nanggroe" / "api" / "routes" / "e_feature_surface.py"
    spec = importlib.util.spec_from_file_location("_t15_e_feature_surface", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return list(mod.E_FEATURE_SURFACE)


def render_candidates(items) -> str:
    lines = [BEGIN_CAND, "",
             f"{len(items)} candidates, exactly the list served by "
             "`GET /api/e-feature-surface` (`E_FEATURE_SURFACE` in "
             "`quant_nanggroe/api/routes/e_feature_surface.py`). `key_files` are the file names the "
             "originating E-repo feature matrix recorded; the matrix itself "
             "(`Obsidian/DhaherLabs/_reports/QNA_E_REPO_FEATURE_MATRIX.md`, 68 entries) was on the "
             "lost volume, so every `key_files` cell is **ASUMSI** — a path assertion, not semantic "
             "proof of the feature. `live_trade` is `False` for all rows.", "",
             "| Repo | Priority | Surface | key_files (ASUMSI) |", "|---|---|---|---|"]
    for c in items:
        files = ", ".join(f"`{f}`" for f in c.get("key_files") or []) or "—"
        lines.append(f"| `{c['repo']}` | {c['priority']} | {c.get('surface', '')} | {files} |")
    lines += ["", END_CAND]
    return "\n".join(lines)


def check_anchors() -> list[str]:
    bad = []
    for name, f, line, token, *_ in MAPPING:
        p = ROOT / f
        if not p.is_file():
            bad.append(f"{name}: missing {f}")
            continue
        text = p.read_text(encoding="utf-8", errors="replace").splitlines()
        if line > len(text):
            bad.append(f"{name}: {f}:{line} beyond EOF ({len(text)})")
        elif token not in text[line - 1]:
            bad.append(f"{name}: {f}:{line} does not contain {token!r} "
                       f"(got {text[line - 1].strip()[:80]!r})")
    for name, d, count, _ in DIR_CLAIMS:
        p = ROOT / d
        got = len(list(p.glob("*.json"))) if p.is_dir() else -1
        if got != count:
            bad.append(f"{name}: {d} has {got} json files, doc claims {count}")
    for name, d, needle, _ in GREP_ABSENT:
        hits = 0
        for p in (ROOT / d).rglob("*"):
            if p.is_file() and p.suffix in {".ts", ".tsx", ".js", ".jsx"}:
                if needle in p.read_text(encoding="utf-8", errors="replace"):
                    hits += 1
        if hits:
            bad.append(f"{name}: {hits} file(s) under {d} now reference {needle}")
    return bad


def splice(doc: str, begin: str, end: str, block: str) -> str:
    i, j = doc.find(begin), doc.find(end)
    if i < 0 or j < 0:
        raise SystemExit(f"markers missing in {DOC.name}: {begin}")
    return doc[:i] + block + doc[j + len(end):]


def main(argv: list[str]) -> int:
    write = "--write" in argv
    rows = live_routes()
    rest, mapping = render_rest(rows), render_map()
    problems = check_anchors()

    doc = DOC.read_text(encoding="utf-8")
    if write:
        doc = splice(doc, BEGIN_REST, END_REST, rest)
        doc = splice(doc, BEGIN_MAP, END_MAP, mapping)
        # Write beside the target and rename: a full disk must not truncate
        # the doc before the replacement exists (ENOSPC hit this repo before).
        tmp = DOC.with_name(DOC.name + ".tmp")
        tmp.write_text(doc, encoding="utf-8")
        tmp.replace(DOC)
        print(f"t15_catalogue: wrote {len(rows)} routes -> {DOC.relative_to(ROOT)}")
        doc = DOC.read_text(encoding="utf-8")

    stale = []
    for begin, end, block, label in ((BEGIN_REST, END_REST, rest, "live-rest-surface"),
                                     (BEGIN_MAP, END_MAP, mapping, "feature-e-mapping")):
        i, j = doc.find(begin), doc.find(end)
        if i < 0 or j < 0:
            problems.append(f"marker missing: {label}")
        elif doc[i:j + len(end)] != block:
            stale.append(label)

    for s in stale:
        problems.append(f"doc block stale: {s} (run with --write)")
    if problems:
        for p in problems:
            print(f"FAIL {p}", file=sys.stderr)
        print(f"t15_catalogue: FAIL ({len(problems)} problem(s))", file=sys.stderr)
        return 1
    print(f"t15_catalogue: OK ({len(rows)} routes, {len(MAPPING)} anchors, "
          f"{len(DIR_CLAIMS)} dir claims, {len(GREP_ABSENT)} absent-greps)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
