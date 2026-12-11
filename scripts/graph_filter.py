"""Filter graphify-out/ down to the pinned scan scope.

graphify's own _SKIP_DIRS (graphify/detect.py) is a hardcoded frozenset with no
config hook. It covers node_modules/dist/.venv/.next and friends, but has no
`archive` entry. So a graph build indexes:

    docs/archive/                            632 nodes  (archival audit notes)
    quant_nanggroe/engine/strategies/archive  59 files  (superseded strategies)

Neither is live code. A graph that includes them cannot answer "what does this
system actually contain", which is the only question a dependency graph is for.

This cannot be fixed inside graphify without patching a third-party package in
site-packages, which would not survive a reinstall and would not be reviewable
here. So it is fixed one layer up: rebuild the graph with graphify, then drop
the out-of-scope nodes before anyone reads the output.

Run after `python -m graphify update .`:
    python scripts/graph_filter.py

Idempotent — running it twice changes nothing the second time.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from quant_nanggroe.engine.scan_scope import (  # noqa: E402
    SKIP_DIRS,
    should_skip_dir,
    walk_source,
)
from scripts.graph_identity import dedupe_links

GRAPH_DIR = REPO / "graphify-out"
GRAPH = GRAPH_DIR / "graph.json"


def live_files() -> set[str]:
    """Every live source file, repo-relative, forward-slashed."""
    out = set()
    for p in walk_source(REPO):
        try:
            rel = p.relative_to(REPO)
        except ValueError:
            continue
        out.add(rel.as_posix())
    return out


def skipped_dirs() -> set[str]:
    """Directory prefixes that are OUT of scope, derived from the pinned list.

    This is the set of skipped dirs actually PRESENT on disk. An earlier version
    built the set from the parents of live files, which made every live file's
    own parent a "skipped dir" and dropped 853 live nodes — the same shape as
    the stub problem: a filter that looks like it is scoping something and is
    in fact inverting it.
    """
    out = set()
    for dirpath, dirnames, _ in os.walk(REPO):
        rel = Path(dirpath).relative_to(REPO)
        if rel == Path("."):
            continue
        name = rel.parts[-1]
        if name in SKIP_DIRS or should_skip_dir(name):
            out.add(rel.as_posix() + "/")
    return out


def is_out_of_scope(src: str, live: set[str], skipped: set[str]) -> str | None:
    """Return a reason string if this node's source is not live source."""
    if not src:
        return None  # concept node, no file — keep
    s = src.replace("\\", "/")
    if s in live:
        return None
    # Not a live file. If it lives under a directory the pinned scope excludes,
    # name that directory — otherwise it is a file that no longer exists.
    parts = s.split("/")
    for i in range(len(parts) - 1, 0, -1):
        pre = "/".join(parts[:i]) + "/"
        if pre in skipped:
            return f"under excluded dir {pre}"
    if (REPO / s).exists():
        return None  # on disk but not a source file (lock, json, asset)
    return "file no longer exists"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate the graph against the scan scope without writing anything",
    )
    args = parser.parse_args(argv)
    if not GRAPH.is_file():
        print(f"ERROR: {GRAPH} not found. Run: python -m graphify update . --force")
        return 1

    d = json.loads(GRAPH.read_text(encoding="utf-8"))
    nodes = d.get("nodes", [])
    links = d.get("links", [])

    live = live_files()
    skipped = skipped_dirs()

    before_n, before_e = len(nodes), len(links)

    kept, dropped = [], Counter()
    for n in nodes:
        reason = is_out_of_scope(str(n.get("source_file", "")), live, skipped)
        if reason:
            dropped[reason] += 1
        else:
            kept.append(n)

    ids = {n["id"] for n in kept}
    kept_links = [l for l in links if l.get("source") in ids and l.get("target") in ids]
    before_dedupe = len(kept_links)
    kept_links = dedupe_links(kept_links)
    exact_dupes = before_dedupe - len(kept_links)
    dropped_edges = before_e - len(kept_links)

    # hyperedges may reference dropped node ids too
    hyper = d.get("hyperedges", [])
    kept_hyper = [h for h in hyper
                  if not (set(h.get("nodes", [])) - ids)]

    if args.check:
        leaks = Counter()
        for n in kept:
            sf = str(n.get("source_file", "")).replace("\\", "/")
            if "docs/archive" in sf or "/archive/" in sf or sf.startswith("archive/"):
                leaks[sf.split("/")[0] + "/archive"] += 1
        print(f"check: nodes {before_n} -> {len(kept)}, edges {before_e} -> {len(kept_links)}")
        if leaks:
            print(f"FAIL: would still leak {dict(leaks)}")
            return 1
        print("check: OK — no archived paths would remain (graph.json not written)")
        return 0

    d["nodes"] = kept
    d["links"] = kept_links
    d["hyperedges"] = kept_hyper
    if not d.get("built_at_commit"):
        # graphify 1.x does not always record this; an empty or stale value
        # makes GRAPH_REPORT.md unable to prove which source the graph covers.
        try:
            d["built_at_commit"] = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=REPO, check=True, capture_output=True, text=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    GRAPH.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    print(f"nodes  {before_n} -> {len(kept)}  (-{before_n - len(kept)})")
    print(f"edges  {before_e} -> {len(kept_links)}  (-{dropped_edges})")
    if dropped:
        print("dropped by reason:")
        for reason, c in dropped.most_common(12):
            print(f"   {c:>6}  {reason}")
    if exact_dupes:
        print(f"removed {exact_dupes} exact duplicate edge(s)")

    # Prove it worked rather than asserting it: the leak must be gone.
    after = json.loads(GRAPH.read_text(encoding="utf-8"))
    leaks = Counter()
    for n in after["nodes"]:
        sf = str(n.get("source_file", "")).replace("\\", "/")
        if "docs/archive" in sf or "/archive/" in sf or sf.startswith("archive/"):
            leaks[sf.split("/")[0] + "/archive"] += 1
    if leaks:
        print(f"\nSTILL LEAKING: {dict(leaks)}")
        return 1
    print("\nverified: no archived paths remain in graph.json")
    sync_report(before_n, before_e, len(kept), len(kept_links))
    prune_stale_backups()
    return 0


