"""EVIDENCE — the three concrete questions, answered from disk, not from docs.

Q1  Did we lose the scorers? (volatility/geopolitical/positioning/economic/
    technical/sentiment/macro/_verify_scoring) -- exist? where? who imports them?
Q2  Strategy directories on disk: quant_nanggroe/engine/strategies,
    quant_nanggroe/engine/strategy. Counts, overlap, duplicate
    implementations, which one is authoritative.
Q3  Account config vs what MT5 actually has logged in.

Run: .venv/Scripts/python.exe scripts/evidence_q1_q2_q3.py
Never imports the package - importing binds a live MT5 account.
"""
from __future__ import annotations

import ast
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "quant_nanggroe"
sys.path.insert(0, str(REPO))
SKIP = {"__pycache__", "node_modules", ".git", ".next", ".venv", ".venv312",
        "archive", "graphify-out", ".pytest_cache", "sessions", "docs"}


def line(t=""):
    print(t)


def banner(s):
    line()
    line("=" * 76)
    line(s)
    line("=" * 76)


# ═══════════════════════════════════════════════════════════════════════════
banner("Q1 — THE SCORERS: do they exist, and is anything importing them?")
line()

SCORER_NAMES = [
    "volatility_scorer", "geopolitical_scorer", "positioning_scorer",
    "economic_scorer", "technical_scorer", "sentiment_scorer", "macro_scorer",
    "_verify_scoring", "verify_scoring",
]
# anything ending in _scorer
all_scorers: list[tuple[str, Path]] = []
for p in sorted(PKG.rglob("*.py")):
    if any(x in p.parts for x in SKIP):
        continue
    if p.stem.endswith("_scorer") or p.stem in ("_verify_scoring", "verify_scoring"):
        all_scorers.append((p.stem, p))

line(f"  files matching *_scorer / verify_scoring under {PKG.name}/ : {len(all_scorers)}")
by_stem = defaultdict(list)
for stem, p in all_scorers:
    by_stem[stem].append(p)

line("\n  --- the 8 the user named ---")
for n in SCORER_NAMES:
    hits = by_stem.get(n, [])
    if not hits:
        line(f"    ABSENT    {n}")
        continue
    for h in hits:
        size = h.stat().st_size
        line(f"    PRESENT   {h.relative_to(REPO)}   ({size} B)")

line("\n  --- every other scorer found ---")
for stem in sorted(by_stem):
    if stem in SCORER_NAMES:
        continue
    for h in by_stem[stem]:
        line(f"    {h.relative_to(REPO)}   ({h.stat().st_size} B)")

