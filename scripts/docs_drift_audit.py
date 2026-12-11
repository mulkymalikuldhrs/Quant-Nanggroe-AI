"""Docs drift audit — verify file:line and backticked path claims in markdown files.

Scans docs/*.md and root *.md for syntactically verifiable claims:
- file:line references (e.g., "scripts/foo.py:42", "docs/bar.md:10-20")
- backticked paths (e.g., `scripts/foo.py`, `data/file.json`)

Reports DRIFT rows for missing files, out-of-range lines, non-existent paths.
No LLM, no guessing — only claims that are syntactically verifiable.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import NamedTuple


def find_markdown_files(root: Path) -> list[Path]:
    """Find all live markdown files in docs/ and repo root."""
    files = []
    # docs/*.md
    docs_dir = root / "docs"
    if docs_dir.exists():
        for f in docs_dir.rglob("*.md"):
            # Skip archived/auto-generated
            rel = f.relative_to(root)
            parts = set(rel.parts)
            if "archive" in parts or "_attic" in parts or "auto" in parts:
                continue
            files.append(f)
    # root *.md
    for f in root.glob("*.md"):
        rel = f.relative_to(root)
        parts = set(rel.parts)
        if "archive" in parts or "_attic" in parts or "auto" in parts:
            continue
        files.append(f)
    return sorted(files)


# Patterns to find verifiable claims
# file:line or file:start-end (e.g., "scripts/foo.py:42", "docs/bar.md:10-20")
FILE_LINE_RE = re.compile(
    r'(?<![`\w/.-])'  # not preceded by backtick, word char, slash, dot, or hyphen
    r'([a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*)'  # path with forward slashes
    r':(\d+)(?:-(\d+))?'  # :line or :start-end
    r'(?![`\w])'  # not followed by backtick or word char
)

# backticked paths: `path/to/file.ext` or `path/to/dir/` or `path:line` or `path:start-end`
BACKTICK_PATH_RE = re.compile(r'`(?!C:|D:|E:)([a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*:?\d*(?:-\d+)?)`')


class DriftRow(NamedTuple):
    source_file: str
    source_line: int
    claim_type: str  # "file:line" or "backtick-path"
    claim_text: str
    target_path: str
    issue: str  # "missing-file", "line-out-of-range", "path-not-exist"


def get_line_count(path: Path) -> int:
    """Return number of lines in file, or -1 if not found/not readable."""
    try:
        return len(path.read_text(encoding="utf-8").splitlines())
    except Exception:
        return -1


_BASENAME_INDEX: dict[str, dict[str, Path]] = {}
_INDEX_SKIP = {".git", ".venv", "node_modules", "archive", "_attic", "__pycache__", ".next", ".pytest-tmp"}


def _basename_index(root: Path, suffix: bool = False) -> dict:
    """Lazily index file basenames (or path suffixes) under root.

    Skips vendor and archive trees so a stale archived copy never satisfies a
    live documentation claim.
    """
    key = str(root.resolve())
    index = _BASENAME_INDEX.get(key)
    if index is None:
        index = {"basenames": {}, "suffixes": {}}
        for path in root.rglob("*"):
            if any(part in _INDEX_SKIP for part in path.relative_to(root).parts):
                continue
            if not path.is_file():
                continue
            index["basenames"].setdefault(path.name, path)
            parts = path.relative_to(root).as_posix().split("/")
            for i in range(len(parts)):
                index["suffixes"].setdefault("/" + "/".join(parts[i:]), []).append(path)
        _BASENAME_INDEX[key] = index
    return index["suffixes"] if suffix else index["basenames"]


def _resolve_safe(root: Path, target_rel: str) -> Path | None:
    """Resolve target_rel under root, returning None if it escapes root.

    Docs cite paths both from the repo root and from package roots
    (`engine/risk/kill_switch.py` means `quant_nanggroe/engine/risk/...`), and
    often by bare filename (`plan_lint.py`), so try those in order and return
    the first that exists.
    """
    root_resolved = root.resolve()
    for prefix in ("", "quant_nanggroe", "dashboard"):
        candidate = target_rel if not prefix else f"{prefix}/{target_rel}"
        try:
            target_path = (root_resolved / candidate).resolve()
            target_path.relative_to(root_resolved)
        except Exception:
            continue
        if target_path.exists():
            return target_path
    if "/" not in target_rel:
        found = _basename_index(root).get(target_rel)
        if found is not None:
            return found
    else:
        # Docs often cite a package-relative tail (`routes/__init__.py`).
        suffix = "/" + target_rel.replace("\\", "/")
        matches = _basename_index(root, suffix=True).get(suffix)
        if matches:
            return matches[0]
    # Nothing exists: return the root-relative path if it stays inside root,
    # so the caller reports missing-file rather than silently skipping.
    try:
        fallback = (root_resolved / target_rel).resolve()
        fallback.relative_to(root_resolved)
        return fallback
    except Exception:
        return None


def check_file_line_claim(source_file: Path, line_num: int, claim: str, root: Path) -> DriftRow | None:
    """Check a file:line or file:start-end claim."""
    m = FILE_LINE_RE.fullmatch(claim)
    if not m:
        return None
    target_rel, start_str, end_str = m.groups()
    # `02:07` in a timeline is a clock time, not a file reference.
    if not is_path_like(target_rel):
        return None
    start = int(start_str)
    end = int(end_str) if end_str else start

    target_path = _resolve_safe(root, target_rel)
    if target_path is None:
        return DriftRow(
            source_file=str(source_file.relative_to(root)),
            source_line=line_num,
            claim_type="file:line",
            claim_text=claim,
            target_path=target_rel,
            issue="missing-file",
        )

    line_count = get_line_count(target_path)

    if line_count == -1:
        return DriftRow(
            source_file=str(source_file.relative_to(root)),
            source_line=line_num,
            claim_type="file:line",
            claim_text=claim,
            target_path=target_rel,
            issue="missing-file",
        )

    if start < 1 or start > line_count:
        return DriftRow(
            source_file=str(source_file.relative_to(root)),
            source_line=line_num,
            claim_type="file:line",
            claim_text=claim,
            target_path=target_rel,
            issue=f"line-out-of-range (file has {line_count} lines)",
        )

    if end > line_count:
        return DriftRow(
            source_file=str(source_file.relative_to(root)),
            source_line=line_num,
            claim_type="file:line",
            claim_text=claim,
            target_path=target_rel,
            issue=f"line-out-of-range (file has {line_count} lines)",
        )

    return None


_PATH_EXTS = {
    "py", "md", "json", "toml", "yml", "yaml", "ts", "tsx", "js", "jsx", "sh",
    "txt", "cfg", "ini", "db", "csv", "log", "sql", "html", "css", "lock",
}
_RUNTIME_PREFIXES = ("data/", "logs/", "log/", "runtime/", "tmp/", "archive/")


def is_path_like(token: str) -> bool:
    """True when `token` names a file path rather than an identifier or number."""
    if token.startswith(("./", "../", "/")):
        return True
    if token == ".env" or token.startswith(".env."):
        return True
    last = token.rsplit("/", 1)[-1]
    name, _, ext = last.rpartition(".")
    if "/" in token:
        # `utils/time.is_market_open` is a symbol, not a file.
        return not name or ext.lower() in _PATH_EXTS
    return bool(name) and ext.lower() in _PATH_EXTS


def is_runtime_artifact(token: str) -> bool:
    """True for paths that legitimately do not exist on a clean clone."""
    lowered = token.lower()
    if lowered.startswith(_RUNTIME_PREFIXES):
        return True
    if lowered in {".env", "scheduler.lock", "risk_config.json"} or lowered.endswith((".lock", "_state.json")):
        return True
    return False


def check_backtick_path_claim(source_file: Path, line_num: int, claim: str, root: Path) -> DriftRow | None:
    """Check a backticked path claim."""
    m = BACKTICK_PATH_RE.fullmatch(claim)
    if not m:
        return None
    target_rel = m.group(1)

    # Only real path claims count. Dotted identifiers (`MarketType.CRYPTO`,
    # `logger.error`) and number literals (`0.1`, `2.5`) are prose.
    if not is_path_like(target_rel):
        return None
    # Runtime artifacts (DBs, env files, state) are absent by design on a clean
    # clone; their absence is not documentation drift.
    if is_runtime_artifact(target_rel):
        return None

    target_path = _resolve_safe(root, target_rel)
    if target_path is None or not target_path.exists():
        return DriftRow(
            source_file=str(source_file.relative_to(root)),
            source_line=line_num,
            claim_type="backtick-path",
            claim_text=claim,
            target_path=target_rel,
            issue="path-not-exist",
        )

    return None


def audit(root: Path) -> list[DriftRow]:
    """Run the drift audit, return list of drift rows."""
    drifts: list[DriftRow] = []
    md_files = find_markdown_files(root)

    # Pattern for file:line WITHOUT the backtick lookbehind (for checking inner content)
    FILE_LINE_RE_INNER = re.compile(
        r'(?<![\w/.-])'  # not preceded by word char, slash, dot, or hyphen
        r'([a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*)'  # path with forward slashes
        r':(\d+)(?:-(\d+))?'  # :line or :start-end
        r'(?![\w])'  # not followed by word char
    )

    for md_file in md_files:
        try:
            content = md_file.read_text(encoding="utf-8")
        except Exception:
            continue

        lines = content.splitlines()
        for i, line in enumerate(lines, 1):
            # Find file:line claims (not inside backticks)
            for match in FILE_LINE_RE.finditer(line):
                claim = match.group(0)
                drift = check_file_line_claim(md_file, i, claim, root)
                if drift:
                    drifts.append(drift)

            # Find backticked claims
            for match in BACKTICK_PATH_RE.finditer(line):
                claim = match.group(0)
                inner = claim[1:-1]  # strip backticks

                # Check if inner content is a file:line pattern
                inner_match = FILE_LINE_RE_INNER.fullmatch(inner)
                if inner_match:
                    # Treat as file:line claim
                    drift = check_file_line_claim(md_file, i, inner, root)
                    if drift:
                        # Preserve original claim text with backticks for reporting
                        drift = drift._replace(claim_text=claim)
                        drifts.append(drift)
                else:
                    # Regular backticked path
                    drift = check_backtick_path_claim(md_file, i, claim, root)
                    if drift:
                        drifts.append(drift)

    return drifts


def render_table(drifts: list[DriftRow]) -> str:
    """Render drift rows as Markdown table."""
    if not drifts:
        return "No drift detected.\n"

    headers = ["Source File", "Line", "Claim Type", "Claim", "Target", "Issue"]
    rows = []
    for d in drifts:
        rows.append([
            d.source_file,
            str(d.source_line),
            d.claim_type,
            f"`{d.claim_text}`",
            d.target_path,
            d.issue,
        ])

    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(cell))

    # Build table
    def fmt_row(cells):
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, col_widths)) + " |"

    sep = "|" + "|".join("-" * (w + 2) for w in col_widths) + "|"

    out = [fmt_row(headers), sep]
    for row in rows:
        out.append(fmt_row(row))
    return "\n".join(out) + "\n"


def _normalise_claim_path(value: str) -> str:
    """Normalise a claim for allowlist comparison without eating real chars.

    ``str.lstrip("./")`` strips any *character* in the set, so ``../foo``
    becomes ``foo`` and a legitimate leading dot is lost. Only the literal
    ``./`` prefix is a path qualifier.
    """
    text = value.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def load_allowlist(root: Path, path: str) -> set[str]:
    """Read known-missing targets: one `target  # reason` per line."""
    allow_file = Path(path)
    if not allow_file.is_absolute():
        allow_file = root / allow_file
    if not allow_file.exists():
        return set()
    allowed: set[str] = set()
    for raw in allow_file.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            allowed.add(_normalise_claim_path(line))
    return allowed


def _is_allowed(target: str, allowed: set[str]) -> bool:
    normalised = _normalise_claim_path(target)
    return any(normalised == entry or normalised.endswith("/" + entry) for entry in allowed)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".", help="repo root (default: cwd)")
    ap.add_argument("--check", action="store_true", help="exit 1 on drift, 0 if clean")
    ap.add_argument("--write", default="", help="write markdown report to this path")
    ap.add_argument(
        "--allow",
        default="docs/drift-allowlist.txt",
        help="known-missing targets with reasons (default: docs/drift-allowlist.txt)",
    )
    ap.add_argument("--ignore-allowlist", action="store_true", help="report every row, allowlist unused")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    drifts = audit(root)
    allowed = set() if args.ignore_allowlist else load_allowlist(root, args.allow)
    gating = [d for d in drifts if not _is_allowed(d.target_path, allowed)]
    suppressed = len(drifts) - len(gating)
    summary = (
        f"# Docs drift audit\n\n"
        f"Gating rows: **{len(gating)}**. Allowlisted known-missing rows: "
        f"**{suppressed}** (`docs/drift-allowlist.txt`). Total detected: "
        f"**{len(drifts)}**.\n\n"
    )
    report = summary + render_table(gating)

    if args.write:
        out_path = Path(args.write)
        if not out_path.is_absolute():
            out_path = root / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"WROTE: {out_path.as_posix()}")

    if not args.write or args.check:
        print(report)
    if suppressed:
        print(f"ALLOWLISTED: {suppressed} known-missing row(s) (see {args.allow})")

    if args.check:
        return 1 if gating else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())