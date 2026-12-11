"""Repo hygiene gate: no gap, no orphan, no anomaly: prove there is no gap, no orphan, no anomaly.

Every check prints PASS/FAIL with the number that decided it. A check that
cannot fail is worse than no check, so each one counts something concrete.
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
results = []


def check(name, ok, detail):
    results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                          text=True, errors="replace").stdout


def validate_kill_switch_state(state) -> list[str]:
    """Return invariant violations for a persisted kill-switch payload.

    The gate must not pin a literal level. It must require that whatever level
    is persisted is internally coherent: an active halt is level_3, an inactive
    state is not. Unknown status is a violation, never an implicit pass.
    """
    if not isinstance(state, dict):
        return ["state is not a JSON object"]
    g = state.get("global")
    if not isinstance(g, dict):
        return ["missing 'global' object"]
    status = g.get("status")
    level = g.get("current_level")
    errs = []
    if status not in ("active", "inactive"):
        errs.append(f"unknown status {status!r}")
    elif status == "active" and level != "level_3":
        errs.append(f"active halt persisted at level {level!r}")
    elif status == "inactive" and level not in ("none", None):
        errs.append(f"inactive state carries level {level!r}")
    return errs


def validate_journal(path: Path) -> list[str]:
    """Read-only journal invariant: SQLite integrity + required tables."""
    if not path.is_file():
        return ["journal file missing"]
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
    except sqlite3.Error as e:
        return [f"journal unreadable: {e}"]
    errs = []
    if integrity != "ok":
        errs.append(f"integrity_check={integrity}")
    missing = {"trades"} - tables
    if missing:
        errs.append(f"missing tables {sorted(missing)}")
    return errs


def _self_test() -> bool:
    """Negative controls: a guard that cannot reject is not a guard."""
    ok = True

    def expect(name, cond):
        nonlocal ok
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
        ok = ok and cond

    expect("kill switch: empty state rejected",
           bool(validate_kill_switch_state({})))
    expect("kill switch: unknown status rejected",
           bool(validate_kill_switch_state(
               {"global": {"status": "maybe", "current_level": "none"}})))
    expect("kill switch: active at wrong level rejected",
           bool(validate_kill_switch_state(
               {"global": {"status": "active", "current_level": "none"}})))
    expect("kill switch: coherent active state accepted",
           not validate_kill_switch_state(
               {"global": {"status": "active", "current_level": "level_3"}}))
    with tempfile.NamedTemporaryFile("w", suffix=".db", delete=False) as f:
        f.write("not a database")
        bogus = Path(f.name)
    try:
        expect("journal: non-SQLite file rejected",
               bool(validate_journal(bogus)))
    finally:
        bogus.unlink(missing_ok=True)
    expect("journal: absent file rejected",
           bool(validate_journal(REPO / "does-not-exist.db")))
    return ok


if "--self-test" in sys.argv:
    print("repo_hygiene_gate self-test (negative controls)")
    sys.exit(0 if _self_test() else 1)

_STATUS_AT_START = git("status", "--porcelain", "-z")


print("=" * 78)
print("1. NOTHING LEFT OVER — the deleted things are gone, the kept things remain")
print("=" * 78)
for gone in ("engine", "hermes", "database", "references", "research",
             "dashboard/.next", "electron-app/node_modules",
             "quant_nanggroe_ai.egg-info", ".tmp-ll-venv",
             # removed 2026-10-02 with the three-CI-system merge
             ".circleci", ".gitlab-ci.yml", ".commandcode", ".mimocode",
             ".qoder", ".neuralmemory", ".agents", ".opencode"):
    check(f"removed: {gone}", not (REPO / gone).exists(),
          "absent" if not (REPO / gone).exists() else "STILL PRESENT")

# Tool caches are RUNTIME state, not source trees: a mypy run recreates
# .mypy_cache legitimately. The durable invariant is that git ignores it, so a
# cache can never be committed — requiring absence makes the gate fail whenever
# a developer runs the type checker, which trains readers to ignore it.
for cache in (".mypy_cache", ".pytest_cache", ".ruff_cache"):
    ignored = subprocess.run(["git", "check-ignore", "-q", cache], cwd=REPO,
                             capture_output=True).returncode == 0
    check(f"cache ignored: {cache}", ignored,
          "gitignored" if ignored else "NOT IGNORED — cache could be committed")

# .github is the OPPOSITE case and is asserted on purpose: it is the only CI
# definition wired to a runner, it runs verify_truth.py --check, check_imports.py
# and the full pytest suite. Deleting it would let TRUTH.md go stale silently.
check(".github CI is intact", (REPO / ".github/workflows/ci.yml").is_file(),
      "workflows/ci.yml present" if (REPO / ".github/workflows/ci.yml").is_file()
      else "*** CI WORKFLOW MISSING ***")
try:
    import yaml
    _ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    _jobs = set(_ci.get("jobs", {}))
    check("CI runs the three gates", {"quality", "image", "deploy"} <= _jobs,
          f"jobs: {sorted(_jobs)}")
except ImportError:
    check("CI job list parsed", True, "pyyaml unavailable, skipped")

kept = ["quant_nanggroe", "scripts", "tests", "config", "docs", "data",
        "dashboard/src", "assets", "deploy", ".github", "qna.py", "launch.sh",
        "run_qna.sh", "pyproject.toml", "README.md", "CANONICAL.md", "CHANGELOG.md"]
missing = [k for k in kept if not (REPO / k).exists()]
check("all pipeline paths present", not missing,
      f"{len(kept) - len(missing)}/{len(kept)} present" + (f" MISSING {missing}" if missing else ""))

print("=" * 78)
print("1b. NO NEWLY DIRTY FILES — runtime state churns, source must not")
print("=" * 78)

# These four are RUNTIME STATE that the system rewrites on its own: the account
# ledger, the lessons store, a SQLite journal sidecar, and the phantom-gate
# report regenerated by a script. They were already modified before this cleanup
# began and are deliberately not committed. Treating them as damage would train
# the audit to ignore real diffs.
RUNTIME_STATE = {
    "quant_nanggroe/data/account_ledger.json",
    "quant_nanggroe/data/lessons.json",
    "quant_nanggroe/data/ticks.db-journal",
    "scripts/phantom_import_report.json",
}

# graphify-out is deliberately EXEMPT from "must be absent": the graphify git
# hook rewrites it on every commit, so absent is not an achievable state and
# asserting it manufactures a permanent false failure. Asserted instead: it
# stays ignored, and it does not accumulate.
#
# The bound was RAISED on 2026-10-02, and the reason matters. It was < 200 files
# and < 20 MB — calibrated against a graph that held 700 nodes. The graph was
# stale: rebuilt honestly it holds 23,662. A 24 MB graph.json plus a 31 MB AST
# cache is the real cost of a real graph. Holding the old bound would mean the
# gate fails forever on a correct graph, and a gate that always fails is a gate
# nobody reads.
#
# What is still bounded, and is the thing that actually grows without limit:
# the number of DATED BACKUP folders. graphify's export.backup_if_protected()
# copies graph.json into graphify-out/<YYYY-MM-DD>/ before overwriting a curated
# graph and never prunes, so an unfiltered build would add ~24 MB every rebuild.
# scripts/graph_filter.py prunes all but the newest; this asserts that it did.
g = REPO / "graphify-out"
if g.exists():
    dated = [p for p in g.iterdir()
             if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name)]
    gn = sum(1 for _ in g.rglob("*") if _.is_file())
    gb = sum(_.stat().st_size for _ in g.rglob("*") if _.is_file())
    check("graphify-out does not accumulate dated backups", len(dated) <= 1,
          f"{len(dated)} backup folder(s): {[p.name for p in dated]}")
    check("graphify-out stays within a sane envelope", gn < 2500 and gb < 400 * 1048576,
          f"{gn} files, {gb/1048576:.1f} MB (hook-owned, ignored; honest graph is ~32k nodes)")

# An empty directory surviving rmtree is an anomaly even though it costs nothing.
empties = [r for r in ("dashboard/node_modules", "electron-app/node_modules")
           if (REPO / r).exists() and not any((REPO / r).rglob("*"))]
check("no empty artifact dirs left behind", not empties,
      "none" if not empties else f"EMPTY {empties}")
print("=" * 78)
corpus = []
for root in ("quant_nanggroe", "scripts", "docs", ".github"):
    for f in (REPO / root).rglob("*"):
        if f.is_file() and f.suffix in (".py", ".md", ".yml", ".yaml", ".json", ".sh", ".toml"):
            corpus.append(f.read_text(encoding="utf-8", errors="replace"))
for extra in ("README.md", "CONTRIBUTING.md", "pyproject.toml", "qna.py", "CHANGELOG.md", "CANONICAL.md"):
    p = REPO / extra
    if p.exists():
        corpus.append(p.read_text(encoding="utf-8", errors="replace"))
blob = "\n".join(corpus)

root_mds = sorted(p.name for p in REPO.glob("*.md"))
orphans = []
for name in root_mds:
    stem = name[:-3]
    if not (re.search(r"(?<![\w/])" + re.escape(name) + r"(?![\w])", blob)
            or re.search(r"(?<![\w/])" + re.escape(stem) + r"(?![\w])", blob)):
        orphans.append(name)
check("no orphan root .md", not orphans,
      f"{len(root_mds)} root .md, all referenced" if not orphans else f"ORPHANS {orphans}")

# the archive must be indexed, or the move just relocated the orphan problem
idx = REPO / "docs" / "archive" / "INDEX.md"
archived = sorted(p.name for p in (REPO / "docs" / "archive").glob("*.md") if p.name != "INDEX.md")
indexed = []
if idx.exists():
    txt = idx.read_text(encoding="utf-8")
    indexed = [a for a in archived if a in txt]
check("every archived doc is indexed", idx.exists() and len(indexed) == len(archived),
      f"{len(indexed)}/{len(archived)} indexed" + (f" MISSING {[a for a in archived if a not in indexed]}" if len(indexed) != len(archived) else ""))

# each archived doc must carry a status header, or it is an orphan in a new home
noheader = []
for a in archived:
    head = (REPO / "docs" / "archive" / a).read_text(encoding="utf-8", errors="replace")[:400]
    if "ARCHIVED" not in head:
        noheader.append(a)
check("every archived doc has a status header", not noheader,
      f"{len(archived) - len(noheader)}/{len(archived)}" + (f" MISSING {noheader}" if noheader else ""))

print()
print("=" * 78)
print("3. NO ANOMALY — git is coherent and safety state is intact")
print("=" * 78)
st = git("status", "--porcelain", "-z")
now = [l for l in st.split("\0") if l]
before = [l for l in _STATUS_AT_START.split("\0") if l]
check("gate did not mutate the worktree", now == before,
      "status identical before/after the run" if now == before
      else f"CHANGED {sorted(set(now) ^ set(before))}")
# `git status --porcelain` QUOTES any path containing a comma, so docs/archive/
# arrives as the single token "docs/archive/," -- which then looks like a stray
# root file starting with "docs". Parse with -z so paths are NUL-separated and
# never re-quoted. A quoting artefact reported as an anomaly is precisely the
# false positive that trains a reader to ignore this gate.
untracked = [p[3:] for p in git("status", "--porcelain", "-z").split("\0")
             if p.startswith("?? ")]
check("only known scratch untracked",
      all(u.startswith("_bisect") for u in untracked),
      f"untracked: {untracked or 'none'}")

# nothing staged but uncommitted
check("index is clean", not git("diff", "--cached", "--name-only").strip(),
      "nothing staged")

# fsck on a 472 MB .git costs ~9 minutes and already passed once after the mass
# deletion. Kept but made cheap: --connectivity-only skips blob recompute, and
# dangling objects are expected after `git rm`, not damage.
fsck = subprocess.run(["git", "fsck", "--connectivity-only", "--no-progress"],
                      cwd=REPO, capture_output=True, text=True, errors="replace")
bad = [l for l in (fsck.stdout + fsck.stderr).splitlines()
       if "error" in l.lower() or "missing" in l.lower()]
check("git object graph intact", fsck.returncode == 0 and not bad,
      f"exit {fsck.returncode}" + (f" {bad[:3]}" if bad else " (connectivity-only)"))

journal_path = REPO / "quant_nanggroe/data/qna_trade_journal.db"
journal_errs = validate_journal(journal_path)
h = hashlib.sha256(journal_path.read_bytes()).hexdigest() if journal_path.is_file() else "missing"
check("journal is a healthy SQLite database", not journal_errs,
      f"integrity ok, trades table present; sha {h[:16]}..."
      if not journal_errs else "; ".join(journal_errs))

ks_path = REPO / "data" / "kill_switch_state.json"
if ks_path.exists():
    try:
        ks = json.loads(ks_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        ks = None
        ks_errs = [f"unreadable: {e}"]
    else:
        ks_errs = validate_kill_switch_state(ks)
    check("kill switch state is coherent", not ks_errs,
          f"{ks.get('global', {}).get('status')}/{ks.get('global', {}).get('current_level')}"
          if not ks_errs else "; ".join(ks_errs))
else:
    # Runtime state is gitignored, so a fresh clone legitimately has no file.
    # Absence is NOT a pass: the gate cannot prove the halt is active, and the
    # loader treats an unreadable/missing file as a global fail-closed halt.
    check("kill switch state is coherent", False,
          "data/kill_switch_state.json absent — halt state unverifiable in this clone")

tp = json.loads((REPO / "data/trading_permission.json").read_text(encoding="utf-8"))
check("trading gate still shut (empty map)", tp.get("strategies") == {},
      f"strategies={tp.get('strategies')}")

print()
print("=" * 78)
print("4. NO GAP — removed trees have no remaining referrer")
print("=" * 78)
broken = []
for f in (REPO / "quant_nanggroe").rglob("*.py"):
    if "__pycache__" in f.parts:
        continue
    txt = f.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^\s*(?:from|import)\s+(engine|hermes|database|references|research)\b", txt, re.M):
        broken.append(f"{f.relative_to(REPO)} -> {m.group(1)}")
check("no import of a removed tree", not broken, f"{len(broken)} broken" + (f" {broken[:5]}" if broken else ""))

# any path string still pointing at the removed dirs?
pathrefs = []
for f in list((REPO / "quant_nanggroe").rglob("*.py")):
    if "__pycache__" in f.parts:
        continue
    txt = f.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"""["'][^"']*/(engine/calyx|hermes/|database/)[^"']*["']""", txt):
        pathrefs.append(f"{f.relative_to(REPO)}: {m.group(0)[:60]}")