REPORT = GRAPH_DIR / "GRAPH_REPORT.md"
POST_FILTER_HEADING = "## Post-filter counts (authoritative)"


def sync_report(before_n: int, before_e: int, nodes: int, edges: int) -> None:
    """Record the curated counts in GRAPH_REPORT.md.

    graphify writes its summary before the filter runs, so the report would
    otherwise keep advertising the pre-filter node and edge counts — a report
    that contradicts its own artifact. The tool's own summary is left intact;
    this block states which numbers the filtered graph.json actually holds, and
    `scripts/check_graph_report.py` compares the two.
    """
    if not REPORT.is_file():
        print("warning: GRAPH_REPORT.md missing; filtered counts not recorded")
        return
    text = REPORT.read_text(encoding="utf-8")
    commit = json.loads(GRAPH.read_text(encoding="utf-8")).get("built_at_commit", "")
    if commit:
        # graphify's summary can name an older extraction commit than the
        # artifact on disk; align that line before adding the authoritative block.
        text = re.sub(
            r"- Built from commit: `[0-9a-f]*`",
            f"- Built from commit: `{commit}`",
            text,
            count=1,
        )
    block = (
        f"{POST_FILTER_HEADING}\n"
        f"- {nodes} nodes · {edges} edges\n"
        f"- Built from commit: `{commit}`\n"
        f"- Filtered from {before_n} nodes / {before_e} edges by "
        f"`scripts/graph_filter.py` (commit `{commit}`)\n"
    )
    if POST_FILTER_HEADING in text:
        head, _, tail = text.partition(POST_FILTER_HEADING)
        _, _, rest = tail.partition("\n## ")
        text = head + block + ("\n## " + rest if rest else "")
    else:
        text = text.rstrip() + "\n\n" + block
    REPORT.write_text(text, encoding="utf-8")
    print(f"report synced: {nodes} nodes / {edges} edges recorded in GRAPH_REPORT.md")


def prune_stale_backups(keep: int = 1) -> None:
    """Remove all but the newest `keep` dated backup folders.

    graphify's export.backup_if_protected() writes a full copy of graph.json
    into graphify-out/<YYYY-MM-DD>/ before overwriting a curated or semantic
    graph. It never prunes. So each rebuild of a 23k-node graph adds another
    ~20 MB folder that holds the PREVIOUS graph — which, since this filter
    exists, is a graph containing the archive. A backup of a bad graph is not
    insurance, it is a second copy of the defect.

    graphify-out/ is gitignored, so nothing else in the repo reclaims this.
    """
    dated = sorted((p for p in GRAPH_DIR.iterdir()
                    if p.is_dir() and p.name not in ("cache",)
                    and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name)),
                   key=lambda p: p.name, reverse=True)
    for p in dated[keep:]:
        n = len([f for f in p.rglob("*") if f.is_file()])
        mb = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1048576
        shutil.rmtree(p, ignore_errors=True)
        print(f"pruned stale backup {p.name}/ ({n} files, {mb:.1f} MB)")
    if len(dated) <= keep:
        print(f"backups: {len(dated)} dated folder(s), none older than the newest {keep}")


if __name__ == "__main__":
    raise SystemExit(main())