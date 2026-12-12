from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parent
ROOT = REPORT_DIR.parents[2]
INVENTORY_OUT = REPORT_DIR / "FILE_INVENTORY.csv"
SUMMARY_OUT = REPORT_DIR / "INVENTORY_SUMMARY.json"

EXCLUDED_DIRS = {
    ".git", ".venv", "node_modules", ".next", "target", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".turbo", ".cache",
    ".tox", "site-packages", "coverage", "htmlcov", ".idea", ".vscode",
    ".tmp_windows_ops",
}
EXCLUDED_OUTPUTS = {INVENTORY_OUT.name, SUMMARY_OUT.name}


def git_lines(*args: str) -> set[str]:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, check=True
    )
    return {
        item.decode("utf-8", errors="replace").replace("\\", "/")
        for item in result.stdout.split(b"\0")
        if item
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def category(relative: str) -> str:
    p = relative.lower()
    if p.startswith("dashboard/"):
        return "UI"
    if p.startswith("quant_nanggroe/"):
        return "PYTHON_BACKEND"
    if p.startswith("tests/"):
        return "TESTS"
    if p.startswith("rust/"):
        return "QNA_RUST"
    if p.startswith("external/mt5x/"):
        return "EXTERNAL_MT5X"
    if p.startswith("scripts/"):
        return "TOOLING"
    if p.startswith("docs/"):
        return "DOCUMENTATION"
    if p.startswith("plan/"):
        return "PLANNING"
    if p.startswith("config/"):
        return "CONFIGURATION"
    if p.startswith("data/"):
        return "RUNTIME_DATA"
    return "ROOT_OR_OTHER"


def sensitive_name(relative: str) -> bool:
    name = Path(relative).name.lower()
    return (
        name == ".env"
        or name.startswith(".env.")
        or "secret" in name
        or "credential" in name
        or name.endswith((".bak", ".pem", ".key", ".p12", ".pfx"))
        or name in {"id_rsa", "id_ed25519"}
    )


def main() -> None:
    tracked = git_lines("ls-files", "-z")
    untracked = git_lines("ls-files", "--others", "--exclude-standard", "-z")
    ignored = git_lines("ls-files", "--others", "-i", "--exclude-standard", "-z")

    rows: list[dict[str, object]] = []
    for current, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        base = Path(current)
        for name in names:
            path = base / name
            relative = path.relative_to(ROOT).as_posix()
            if name in EXCLUDED_OUTPUTS:
                continue
            if relative in tracked:
                state = "tracked"
            elif relative in untracked:
                state = "untracked"
            elif relative in ignored:
                state = "ignored"
            else:
                state = "unclassified"
            try:
                size = path.stat().st_size
                digest = sha256(path)
            except OSError as exc:
                size = -1
                digest = f"READ_ERROR:{type(exc).__name__}"
            rows.append({
                "path": relative,
                "category": category(relative),
                "git_state": state,
                "bytes": size,
                "sha256": digest,
                "extension": path.suffix.lower() or "<none>",
                "sensitive_name": sensitive_name(relative),
            })

    rows.sort(key=lambda row: str(row["path"]))
    with INVENTORY_OUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "path", "category", "git_state", "bytes",
                "sha256", "extension", "sensitive_name",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    by_state = Counter(str(row["git_state"]) for row in rows)
    by_category: dict[str, int] = defaultdict(int)
    by_extension: dict[str, int] = defaultdict(int)
    for row in rows:
        by_category[str(row["category"])] += 1
        by_extension[str(row["extension"])] += 1

    missing_tracked = sorted(p for p in tracked if not (ROOT / p).exists())
    walked = {str(row["path"]) for row in rows}
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "repository": str(ROOT),
        "walked_files": len(rows),
        "git_tracked_total": len(tracked),
        "git_untracked_total": len(untracked),
        "git_ignored_total": len(ignored),
        "tracked_missing_from_worktree": missing_tracked,
        "tracked_not_in_walk": sorted(tracked - walked),
        "untracked_not_in_walk": sorted(untracked - walked),
        "ignored_in_walk": sum(1 for row in rows if row["git_state"] == "ignored"),
        "unclassified_in_walk": sum(1 for row in rows if row["git_state"] == "unclassified"),
        "sensitive_name_files_in_walk": sum(1 for row in rows if row["sensitive_name"]),
        "by_git_state_in_walk": dict(sorted(by_state.items())),
        "by_category": dict(sorted(by_category.items())),
        "by_extension": dict(sorted(by_extension.items())),
        "note": "Inventory hashes filenames and bytes only; it does not copy or disclose file contents. Dependency/cache directories listed in EXCLUDED_DIRS are excluded from the walk but remain represented by Git ignored totals.",
    }
    SUMMARY_OUT.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "walked_files": len(rows),
        "tracked": by_state["tracked"],
        "untracked": by_state["untracked"],
        "ignored_in_walk": by_state["ignored"],
        "unclassified": by_state["unclassified"],
        "git_tracked_total": len(tracked),
        "git_untracked_total": len(untracked),
        "git_ignored_total": len(ignored),
        "tracked_missing": len(missing_tracked),
        "sensitive_name_files": summary["sensitive_name_files_in_walk"],
        "inventory": str(INVENTORY_OUT),
        "summary": str(SUMMARY_OUT),
    }, indent=2))


if __name__ == "__main__":
    main()