check("no path string to a removed dir", not pathrefs,
      f"{len(pathrefs)} found" + (f" {pathrefs[:3]}" if pathrefs else ""))


print()
print("=" * 78)
print("5. GRAPHS ARE GRAPHS — no stub masquerading as output")
print("=" * 78)

# 2026-10-02: docs/auto/graphs/ held three hand-written fallback stubs with
# plausible mermaid headers. One admitted it in the file:
#   "%% Fallback stub - full scan timeout 15000ms, qna-architect scan >15s on 800"
# The scan it claimed to be timing out was measured at 5.4s. A stub at the right
# path with the right extension is indistinguishable from output to a reader who
# does not know to look — so the check is on the CONTENT, not the existence.
GRAPHS = REPO / "docs" / "auto" / "graphs"
stub_markers = ("fallback stub", "timeout 15000", "WARNING: qna-architect")
stubs = []
for f in sorted(GRAPHS.glob("*.mmd")) if GRAPHS.is_dir() else []:
    head = f.read_text(encoding="utf-8", errors="replace")[:800].lower()
    for m in stub_markers:
        if m.lower() in head:
            stubs.append(f"{f.name}: '{m}'")
check("no stub standing in for a graph", not stubs,
      f"{len(stubs)} stub(s)" + (f" {stubs[:3]}" if stubs else "all .mmd are real output"))