# who imports them?
line("\n  --- importers of each scorer (static AST, excluding tests) ---")
importer_map: dict[str, list[str]] = defaultdict(list)
for p in sorted(REPO.rglob("*.py")):
    rel = p.relative_to(REPO)
    if any(x in rel.parts for x in SKIP):
        continue
    if "tests" in rel.parts or p.name.startswith("test_"):
        continue
    try:
        tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        continue
    rels = str(rel).replace("\\", "/")
    for node in ast.walk(tree):
        mods: list[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = f"{rels[:-3].replace('/', '.')}"
            if node.level:
                pkg = base.rsplit(".", 1)[0]
                for _ in range(node.level - 1):
                    pkg = pkg.rsplit(".", 1)[0]
                mods = [f"{pkg}.{node.module}" if node.module else pkg]
            elif node.module:
                mods = [node.module]
        for m in mods:
            leaf = m.rsplit(".", 1)[-1]
            if leaf in by_stem:
                importer_map[leaf].append(f"{rels}:{getattr(node, 'lineno', '?')}")

for n in SCORER_NAMES + sorted(s for s in by_stem if s not in SCORER_NAMES):
    sites = importer_map.get(n, [])
    tag = "ORPHAN (0 importers)" if not sites else f"{len(sites)} importer(s)"
    line(f"    {n:28s} {tag}")
    for s in sites[:3]:
        line(f"        {s}")

# is there a scoring engine that USES them?
line("\n  --- does anything consume a 'scorer' at runtime? ---")
for rx, lbl in [(r"\bscorer\.", "attribute access scorer.*"),
                (r"from .*scorer import", "import ... from scorer"),
                (r"Scorer\(", "instantiate Scorer("),
                (r"get_score\(|compute_score\(|score\(", "score computation call")]:
    hits = []
    for p in sorted(REPO.rglob("*.py")):
        rel = p.relative_to(REPO)
        if any(x in rel.parts for x in SKIP) or "tests" in rel.parts:
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(rx, t):
            hits.append(f"{str(rel).replace(chr(92), '/')}:{t[:m.start()].count(chr(10))+1}")
    line(f"    {lbl:34s} {len(hits):3d} hit(s)")
    for h in hits[:4]:
        line(f"        {h}")

# ═══════════════════════════════════════════════════════════════════════════
banner("Q2 — THREE STRATEGY DIRECTORIES: which exists, which is authoritative?")
line()
DIRS = [
    ("quant_nanggroe/engine/strategies", PKG / "engine" / "strategies"),
    ("quant_nanggroe/engine/strategy", PKG / "engine" / "strategy"),
]
present = {}
for label, d in DIRS:
    if not d.is_dir():
        line(f"  ABSENT   {label}")
        continue
    pys = [p for p in d.rglob("*.py") if "__pycache__" not in p.parts]
    strategies = [p for p in pys if p.stem not in ("__init__",) and not p.name.startswith("_")]
    names = {p.stem for p in strategies}
    present[label] = names
    reg = sum(1 for p in strategies if "@StrategyRegistry" in p.read_text(encoding="utf-8", errors="replace"))
    line(f"  PRESENT  {label}")
    line(f"             {len(pys)} .py   {len(strategies)} strategy modules   "
         f"{reg} with @StrategyRegistry")
    if names:
        line(f"             e.g. {sorted(names)[:6]}")

if len(present) >= 2:
    line("\n  --- overlap between directories ---")
    keys = list(present)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = present[keys[i]], present[keys[j]]
            dup = a & b
            line(f"    {keys[i]}  vs  {keys[j]}")
            line(f"        identical filenames: {len(dup)}")
            for d in sorted(dup)[:12]:
                line(f"           {d}")
            if len(dup) > 12:
                line(f"           ... +{len(dup)-12} more")

line("\n  --- where does the registry actually load from? ---")
reg_src = PKG / "engine" / "strategies" / "registry.py"
if reg_src.exists():
    t = reg_src.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"(import_module|__path__|pkgutil|walk_packages|glob\()[^\n]{0,90}", t):
        line(f"    registry.py: {m.group(0)[:88]}")
else:
    line("    engine/strategies/registry.py ABSENT")
for cand in ["engine/strategies/loader.py", "engine/strategy/registry.py"]:
    p = PKG / cand
    if p.exists():
        line(f"    PRESENT {cand}")

# ═══════════════════════════════════════════════════════════════════════════
banner("Q3 — ACCOUNT CONFIG vs MT5 REALITY")
line()
for f in ["config/mt5_accounts.yaml", "config/mt5_accounts.example.yaml",
          "config/mt5_accounts.yaml.example", "config/system_config.yaml",
          ".env", ".env.example"]:
    p = REPO / f
    if not p.exists():
        line(f"  ABSENT  {f}")
        continue
    txt = p.read_text(encoding="utf-8", errors="replace")
    logins = re.findall(r"login[^\n:=]*[:=]\s*['\"]?(\d{4,})", txt, re.I)
    servers = re.findall(r"server[^\n:=]*[:=]\s*['\"]?([\w\-]+)", txt, re.I)
    live = bool(re.search(r"QNA_LIVE_TRADING\s*[=:]\s*['\"]?1", txt))
    line(f"  PRESENT {f}   ({len(txt)} B)")
    if logins:
        line(f"             logins found : {sorted(set(logins))}")
    if servers:
        line(f"             servers      : {sorted(set(servers))}")
    if live:
        line("             QNA_LIVE_TRADING=1 PRESENT")

line("\n  --- auto-detect / account selection code ---")
for rx, lbl in [(r"ACCOUNT AUTO-DETECT|auto_detect|discover_accounts|logged_in_accounts",
                 "auto-detect logic"),
                (r"positions_get\(\)|account_info\(\)", "MT5 account read"),
                (r"QNA_MT5_LOGIN|MT5_LOGIN", "login from env"),
                (r"372044706|374894683|999", "hardcoded account literals")]:
    hits = []
    for p in sorted(PKG.rglob("*.py")):
        rel = p.relative_to(REPO)
        if any(x in rel.parts for x in SKIP):
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(rx, t):
            hits.append(f"{str(rel).replace(chr(92), '/')}:{t[:m.start()].count(chr(10))+1}")
    line(f"    {lbl:26s} {len(hits):3d} hit(s)")
    for h in hits[:5]:
        line(f"        {h}")
line("\n(done - nothing above was imported or executed)")
