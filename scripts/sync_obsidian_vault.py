"""One-directional Obsidian vault sync for Quant-Nanggroe-AI.

Repo is the single source of truth (Tier 1/2/3). The vault is a notebook:
notes are outputs only; evidence stays in the repo; a note never rewrites a measurement.

Usage:
    python scripts/sync_obsidian_vault.py [--vault PATH] [--dry-run]

Default vault: $QNA_VAULT (required when --vault is not passed)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VAULT = os.environ.get("QNA_VAULT")

# (source relative path, note type, subfolder)
SOURCES = [
    ("AGENTS.md", "conventions", "Research"),
    ("CANONICAL.md", "policy", "Research"),
    ("TRUTH.md", "evidence", "Evidence"),
    ("STATUS_INDEX.md", "register", "Evidence"),
    ("CHANGELOG.md", "changelog", "Decisions"),
]


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _iso_utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _front_matter(title: str, note_type: str, source: str,
                  measured_at: str | None, stamp: str) -> str:
    """Front matter as a pure function of the source file.

    `date` used to be wall-clock now, and `measured_at` for TRUTH.md was
    re-stamped on every call. That made `sync()` non-idempotent: every run
    rewrote the notes, so the "skipped" branch was unreachable and
    `test_sync_idempotent` flaked whenever the two runs crossed a second
    boundary. Both stamps now come from the source file's mtime, so repeated
    syncs of an unchanged repo are byte-identical.
    """
    lines = [
        "---",
        f"title: {title}",
        f"date: {stamp[:10]}",
        f"type: {note_type}",
        "status: synced",
        f"source: {source}",
        f"measured_at: {measured_at or 'null'}",
        "strategy: null",
        "supersedes: null",
        "---",
        "",
    ]
    return "\n".join(lines)


def _note_body(source_path: Path) -> str:
    try:
        text = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "(unreadable source)\n"
    # Keep notes compact: first 200 lines max.
    lines = text.splitlines()
    if len(lines) > 200:
        lines = lines[:200] + ["", "... (truncated; see source repo)"]
    return "\n".join(lines) + "\n"


def sync(vault: Path, dry_run: bool = False) -> dict:
    vault = Path(vault)
    created = 0
    updated = 0
    skipped = 0
    errors: list[str] = []

    for rel, note_type, subfolder in SOURCES:
        src = REPO_ROOT / rel
        if not src.is_file():
            errors.append(f"missing source: {rel}")
            continue
        dest_dir = vault / subfolder
        dest = dest_dir / (Path(rel).stem + ".md")
        title = Path(rel).stem
        stamp = _iso_utc(src.stat().st_mtime)
        measured_at = stamp if rel == "TRUTH.md" else None
        content = _front_matter(title, note_type, rel, measured_at, stamp) + _note_body(src)
        content_bytes = content.encode("utf-8")

        if dry_run:
            print(f"[dry-run] would write {dest}")
            continue

        dest_dir.mkdir(parents=True, exist_ok=True)
        if dest.is_file():
            existing = dest.read_bytes()
            if _sha256_bytes(existing) == _sha256_bytes(content_bytes):
                skipped += 1
                continue
            dest.write_bytes(content_bytes)
            updated += 1
        else:
            dest.write_bytes(content_bytes)
            created += 1

    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync QNA docs to Obsidian vault (one-way).")
    parser.add_argument(
        "--vault", default=DEFAULT_VAULT,
        help="Vault root path (default: $QNA_VAULT)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print actions without writing")
    args = parser.parse_args()

    if not args.vault:
        parser.error("--vault is required when QNA_VAULT is not set")
    vault = Path(args.vault)
    result = sync(vault, dry_run=args.dry_run)
    print(f"created={result['created']} updated={result['updated']} skipped={result['skipped']}")
    if result["errors"]:
        for e in result["errors"]:
            print(f"ERROR: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