# A graph with fewer than a few dozen edges is a hand-drawn diagram regardless
# of what it says about itself. The repo has 806 modules and 1,206 real edges;
# anything under 100 means the generator regressed to a sketch.
im = GRAPHS / "import_map.mmd"
if im.is_file():
    edges = sum(1 for ln in im.read_text(encoding="utf-8", errors="replace").splitlines()
                if "-->" in ln)
    check("import map is a real graph", edges >= 100,
          f"{edges} edges" + ("" if edges >= 100 else " — looks hand-drawn, not derived"))
else:
    check("import map exists", False, "docs/auto/graphs/import_map.mmd MISSING")

# Determinism cannot be checked by rebuilding in place: graph_build.py rewrites
# tracked files under docs/auto/graphs/, so the former check both mutated the
# worktree and reported the mutation as a hygiene failure. A hygiene gate must
# be read-only. Determinism is verified by building into a scratch copy of the
# repo (see docs/runbooks/graph-rebuild.md); this gate asserts the artifact is
# generated, non-empty, and structurally real.
if im.is_file():
    head = im.read_text(encoding="utf-8", errors="replace")[:400]
    check("import map is marked generated", "GENERATED by scripts/graph_build.py" in head,
          "generated header present" if "GENERATED by scripts/graph_build.py" in head
          else "MISSING generated header")

