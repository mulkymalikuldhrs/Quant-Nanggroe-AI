# secret-scan-fixture-file: embeds synthetic tokens to test the scanner patch only
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]

def mark_lines(rel, predicate, marker, file_marker=False):
    p=ROOT/rel
    lines=p.read_text(encoding="utf-8").splitlines()
    changed=0
    if file_marker:
        if not any(marker in line for line in lines[:10]):
            lines.insert(1, marker)
            changed=1
    else:
        out=[]
        for line in lines:
            if predicate(line) and marker not in line:
                line += ("  " if line.strip() else "") + marker
                changed+=1
            out.append(line)
        lines=out
    p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="")
    return changed

scanner=ROOT/"scripts/weekly_secret_scan.py"
s=scanner.read_text(encoding="utf-8")
s=s.replace(
"""Usage:
    PYTHONPATH= .venv/Scripts/python.exe scripts/weekly_secret_scan.py
""",
"""Usage:
    PYTHONPATH= .venv/Scripts/python.exe scripts/weekly_secret_scan.py

Scans tracked and non-ignored untracked worktree files. Synthetic test vectors
must be annotated with the secret-scan-fixture marker; fixture-only test files
may use secret-scan-fixture-file in their first ten lines.
""",1)
s=s.replace(
"""MANIFESTS = [
    ("pyproject.toml", "python"),
    ("requirements.txt", "python"),
    ("requirements-dev.txt", "python"),
    ("package.json", "node"),
]""",
"""MANIFESTS = [
    ("pyproject.toml", "python"),
    ("requirements.txt", "python"),
    ("requirements-dev.txt", "python"),
    ("dashboard/package.json", "node"),
]""",1)
old="""def git_tracked_files() -> list[Path]:
    \"\"\"Return files tracked by git (excludes .venv/, .uv-cache/, untracked junk).\"\"\"
    cp = _run(["git", "ls-files"], cwd=REPO)
    if cp.returncode != 0:
        return []
    out: list[Path] = []
    for line in cp.stdout.splitlines():
        line = line.strip()
        if line:
            p = REPO / line
            if p.is_file():
                out.append(p)
    return out
"""
new="""def git_tracked_files() -> list[Path]:
    \"\"\"Return tracked plus non-ignored untracked worktree files.\"\"\"
    tracked = _run(["git", "ls-files", "-z"], cwd=REPO)
    untracked = _run(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=REPO)
    if tracked.returncode != 0 or untracked.returncode != 0:
        return []
    names = set(tracked.stdout.split("\\0")) | set(untracked.stdout.split("\\0"))
    excluded = {".git", ".venv", "node_modules", ".next", "target", "__pycache__"}
    out: list[Path] = []
    for name in sorted(n for n in names if n):
        p = REPO / name
        if not p.is_file() or excluded.intersection(p.parts):
            continue
        out.append(p)
    return out
"""
assert s.count(old)==1
s=s.replace(old,new,1)
old="""        rel = path.relative_to(REPO).as_posix()
        for lineno, line in enumerate(text.splitlines(), start=1):
            for pat, label in SECRET_PATTERNS:
"""
new="""        lines = text.splitlines()
        if any("secret-scan-fixture-file" in line for line in lines[:10]):
            continue
        rel = path.relative_to(REPO).as_posix()
        for lineno, line in enumerate(lines, start=1):
            if "secret-scan-fixture" in line:
                continue
            for pat, label in SECRET_PATTERNS:
"""
assert s.count(old)==1
s=s.replace(old,new,1)
old="""        if name == "pyproject.toml":
            # crude scan: find dependency lines that look unpinned (>= without ==)
            for lineno, line in enumerate(text.splitlines(), start=1):
"""
new="""        if name == "pyproject.toml":
            # uv.lock is the reproducible resolver output used by the project.
            if (REPO / "uv.lock").is_file():
                continue
            # Without a lockfile, flag lower-bound-only dependency declarations.
            for lineno, line in enumerate(text.splitlines(), start=1):
"""
assert s.count(old)==1
s=s.replace(old,new,1)
old="""        elif name == "package.json":
            try:
                data = json.loads(text)
"""
new="""        elif name.endswith("package.json"):
            manifest_dir = p.parent
            if any((manifest_dir / lock).is_file() for lock in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock")):
                continue
            try:
                data = json.loads(text)
"""
assert s.count(old)==1
s=s.replace(old,new,1)
scanner.write_text(s,encoding="utf-8",newline="")

