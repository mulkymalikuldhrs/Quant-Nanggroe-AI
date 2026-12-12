"""Weekly secret/dependency scan for QNA (read-only).

Exit 1 on any HIGH finding, 0 otherwise. Prints a summary table.
Never prints a secret value itself — only file:line and pattern name (redacted).

Usage:
    PYTHONPATH= .venv/Scripts/python.exe scripts/weekly_secret_scan.py

Scans tracked and non-ignored untracked worktree files. Synthetic test vectors
must be annotated with the secret-scan-fixture marker; fixture-only test files
may use secret-scan-fixture-file in their first ten lines.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path.cwd()

# ── Secret patterns (regex → label) ─────────────────────────────────────────
SECRET_PATTERNS = [
    (r"sk-[A-Za-z0-9]{20,}", "OPENAI_API_KEY"),
    (r"ghp_[A-Za-z0-9]{36,}", "GITHUB_PERSONAL_ACCESS_TOKEN"),
    (r"github_pat_[A-Za-z0-9_]{20,}", "GITHUB_FINE_GRAINED_PAT"),
    (r"glpat-[A-Za-z0-9_-]{20,}", "GITLAB_PERSONAL_ACCESS_TOKEN"),
    (r"AKIA[0-9A-Z]{16}", "AWS_ACCESS_KEY_ID"),
    (r"xoxb-[A-Za-z0-9-]{20,}", "SLACK_BOT_TOKEN"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "PRIVATE_KEY_HEADER"),
    (r"-----BEGIN [A-Z ]*EC PRIVATE KEY-----", "PRIVATE_KEY_HEADER"),
    (
        r"(?i)(?P<name>bearer|token|secret|api[_-]?key|password|passwd|pwd)"
        r"\s*[:=]\s*(?P<quote>['\"])(?P<value>[^'\"\n]{8,})(?P=quote)",
        "BEARER_OR_SECRET_ASSIGNMENT",
    ),
]

# Values that look like an assignment but are not secrets: env indirection,
# type annotations, documented placeholders, and template markers.
_NON_SECRET_PREFIX = re.compile(
    r"(?i)^(process\.env|os\.environ|os\.getenv|env\(|import\.meta\.env|\$\{|\.\.\.)"
)
_NON_SECRET_TYPE = re.compile(
    r"^(Optional|Union|Literal|Callable|Sequence|Mapping|Iterable|str|int|float|bool|"
    r"bytes|list|dict|set|tuple|Any|Path|None|True|False)\b"
)
_NON_SECRET_TOKENS = (
    "your-", "your_", "yourkey", "example", "placeholder", "changeme", "change-me",
    "change_me", "dummy", "xxxx", "redacted", "todo", "sample", "-here", "_here",
    "not-real", "irrelevant", "ignored", "not-a-number", "test-key", "testkey",
    "sentinel", "fake",
)


def _looks_non_secret(value: str) -> bool:
    """True for env references, type annotations and documented placeholders."""
    v = value.strip()
    if not v:
        return True
    if v.startswith(("<", "{", "$", "...")) or v.endswith((">", "...", "\\")):
        return True
    if _NON_SECRET_PREFIX.match(v) or _NON_SECRET_TYPE.match(v):
        return True
    low = v.lower()
    if any(tok in low for tok in _NON_SECRET_TOKENS):
        return True
    # A dotted config path ("llm.providers.x.api_key"), an enum-like
    # identifier, or a bare number/URL is config, not a credential.
    if low.count(".") >= 2 and re.fullmatch(r"[a-z0-9_.]+", low):
        return True
    if not re.search(r"[A-Z]", v) and not re.search(r"[^a-z0-9_-]", v):
        return True
    return bool(re.fullmatch(r"[0-9._:/%-]+", v))


# ── Dependency manifest checks ──────────────────────────────────────────────
MANIFESTS = [
    ("pyproject.toml", "python"),
    ("requirements.txt", "python"),
    ("requirements-dev.txt", "python"),
    ("dashboard/package.json", "node"),
]


def _run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)


def git_tracked_files() -> list[Path]:
    """Return tracked plus non-ignored untracked worktree files."""
    tracked = _run(["git", "ls-files", "-z"], cwd=REPO)
    untracked = _run(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=REPO)
    if tracked.returncode != 0 or untracked.returncode != 0:
        return []
    names = set(tracked.stdout.split("\0")) | set(untracked.stdout.split("\0"))
    excluded = {".git", ".venv", "node_modules", ".next", "target", "__pycache__"}
    out: list[Path] = []
    for name in sorted(n for n in names if n):
        p = REPO / name
        if not p.is_file():
            continue
        rel = p.relative_to(REPO)
        # Exclude relative to the repo root, not by any component in the
        # absolute path: a repo living under a directory named "target" must
        # still be scanned.
        if rel.parts[0] in excluded or "__pycache__" in rel.parts:
            continue
        out.append(p)
    return out


def scan_secrets(files: list[Path]) -> list[dict]:
    findings: list[dict] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        lines = text.splitlines()
        if any("secret-scan-fixture-file" in line for line in lines[:10]):
            continue
        rel = path.relative_to(REPO).as_posix()
        for lineno, line in enumerate(lines, start=1):
            if "secret-scan-fixture" in line:
                continue
            for pat, label in SECRET_PATTERNS:
                m = re.search(pat, line)
                if not m:
                    continue
                if label == "BEARER_OR_SECRET_ASSIGNMENT" and _looks_non_secret(
                    m.group("value")
                ):
                    continue
                findings.append({
                        "severity": "HIGH",
                        "category": "secret",
                        "file": rel,
                        "line": lineno,
                        "pattern": label,
                        "value": "REDACTED",
                    })
    return findings


def _is_pinned(spec: str) -> bool:
    spec = spec.strip()
    if not spec or spec.startswith("#") or spec.startswith("-"):
        return False
    return any(op in spec for op in ("==", "===", "~=", "<=", ">=", "<", ">"))


def scan_dependencies() -> list[dict]:
    findings: list[dict] = []
    for name, lang in MANIFESTS:
        p = REPO / name
        if not p.is_file():
            continue
        rel = p.relative_to(REPO).as_posix()
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if name == "pyproject.toml":
            # uv.lock is the reproducible resolver output used by the project.
            if (REPO / "uv.lock").is_file():
                continue
            # Without a lockfile, flag lower-bound-only dependency declarations.
            for lineno, line in enumerate(text.splitlines(), start=1):
                m = re.search(r'"([A-Za-z0-9_.-]+)\s*>=\s*[^,"]+"', line)
                if m:
                    findings.append({
                        "severity": "MEDIUM",
                        "category": "dependency",
                        "file": rel,
                        "line": lineno,
                        "pattern": "UNPINNED_DEPENDENCY",
                        "value": f"{m.group(1)}>=",
                    })
        elif name.startswith("requirements"):
            for lineno, line in enumerate(text.splitlines(), start=1):
                line = line.strip()
                if line and not line.startswith("#") and not line.startswith("-"):
                    if not _is_pinned(line):
                        findings.append({
                            "severity": "MEDIUM",
                            "category": "dependency",
                            "file": rel,
                            "line": lineno,
                            "pattern": "UNPINNED_DEPENDENCY",
                            "value": line[:40],
                        })
        elif name.endswith("package.json"):
            manifest_dir = p.parent
            if any((manifest_dir / lock).is_file() for lock in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock")):
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            for section in ("dependencies", "devDependencies"):
                deps = data.get(section, {}) or {}
                for lineno, (key, val) in enumerate(deps.items(), start=1):
                    if not isinstance(val, str) or not any(op in val for op in ("^", "~", ">=", "<", "==")):
                        findings.append({
                            "severity": "MEDIUM",
                            "category": "dependency",
                            "file": rel,
                            "line": lineno,
                            "pattern": "UNPINNED_DEPENDENCY",
                            "value": key,
                        })
    return findings


def main() -> int:
    files = git_tracked_files()
    secret_findings = scan_secrets(files)
    dep_findings = scan_dependencies()
    all_findings = secret_findings + dep_findings

    high = [f for f in all_findings if f["severity"] == "HIGH"]
    med = [f for f in all_findings if f["severity"] == "MEDIUM"]

    print("=== Weekly Secret/Dependency Scan ===")
    print(f"Files scanned: {len(files)}")
    print()
    if all_findings:
        print(f"{'SEV':<6} {'CAT':<12} {'PATTERN':<32} {'VALUE':<10} {'FILE:LINE'}")
        print("-" * 75)
        for f in all_findings:
            print(f"{f['severity']:<6} {f['category']:<12} {f['pattern']:<32} {f['value']:<10} {f['file']}:{f['line']}")
        print()
    print(f"HIGH findings:  {len(high)}")
    print(f"MEDIUM findings:{len(med)}")
    print()
    if high:
        print("RESULT: FAIL — HIGH secret/dependency findings present")
        return 1
    if med:
        print("RESULT: WARN — unpinned dependencies present (non-blocking)")
        return 0
    print("RESULT: PASS — no secret/dependency findings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
