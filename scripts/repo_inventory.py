#!/usr/bin/env python
"""Measured inventory of qna_main and the separate qna_rust workspace.

This is a reporting tool, not a migration engine. It walks both trees, counts
files and lines by extension, reads the Rust workspace membership, and compares
the Rust migration ledger against the files that actually exist in qna_main.
It never edits either repository and never claims parity.

Usage:
    python scripts/repo_inventory.py [--rust-root PATH] [--json PATH] [--md PATH]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_RUST = Path(os.environ.get("QNA_RUST_ROOT", REPO.parent / "qna_rust"))

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "target", "dist",
    "build", ".next", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".idea", ".vscode", "coverage", "htmlcov", ".tox", ".tmp_windows_ops",
}
SKIP_PARTS = {".tmp_windows_ops"}
TEXT_LIMIT = 2_000_000


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def walk_files(root: Path) -> list[Path]:
    """All non-generated source/config/doc files, skipping build and VCS trees."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS and not any(p in (rel_dir / d).parts for p in SKIP_PARTS)
        ]
        for name in filenames:
            path = Path(dirpath) / name
            try:
                if path.is_symlink():
                    continue
            except OSError:
                continue
            found.append(path)
    return found


def count_lines(path: Path) -> int | None:
    try:
        if path.stat().st_size > TEXT_LIMIT:
            return None
        with path.open("rb") as fh:
            chunk = fh.read(4096)
            if b"\x00" in chunk:
                return None
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return None


def summarize(root: Path) -> dict:
    files = walk_files(root)
    by_ext: Counter[str] = Counter()
    lines_by_ext: Counter[int] = Counter()
    unreadable: list[str] = []
    top_dirs: Counter[str] = Counter()
    for path in files:
        rel = path.relative_to(root)
        ext = path.suffix.lower() or "<none>"
        by_ext[ext] += 1
        top_dirs[rel.parts[0] if len(rel.parts) > 1 else "<root>"] += 1
        n = count_lines(path)
        if n is None:
            if ext in {".py", ".rs", ".ts", ".tsx", ".js", ".jsx", ".md", ".toml", ".json", ".yaml", ".yml", ".csv"}:
                unreadable.append(str(rel))
        else:
            lines_by_ext[ext] += n
    return {
        "root": str(root),
        "head": _git(root, "rev-parse", "--short", "HEAD"),
        "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD"),
        "file_count": len(files),
        "by_extension": dict(by_ext.most_common()),
        "lines_by_extension": dict(lines_by_ext.most_common()),
        "top_level": dict(top_dirs.most_common()),
        "unreadable_text_files": unreadable,
    }


def rust_members(rust_root: Path) -> list[dict]:
    cargo = rust_root / "Cargo.toml"
    if not cargo.exists():
        return []
    text = cargo.read_text(encoding="utf-8")
    start = text.find("members = [")
    if start < 0:
        return []
    end = text.find("]", start)
    members = []
    for raw in text[start:end].splitlines():
        raw = raw.strip().strip('",')
        if not raw or raw == "members = [":
            continue
        crate = rust_root / raw
        src = crate / "src"
        loc = 0
        rs_files = 0
        if src.exists():
            for p in src.rglob("*.rs"):
                n = count_lines(p)
                if n is not None:
                    loc += n
                    rs_files += 1
        members.append({"name": raw, "has_lib": (src / "lib.rs").exists(),
                        "has_main": (src / "main.rs").exists(),
                        "rs_files": rs_files, "src_lines": loc})
    return members