# Mark only known synthetic examples; real findings remain visible.
marked={}
marked["dashboard/src/lib/__tests__/categorized-logger.test.ts"]=mark_lines(
    "dashboard/src/lib/__tests__/categorized-logger.test.ts",
    lambda line: "sk-" in line,
    "// secret-scan-fixture",
)
marked["plan/reports/q_gates/Q8_BOOTSTRAP.md"]=mark_lines(
    "plan/reports/q_gates/Q8_BOOTSTRAP.md",
    lambda line: "BEGIN PRIVATE KEY" in line or "sk-abcdef" in line or "AKIA" in line,
    "<!-- secret-scan-fixture -->",
)
marked["tests/test_telegram_bridge.py"]=mark_lines(
    "tests/test_telegram_bridge.py",
    lambda line: "secret =" in line,
    "# secret-scan-fixture",
)
marked["tests/test_weekly_secret_scan.py"]=mark_lines(
    "tests/test_weekly_secret_scan.py",
    lambda line: False,
    "secret-scan-fixture-file: this test module intentionally contains synthetic secret patterns",
    file_marker=True,
)

# Add scanner tests for untracked files, marker scope, and lockfile awareness.
test=ROOT/"tests/test_weekly_secret_scan.py"
t=test.read_text(encoding="utf-8")
addition="""

def test_fixture_marker_suppresses_only_annotated_line(tmp_path):
    result = _run_scan(
        tmp_path,
        {
            "app/config.py": (
                'API_KEY = "sk-abcdef1234567890abcdef1234567890"  # secret-scan-fixture\\\\n'
                'REAL_KEY = "sk-abcdef1234567890abcdef1234567890"\\\\n'
            )
        },
    )
    out = result.stdout + result.stderr
    assert "app/config.py:2" in out
    assert "app/config.py:1" not in out
    assert result.returncode == 1


def test_untracked_worktree_secret_is_scanned(tmp_path):
    (tmp_path / "tracked.py").write_text('value = "safe"\\\\n', encoding="utf-8")
    import subprocess
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "add", "tracked.py"], cwd=tmp_path, capture_output=True, check=True)
    (tmp_path / "scratchpad").mkdir()
    (tmp_path / "scratchpad" / "untracked.py").write_text(
        'API_KEY = "sk-abcdef1234567890abcdef1234567890"\\\\n', encoding="utf-8"
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True
    )
    out = result.stdout + result.stderr
    assert "scratchpad/untracked.py" in out
    assert "sk-abcdef1234567890abcdef1234567890" not in out
    assert result.returncode == 1


def test_lockfiles_suppress_manifest_range_noise(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("weekly_secret_scan", SCRIPT)
    scanner_module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(scanner_module)

    (tmp_path / "pyproject.toml").write_text(
        '[project]\\\\ndependencies = ["demo>=1.0"]\\\\n', encoding="utf-8"
    )
    (tmp_path / "uv.lock").write_text("version = 1\\\\n", encoding="utf-8")
    dashboard = tmp_path / "dashboard"
    dashboard.mkdir()
    (dashboard / "package.json").write_text(
        '{"dependencies":{"demo":"^1.0.0"}}\\\\n', encoding="utf-8"
    )
    (dashboard / "package-lock.json").write_text('{"lockfileVersion":3}\\\\n', encoding="utf-8")
    monkeypatch.setattr(scanner_module, "REPO", tmp_path)
    assert scanner_module.scan_dependencies() == []
"""
if "test_fixture_marker_suppresses_only_annotated_line" not in t:
    t += addition
test.write_text(t,encoding="utf-8",newline="")

print("SECRET_SCAN_PATCH_OK",json.dumps(marked,sort_keys=True))
