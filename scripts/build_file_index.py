"""Generate the repo-wide file index — the "bigger picture" map.

This is a GENERATOR, not a hand-maintained document. A hand-written index of a
6417-file repo is wrong within a week; a generator is either current or visibly
stale, and re-running it is the whole maintenance cost.

    PYTHONPATH="" python scripts/build_file_index.py

Writes:
  docs/FILE-INDEX.md      the map itself
  docs/file-index.json    machine-readable counts, for tooling

Design notes:
  * Archival/derived directories (cache, _attic, external_backup, tests_backup,
    old-scripts, dead_code, archive) are counted SEPARATELY from live product.
    Mixing them is how a 465 MB repo hides behind a number that says nothing.
  * `.py` files are counted excluding `__init__.py`, which are near-empty and
    would otherwise inflate every package row.
  * Nothing here imports the package or executes anything. It walks the tree
    and stats files. Safe to run against a live checkout.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
JSON_OUT = DOCS / "file-index.json"
MD_OUT = DOCS / "FILE-INDEX.md"

# Never walked. VCS metadata, vendored deps, and local environment trees —
# none of which is this project's own code.
#
# NOTE: build-output dirs (.next, dist, build, __pycache__, coverage, .turbo)
# are deliberately NOT here. They ARE walked and bucketed as `generated`, so
# their size is reported. Listing them here would prune them before the walk
# ever reaches them, which made 1.5GB of turbopack cache invisible rather than
# accounted for -- and an invisible 1.5GB is worse than a reported one.
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "site-packages", ".eggs",
    ".idea", ".vscode",
}

# Archival, backup, or derived. Real weight, but NOT the product: backups of
# previous trees, dead code, old scripts. Counted and reported apart from live
# product so the ratio stays honest.
ARCHIVAL_DIRS = {
    "cache", "_attic", "external_backup", "tests_backup", "old-scripts",
    "dead_code", "archive", "context_cache", "audit-artifacts", "vault",
}

# Build output and generated artefacts. These are NOT skipped -- they are
# reported in their own bucket, because their SIZE is a real operational fact.
#
# `dashboard/.next/dev/cache/turbopack/` holds ~1GB of `.sst` files. Those are
# compiler cache, not source: counting them as product inflated `.json` to
# 312MB / 70% of the repo and made the size table a lie. A `.sst` is binary, but
# it lives under a build dir, so the DIRECTORY is the reliable signal -- not the
# extension. Any dir that can only contain build output goes here.
GENERATED_DIRS = {
    ".next", "dist", "build", "out", ".turbo", "coverage", "__pycache__",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", ".cache", ".parcel-cache",
}

# Generated-at-runtime analysis dumps. Real files, but derived from the source
# tree and fully reproducible -- they must not be counted as hand-written work.
GRAPHIFY_DIRS = {"graphify-out"}

# Directories that constitute the shipped product, in walk order.
LIVE_ROOTS = [
    "quant_nanggroe", "scripts", "tests", "docs", "config", "database",
    "deploy", "data", "frontend", "api", "core", "engine", "agents",
    "hedge_fund", "exchange", "research", "persistence", "strategy_stats",
]


def walk(base: Path):
    """Yield (relpath, size) for every real file under `base`.

    Descends into GENERATED_DIRS (their size is a real fact worth reporting)
    but never into SKIP_DIRS (VCS metadata, vendored deps, venvs — none of
    which is this project's).
    """
    for r, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".egg")]
        for name in files:
            p = Path(r) / name
            try:
                yield p.relative_to(ROOT), p.stat().st_size
            except (OSError, ValueError):
                continue


def classify(rel: Path) -> str:
    """Bucket a path: live / archival / generated.

    Order matters. A file under `graphify-out` inside a build dir is generated;
    a file under `cache` inside an archival dir is archival. Generated and
    archival both exist only as residue of work already done, so they must not
    be presented as hand-written product.
    """
    parts = rel.parts
    if any(d in GENERATED_DIRS for d in parts):
        return "generated"
    if parts and parts[0] in GRAPHIFY_DIRS:
        return "generated"
    top = parts[0] if parts else "."
    return "archival" if top in ARCHIVAL_DIRS else "live"


def collect() -> dict:
    by_ext: Counter[str] = Counter()
    by_top: defaultdict[str, Counter[str]] = defaultdict(Counter)
    totals = {f"{k}_files": 0 for k in ("live", "archival", "generated")}
    totals |= {f"{k}_bytes": 0 for k in ("live", "archival", "generated")}
    ext_bytes: Counter[str] = Counter()
    all_files = 0
    all_bytes = 0

    for top in sorted(os.listdir(ROOT)):
        p = ROOT / top
        if p.is_dir() and top not in SKIP_DIRS:
            for rel, size in walk(p):
                all_files += 1
                all_bytes += size
                kind = classify(rel)
                totals[f"{kind}_files"] += 1
                totals[f"{kind}_bytes"] += size
                ext = rel.suffix.lower() or "<none>"
                by_ext[ext] += 1
                ext_bytes[ext] += size
                by_top[top][ext] += 1

    # Loose files at the repo root. These must be recorded in `ext_bytes` too,
    # not just `by_ext`: omitting it left 3.8MB unaccounted for and made the
    # extension size table fail to reconcile with the headline total.
    for f in sorted(ROOT.iterdir()):
        if f.is_file():
            size = f.stat().st_size
            all_files += 1
            all_bytes += size
            ext = f.suffix.lower() or "<none>"
            by_ext[ext] += 1
            ext_bytes[ext] += size
            by_top["<root>"][ext] += 1
            totals["live_files"] += 1
            totals["live_bytes"] += size

    return {
        "totals": totals,
        "all_files": all_files,
        "all_bytes": all_bytes,
        "by_ext": dict(by_ext),
        "by_top": {k: dict(v) for k, v in by_top.items()},
        "ext_bytes": dict(ext_bytes),
    }


def package_map() -> list[tuple[str, int, int, int]]:
    """(package dir, .py files, .md files, bytes) under quant_nanggroe/."""
    base = ROOT / "quant_nanggroe"
    if not base.is_dir():
        return []
    rows = []
    for r, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d not in GENERATED_DIRS]
        py = [f for f in files if f.endswith(".py") and f != "__init__.py"]
        md = [f for f in files if f.endswith(".md")]
        if not py and not md:
            continue
        size = sum(
            (Path(r) / f).stat().st_size
            for f in files
            if f.endswith((".py", ".md"))
        )
        rows.append((r.replace(os.sep, "/"), len(py), len(md), size))
    return sorted(rows, key=lambda x: -x[1])


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def render(d: dict) -> str:
    t = d["totals"]
    out: list[str] = []
    w = out.append
    w("# Repo File Index")
    w("")
    w("**Generated by `scripts/build_file_index.py`. Do not hand-edit.**")
    w("")
    w("```bash")
    w('PYTHONPATH="" python scripts/build_file_index.py')
    w("```")
    w("")
    w("This is the bigger-picture map: what exists, how much of it is product,")
    w("and how much is weight that merely looks like code. Regenerating is the")
    w("entire maintenance cost, which is the point.")
    w("")

    # ── headline ──────────────────────────────────────────────────────────
    w("## Headline")
    w("")
    w("| | files | size |")
    w("|---|---:|---:|")
    w(f"| **Everything on disk** | {d['all_files']:,} | {human(d['all_bytes'])} |")
    w(f"| **Live product** | {t['live_files']:,} | {human(t['live_bytes'])} |")
    w(f"| **Archival / backups** | {t['archival_files']:,} | {human(t['archival_bytes'])} |")
    w(f"| **Build output / generated** | {t['generated_files']:,} | {human(t['generated_bytes'])} |")
    w("")
    not_product = t["archival_files"] + t["generated_files"]
    if d["all_files"]:
        pct = 100.0 * not_product / d["all_files"]
        pct_b = 100.0 * (t["archival_bytes"] + t["generated_bytes"]) / d["all_bytes"] if d["all_bytes"] else 0
        w(f"**{pct:.0f}% of the files and {pct_b:.0f}% of the bytes on disk are NOT")
        w("product** — backups, dead code, old scripts, and compiler cache. None")
        w("of it ships. Any statement about this codebase that quotes the raw file")
        w("count or the raw repo size is quoting a number mostly made of residue.")
        w("")
        w(f"Generated output alone is {human(t['generated_bytes'])}. The single")
        w("largest is a turbopack `.sst` cache file; those are binary compiler")
        w("artefacts that merely carry a `.json`-adjacent name, so counting them")
        w("by extension made `.json` look like 70% of the repo when it is not.")
        w("")

    # ── by extension ──────────────────────────────────────────────────────
    w("## By file type")
    w("")
    w("| type | files | size |")
    w("|---|---:|---:|")
    for ext, n in sorted(d["by_ext"].items(), key=lambda kv: -kv[1])[:20]:
        w(f"| `{ext}` | {n:,} | {human(d['ext_bytes'][ext])} |")
    w("")

    # ── package map ───────────────────────────────────────────────────────
    w("## Product package map")
    w("")
    w("`quant_nanggroe/` — the shipped system, by package.")
    w("")
    w("| package | .py | .md | size |")
    w("|---|---:|---:|---:|")
    for path, py, md, size in package_map()[:40]:
        w(f"| `{path}` | {py} | {md} | {human(size)} |")
    w("")

    # ── top-level ─────────────────────────────────────────────────────────
    w("## Top-level directories")
    w("")
    w("| dir | files | dominant types |")
    w("|---|---:|---|")
    rows = []
    for top, exts in d["by_top"].items():
        n = sum(exts.values())
        dom = ", ".join(
            f"{e} {c}" for e, c in sorted(exts.items(), key=lambda kv: -kv[1])[:3]
        )
        rows.append((top, n, dom))
    for top, n, dom in sorted(rows, key=lambda x: -x[1]):
        if top in ARCHIVAL_DIRS:
            kind = " *(archival)*"
        elif top in GRAPHIFY_DIRS:
            kind = " *(generated)*"
        else:
            kind = ""
        w(f"| `{top}`{kind} | {n:,} | {dom} |")
    w("")
    return "\n".join(out) + "\n"


def main() -> int:
    d = collect()
    DOCS.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(d, indent=2, sort_keys=True), encoding="utf-8")
    MD_OUT.write_text(render(d), encoding="utf-8")
    t = d["totals"]
    print(f"wrote {MD_OUT.relative_to(ROOT)}")
    print(f"wrote {JSON_OUT.relative_to(ROOT)}")
    print(f"  {d['all_files']:,} files / {human(d['all_bytes'])} total")
    print(f"  {t['live_files']:,} live  ({human(t['live_bytes'])})")
    print(f"  {t['archival_files']:,} archival ({human(t['archival_bytes'])})")
    print(f"  {t['generated_files']:,} generated ({human(t['generated_bytes'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())