def coverage(rust_root: Path, main_files: set[str]) -> dict:
    path = rust_root / "COVERAGE.csv"
    if not path.exists():
        return {"present": False}
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    dispositions = Counter(r.get("disposition", "") for r in rows)
    port = [r for r in rows if r.get("disposition", "").startswith("PORT-")]
    missing = sorted(r["path"] for r in port if r["path"] not in main_files)
    stale = rust_root / "STALE_PATH_DISPOSITION_2026-12-12.csv"
    stale_rows = []
    if stale.exists():
        stale_rows = list(csv.DictReader(stale.open(encoding="utf-8-sig")))
    return {
        "present": True,
        "rows": len(rows),
        "dispositions": dict(dispositions.most_common()),
        "port_targets": len(port),
        "port_targets_missing_in_main": len(missing),
        "port_targets_missing_sample": missing[:40],
        "stale_disposition_rows": len(stale_rows),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust-root", default=str(DEFAULT_RUST))
    ap.add_argument("--json", default=str(REPO / "results" / "repo_inventory_2026-12-12.json"))
    ap.add_argument("--md", default=str(REPO / "docs" / "auto" / "REPO_INVENTORY_2026-12-12.md"))
    args = ap.parse_args()

    rust_root = Path(args.rust_root).resolve()
    main_sum = summarize(REPO)
    rust_sum = summarize(rust_root) if rust_root.exists() else {"missing": True}
    main_files = {str(p.relative_to(REPO)).replace("\\", "/") for p in walk_files(REPO)}
    cov = coverage(rust_root, main_files)
    members = rust_members(rust_root) if rust_root.exists() else []

    payload = {
        "schema": "qna.repo_inventory.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "qna_main": main_sum,
        "qna_rust": rust_sum,
        "rust_workspace_members": members,
        "migration_coverage": cov,
        "notes": [
            "Counts are filesystem measurements, not claims of parity or wiring.",
            "Migration PORT targets require native implementation and parity evidence.",
            "Stale source paths are not restored; they are historical or deleted.",
        ],
    }
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def rows(counter: dict, keys: list[str]) -> str:
        return "\n".join(f"| `{k}` | {counter.get(k, 0):,} |" for k in keys)

    exts = [".py", ".rs", ".md", ".ts", ".tsx", ".js", ".json", ".toml", ".yaml", ".csv"]
    md = [
        "# Repository inventory — 2026-12-12",
        "",
        "**Generated by `scripts/repo_inventory.py`; do not hand-edit.**",
        "",
        f"Generated: {payload['generated_at']}",
        "",
        "## qna_main",
        "",
        f"- Root: `{main_sum['root']}` · branch `{main_sum['branch']}` · HEAD `{main_sum['head']}`",
        f"- Files (excluding build/VCS/dependency trees): **{main_sum['file_count']:,}**",
        f"- Unreadable text files: **{len(main_sum['unreadable_text_files'])}**",
        "",
        "| Extension | Files | Lines |",
        "|---|---:|---:|",
    ]
    for ext in exts:
        md.append(f"| `{ext}` | {main_sum['by_extension'].get(ext, 0):,} | {main_sum['lines_by_extension'].get(ext, 0):,} |")
    md += ["", "## qna_rust (separate project)", ""]
    if rust_sum.get("missing"):
        md.append(f"**MISSING:** `{rust_root}`")
    else:
        md += [
            f"- Root: `{rust_sum['root']}` · branch `{rust_sum['branch']}` · HEAD `{rust_sum['head']}`",
            f"- Files: **{rust_sum['file_count']:,}**",
            f"- Unreadable text files: **{len(rust_sum['unreadable_text_files'])}**",
            f"- Workspace members: **{len(members)}**",
            "",
            "| Extension | Files | Lines |",
            "|---|---:|---:|",
        ]
        for ext in exts:
            md.append(f"| `{ext}` | {rust_sum['by_extension'].get(ext, 0):,} | {rust_sum['lines_by_extension'].get(ext, 0):,} |")
        md += ["", "### Workspace members", "", "| Crate | src/*.rs | src lines | lib | main |", "|---|---:|---:|---|---|"]
        for m in members:
            md.append(f"| `{m['name']}` | {m['rs_files']} | {m['src_lines']:,} | {m['has_lib']} | {m['has_main']} |")
    md += ["", "## Migration ledger", ""]
    if cov.get("present"):
        md += [
            f"- Ledger rows: **{cov['rows']:,}**",
            f"- Port targets: **{cov['port_targets']:,}**",
            f"- Port targets whose source path is absent from qna_main now: **{cov['port_targets_missing_in_main']:,}**",
            f"- Stale-path disposition rows: **{cov['stale_disposition_rows']:,}**",
            "",
            "| Disposition | Rows |",
            "|---|---:|",
        ]
        for k, v in cov["dispositions"].items():
            md.append(f"| `{k}` | {v:,} |")
        md += [
            "",
            "A port target is not parity. Each requires native implementation, wiring,",
            "and acceptance evidence before it can be called migrated.",
        ]
    else:
        md.append(f"Ledger not found at `{rust_root / 'COVERAGE.csv'}`.")
    md += ["", "## Limits", ""]
    md += [f"- {n}" for n in payload["notes"]]
    Path(args.md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.md).write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote {args.json}")
    print(f"wrote {args.md}")
    print(f"qna_main files={main_sum['file_count']} py={main_sum['by_extension'].get('.py', 0)} "
          f"md={main_sum['by_extension'].get('.md', 0)} unreadable={len(main_sum['unreadable_text_files'])}")
    if not rust_sum.get("missing"):
        print(f"qna_rust files={rust_sum['file_count']} rs={rust_sum['by_extension'].get('.rs', 0)} "
              f"members={len(members)}")
        print(f"port_targets={cov.get('port_targets')} missing_sources={cov.get('port_targets_missing_in_main')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