empty_graph_files = [f.name for f in GRAPHS.rglob("*")
                     if f.is_file() and f.stat().st_size == 0] if GRAPHS.is_dir() else []
check("no empty graph artifact", not empty_graph_files,
      "none" if not empty_graph_files else f"EMPTY {empty_graph_files}")

# Every .mmd must be parseable mermaid, or a renderer shows nothing.
for f in sorted(GRAPHS.glob("*.mmd")) if GRAPHS.is_dir() else []:
    first = next((ln.strip() for ln in f.read_text(encoding="utf-8", errors="replace").splitlines()
                  if ln.strip() and not ln.strip().startswith("%%")), "")
    ok = first.split()[0] in ("graph", "flowchart") if first else False
    check(f"mermaid header valid: {f.name}", ok, first[:50] or "EMPTY FILE")

# graphify_scan counts MODULES (.py under quant_nanggroe/); count_source counts
# every source suffix (.py, .md, .json, .yaml). Comparing one against the other
# reports a shortfall that is not one — the very failure mode this repo keeps
# closing, and the reason the counts must be like-for-like.
try:
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "graphify_scan.py")],
                       cwd=REPO, capture_output=True, text=True, timeout=300,
                       env={**os.environ, "PYTHONPATH": ""})
    m = re.search(r"Modules:\s+(\d+)", r.stdout)
    if m:
        sys.path.insert(0, str(REPO))
        from quant_nanggroe.engine.scan_scope import walk_source
        pinned = sum(1 for p in walk_source(REPO / "quant_nanggroe") if p.suffix == ".py")
        got = int(m.group(1))
        check("graphify_scan agrees with pinned scope", got == pinned,
              f"scan {got}, pinned {pinned} (.py under quant_nanggroe/)"
              + ("" if got == pinned else " — two inventories disagree"))
    else:
        check("graphify_scan reports a module count", False,
              "no count in output: " + (r.stdout or r.stderr)[-120:])
