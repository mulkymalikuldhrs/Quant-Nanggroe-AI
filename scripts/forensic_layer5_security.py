"""LAYER 5 — Security scan (secrets, injection, dangerous execution).

SECRET HANDLING: matched values are NEVER printed. Only the file, line number,
variable name, and a length/shape hint. If a real credential is found the
report says so without reproducing it.

Run: .venv/Scripts/python.exe scripts/forensic_layer5_security.py
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".next", ".venv",
             ".venv312", "archive", "graphify-out", ".pytest_cache",
             ".mypy_cache", "dist", "build", ".ruff_cache", "sessions"}

# (label, regex, entropy-free shape check applied later)
SECRET_PATTERNS = [
    ("mt5_login/password", re.compile(r"(?i)\b(mt5|metatrader)_(login|password|pass)\b\s*[=:]\s*[\"']?([^\s\"',}]{3,})")),
    ("generic api key", re.compile(r"(?i)\b(api[_-]?key|apikey|secret[_-]?key|access[_-]?token)\b\s*[=:]\s*[\"']?([A-Za-z0-9_\-]{16,})")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer literal", re.compile(r"(?i)authorization\s*[=:]\s*[\"']bearer\s+[A-Za-z0-9._\-]{20,}")),
    ("telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
]

PLACEHOLDER = re.compile(r"(?i)^(your|xxx+|todo|changeme|placeholder|example|dummy|none|null|\.\.\.|\*{3,}|test|dummy_|<[^>]+>|\$\{.*\}|%s|\{\{.*\}\})$")

DANGEROUS_CALLS = [
    ("shell=True subprocess", re.compile(r"subprocess\.(?:run|call|Popen|check_output|check_call)\([^)]*shell\s*=\s*True", re.S)),
    ("os.system", re.compile(r"\bos\.system\s*\(")),
    ("eval", re.compile(r"(?<![\w.])eval\s*\(")),
    ("exec", re.compile(r"(?<![\w.])exec\s*\(")),
    ("pickle.loads", re.compile(r"pickle\.loads?\s*\(")),
    ("yaml.load (unsafe)", re.compile(r"yaml\.load\s*\((?![^)]*Loader\s*=)"),),
    ("torch.load", re.compile(r"torch\.load\s*\((?![^)]*weights_only)")),
    ("verify=False", re.compile(r"verify\s*=\s*False")),
]

SQL_PATTERNS = re.compile(r"(?i)(execute|executemany|raw)\s*\(\s*f?[\"'].*\{.*\}|execute\s*\(\s*f[\"']|\+\s*sql|%s\s*%\s*\(")


def redact(v: str) -> str:
    if len(v) <= 4:
        return f"<{len(v)} chars>"
    return f"<{len(v)} chars, starts {v[:2]}...>"


def iter_files(exts: tuple[str, ...]):
    for p in sorted(REPO.rglob("*")):
        if p.suffix not in exts:
            continue
        rel = p.relative_to(REPO)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        yield p, rel


print("=" * 74)
print("LAYER 5 — SECURITY SCAN  (secret values redacted by design)")
print("=" * 74)

# ── 1. secrets ──────────────────────────────────────────────────────────────
print("\n[5.1] hardcoded secrets")
findings = []
for p, rel in iter_files((".py", ".ts", ".tsx", ".js", ".json", ".yaml", ".yml", ".env", ".ini", ".cfg", ".sh", ".bat")):
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        continue
    if len(text) > 4_000_000:
        continue
    for i, line in enumerate(text.split("\n"), 1):
        if len(line) > 4000:
            continue
        for label, rx in SECRET_PATTERNS:
            m = rx.search(line)
            if not m:
                continue
            val = m.group(m.lastindex) if m.groups() else ""
            if val and PLACEHOLDER.match(val.strip()):
                continue
            if val and re.fullmatch(r"[\d.]+", val):  # versions, ports
                continue
            findings.append((str(rel), i, label, redact(val or "?")))

if findings:
    for rel, ln, label, shape in findings:
        print(f"   LAYER5 {rel}:{ln}  [{label}]  {shape}")
    print(f"\n  -> {len(findings)} candidate(s) requiring rotation review")
else:
    print("  no hardcoded secret candidates found")

# ── 2. .env handling ────────────────────────────────────────────────────────
print("\n[5.2] .env / credentials files on disk")
for p, rel in iter_files((".env", ".env.local", ".env.production")):
    try:
        size = p.stat().st_size
    except OSError:
        size = -1
    print(f"  PRESENT {rel}  ({size} bytes)  <-- is it gitignored?")
gi = REPO / ".gitignore"
if gi.exists():
    g = gi.read_text(encoding="utf-8", errors="replace")
    for key in (".env", "*.env", ".env.local", "risk_config.json", "*.db"):
        print(f"  .gitignore contains {key:22s}: {key in g}")

# ── 3. dangerous execution ──────────────────────────────────────────────────
print("\n[5.3] dangerous execution primitives")
counts: dict[str, list[str]] = {}
for p, rel in iter_files((".py",)):
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        continue
    for label, rx in DANGEROUS_CALLS:
        for m in rx.finditer(text):
            ln = text[:m.start()].count("\n") + 1
            counts.setdefault(label, []).append(f"{rel}:{ln}")
for label, hits in sorted(counts.items(), key=lambda kv: -len(kv[1])):
    print(f"  {label:24s} x{len(hits)}")
    for h in hits[:4]:
        print(f"      {h}")
    if len(hits) > 4:
        print(f"      ... +{len(hits) - 4} more")

# ── 4. SQL string building ──────────────────────────────────────────────────
print("\n[5.4] SQL built by string interpolation")
sql_hits = []
for p, rel in iter_files((".py",)):
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
    except Exception:
        continue
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = getattr(fn, "attr", None) or getattr(fn, "id", None)
        if name not in {"execute", "executemany", "raw", "executescript"}:
            continue
        if not node.args:
            continue
        a = node.args[0]
        risky = isinstance(a, (ast.JoinedStr, ast.BinOp, ast.Mod))
        if risky:
            sql_hits.append(f"{rel}:{getattr(node, 'lineno', '?')}")
if sql_hits:
    print(f"  x{len(sql_hits)}  (f-string / % / + into a SQL call)")
    for h in sql_hits[:15]:
        print(f"      {h}")
    if len(sql_hits) > 15:
        print(f"      ... +{len(sql_hits) - 15} more")
else:
    print("  none detected")

# ── 5. auth surface ─────────────────────────────────────────────────────────
print("\n[5.5] authentication / exposure of the FastAPI app")
app_py = REPO / "quant_nanggroe" / "api" / "app.py"
if app_py.exists():
    src = app_py.read_text(encoding="utf-8", errors="replace")
    for pat, lbl in [
        (r"add_middleware\(.*CORSMiddleware", "CORS middleware present"),
        (r"allow_origins\s*=\s*\[\s*[\"']\*[\"']\s*\]", "CORS allows ALL origins (*)"),
        (r"allow_credentials\s*=\s*True", "CORS allow_credentials=True"),
        (r"docs_url\s*=\s*[\"']/docs[\"']", "Swagger /docs exposed"),
        (r"APIKeyHeader|HTTPBearer|OAuth2", "auth scheme declared"),
        (r"Depends\([^)]*(auth|token|key|user)", "auth dependency used"),
    ]:
        hits = len(re.findall(pat, src, re.S))
        print(f"  {lbl:34s} {'YES' if hits else 'no '}  (x{hits})")
else:
    print("  api/app.py NOT FOUND")

print("\n" + "=" * 74)
print("Scan complete. Secret VALUES are never printed by this script.")
print("=" * 74)