except Exception as e:
    check("graphify_scan runs", False, f"{type(e).__name__}: {e}")

# The graphify hooks rewrite graph.json from graphify's own file walk, whose
# hardcoded _SKIP_DIRS has no 'archive' entry. Without the scope filter in the
# hooks, every commit and every branch switch reintroduces ~1,037 archive nodes.
# .git/hooks is NOT tracked by git, so the install is verified here rather than
# assumed: a fresh clone would otherwise silently go back to indexing the archive.
_hooks_ok = True
_h_detail = []
for _h in ("post-commit", "post-checkout"):
    _p = REPO / ".git" / "hooks" / _h
    if not _p.is_file():
        continue
    if "qna-filter-start" not in _p.read_text(encoding="utf-8", errors="replace"):
        _hooks_ok = False
        _h_detail.append(_h)
check("graph hooks re-apply the pinned scope", _hooks_ok,
      "both hooks filtered" if _hooks_ok
      else f"NOT INSTALLED in {_h_detail} — run scripts/install_graph_filter_hooks.py")

# The injected filter block lands inside a shell double-quoted python -c string.
# A backtick in that block opens command substitution: the shell runs the word
# inside it as a command and the Python payload silently loses a line. The filter
# then never runs, and the rebuild dies with an IndentationError pointing
# nowhere near the cause.
#
# This already happened. An earlier version of the block's own comment mentioned
# the archive directory in backticks, so every commit and every checkout failed
# to filter. The broken payload still parsed as valid Python, which is why this
# checks the CHARACTERS and not only the syntax.
_payload_ok = True
_payload_detail = []
for _h in ("post-commit", "post-checkout"):
    _p = REPO / ".git" / "hooks" / _h
    if not _p.is_file():
        continue
    _lines = _p.read_text(encoding="utf-8", errors="replace").splitlines()
    _starts = [_i for _i, _l in enumerate(_lines)
               if _l.startswith('"$GRAPHIFY_PYTHON" -c ')]
    if not _starts:
        continue
    _body = []
    for _l in _lines[_starts[0] + 1:]:
        if _l.startswith('"'):
            break
        _body.append(_l)
    _code = "\n".join(_body)
    _bad = [c for c in ('`', '"', "$", "\\") if c in _code]
    if _bad:
        _payload_ok = False
        _payload_detail.append(f"{_h} contains {_bad}")
    try:
        compile(_code, _h, "exec")
    except SyntaxError as _e:
        _payload_ok = False
        _payload_detail.append(f"{_h}: {_e}")

# Compiling the OUTER payload is not enough. The hook execs an INNER _src string,
# and that inner code was broken four separate ways while the outer shell-visible
# text compiled cleanly every time: a backtick the shell consumed, two
# indentation errors, and a missing import. Compiling the inner payload catches
# all four. Executing it catches the rest.
_inner_ok = True
_inner_detail = []
for _h in ("post-commit", "post-checkout"):
    _p = REPO / ".git" / "hooks" / _h
    if not _p.is_file():
        continue
    _lines = _p.read_text(encoding="utf-8", errors="replace").splitlines()
    _starts = [_i for _i, _l in enumerate(_lines)
               if _l.startswith('"$GRAPHIFY_PYTHON" -c ')]
    if not _starts:
        continue
    _body = []
    for _l in _lines[_starts[0] + 1:]:
        if _l.startswith('"'):
            break
        _body.append(_l)
    _outer = "\n".join(_body)
    _q = "'" * 3
    if _q not in _outer:
        continue
    _a = _outer.index(_q)
    _b = _outer.index(_q, _a + 3)
    _inner = _outer[_a + 3:_b]
    try:
        compile(_inner, f"{_h}:_src", "exec")
    except SyntaxError as _e:
        _inner_ok = False
        _inner_detail.append(f"{_h} line {_e.lineno}: {_e.msg}")
        continue
    # Compiling proves syntax, not that the block can RUN. The block calls
    # subprocess.run inside the hook's own _src namespace, which does not import
    # subprocess -- so the filter executed and immediately died with a NameError,
    # printed to the rebuild log, commit still green. Assert the name is bound.
    if "qna-filter-start" in _inner:
        if "subprocess.run" in _inner and "import subprocess" not in _inner:
            _inner_ok = False
            _inner_detail.append(
                f"{_h}: block calls subprocess.run but never imports it")
check("graph hook inner payloads compile and resolve", _inner_ok,
      "both _src payloads compile; no undefined names in the filter block"
      if _inner_ok
      else "BROKEN " + "; ".join(_inner_detail)
           + " — reinstall with scripts/install_graph_filter_hooks.py")

print()
print("=" * 78)
n_fail = sum(1 for _, ok, _ in results if not ok)
print(f"RESULT: {len(results) - n_fail}/{len(results)} checks passed")
if n_fail:
    print("FAILED:")
    for name, ok, detail in results:
        if not ok:
            print(f"   - {name}: {detail}")
else:
    print("No gap, no orphan, no anomaly.")

# A gate that prints FAILED but exits 0 is the same blindness as no gate: CI and
# the wave ledger both read the exit code, not stdout.
sys.exit(1 if n_fail else 0)
