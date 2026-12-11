"""Full-surface visibility audit for QNA.

Produces, under ``plan/reports/qna_fullstack_<date>/``:

- ``files.csv``: every tracked/untracked file with pipeline stage, importer
  reachability, route/page wiring, and orphan classification.
- ``endpoints.csv``: every OpenAPI operation, with a serial GET/HEAD runtime
  probe, API log correlation, and refusal classification.
- ``logs.csv``: every API log category and its observed statuses.
- ``orphans.md``: the actionable orphan/unlogged/unwired lists.
- ``VISIBILITY.md``: the human-readable report.

Safety: only GET and HEAD are ever invoked. Mutating operations are inventoried
and explicitly marked ``NOT_EXERCISED``. No broker, order, permission, budget,
or kill-switch endpoints are mutated.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API = "http://127.0.0.1:8000"
# Only toolchain/build output is excluded from the inventory. Runtime state
# (logs/, data/, paper_state/), generated evidence (plan/reports/), the
# knowledge graph (graphify-out/) and scratch work are all listed, because the
# question this audit answers is "where is every file and what is its status".
EXCLUDE_DIR_NAMES = {
    ".git", ".venv", "node_modules", ".next", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".tmp_pytest", ".tmp_hermes_pytest",
    ".tmp_watchdog_llm", ".tmp_windows_ops",
}
EXCLUDE_DIR_SUFFIXES = {".egg-info"}
EXCLUDE_FILES = {".DS_Store"}
MAX_PARSE_BYTES = 1_048_576
RUNTIME_TOP = {
    "logs", "data", "paper_state", "graphify-out", "guardian_issues",
    "results", "backups", "reports", "scratchpad", ".tmp", "temp_audit",
    "qna_maintemp",
}
PIPELINE_RULES: list[tuple[str, str]] = [
    (r"quant_nanggroe/(api|dashboard_api)/", "api"),
    (r"quant_nanggroe/engine/execution/", "execution"),
    (r"quant_nanggroe/engine/risk/", "risk"),
    (r"quant_nanggroe/engine/backtest/", "backtest"),
    (r"quant_nanggroe/engine/strategies/", "strategy"),
    (r"quant_nanggroe/data/|journal", "data"),
    (r"quant_nanggroe/exchange/|connectors/", "broker_adapter"),
    (r"quant_nanggroe/llm/|agents/|orchestrat", "agents"),
    (r"quant_nanggroe/observability/|monitor", "observability"),
    (r"dashboard/", "ui"),
    (r"tests/", "test"),
    (r"scripts/", "tooling"),
    (r"docs/|plan/|.*\.md$", "docs"),
]
SAFE_PARAM = {
    "symbol": "EURUSD",
    "order_id": "0",
    "login": "0",
    "conn_id": "missing",
    "trade_id": "1",
    "backtest_id": "missing",
    "entry_id": "missing",
    "collection": "default",
    "colony_id": "default",
    "channel_id": "default",
    "name": "mt5_0",
    "ticket": "0",
    "kind": "mt5",
    "cred_id": "missing",
    "debate_id": "missing",
    "tool_id": "missing",
}
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

# Endpoints the dashboard used to call and no longer does. Their log lines are
# real historical evidence, not current wiring, so they stay visible in logs.csv
# with a RETIRED marker instead of being reported as unexplained orphans.
RETIRED_PATHS = {"/api/pipeline/status", "/api/trade-history"}

# Served by FastAPI/uvicorn itself, never present in the generated schema.
NON_SCHEMA_PATHS = {"/openapi.json", "/docs", "/redoc"}

# Recorded dispositions for orphans the static audit cannot resolve (dynamic
# mounts, deliberately unmounted modules). A broken register refuses to run:
# silently ignoring it would hide the very orphans it exists to explain.
DEFAULT_DISPOSITIONS = ROOT / "config" / "visibility_dispositions.json"


def load_dispositions(
    path: Path = DEFAULT_DISPOSITIONS,
) -> tuple[dict[str, str], dict[str, str]]:
    """Return (file dispositions, log-category dispositions)."""
    if not path.exists():
        return {}, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"visibility dispositions unreadable: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"visibility dispositions must be an object: {path}")
    files = data.get("orphans") or {}
    logs = data.get("log_categories") or {}
    for label, section in (("orphans", files), ("log_categories", logs)):
        if not isinstance(section, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v.strip()
            for k, v in section.items()
        ):
            raise ValueError(
                f"visibility dispositions '{label}' must map path -> non-empty reason"
            )
    return files, logs


@dataclass
class ApiResult:
    method: str
    path: str
    url: str
    status: int | None = None
    latency_ms: float = 0.0
    body: str = ""
    error: str = ""
    started_utc: str = ""
    logged: bool = False
    logged_status: int | None = None
    log_category: str = ""
    classification: str = ""

    def refusal(self) -> bool:
        return self.status in (401, 403, 404, 409, 412, 422, 501, 503)


def run(cmd: list[str]) -> str:
    return subprocess.run(
        cmd, cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout


def git_files() -> tuple[set[str], set[str], set[str]]:
    tracked = set(filter(None, run(["git", "ls-files", "-z"]).split("\0")))
    untracked = set(
        filter(
            None,
            run(["git", "ls-files", "-z", "--others", "--exclude-standard"]).split("\0"),
        )
    )
    ignored = set(
        filter(
            None,
            run(
                ["git", "ls-files", "-z", "--others", "--ignored", "--exclude-standard"]
            ).split("\0"),
        )
    )
    return tracked, untracked, ignored


def excluded_dir(name: str) -> bool:
    return name in EXCLUDE_DIR_NAMES or any(
        name.endswith(suffix) for suffix in EXCLUDE_DIR_SUFFIXES
    )


def walk_all_files() -> list[str]:
    """Every file in the worktree except toolchain/build output.

    Build directories (rust `target/`, dashboard `.next/`, virtualenvs, module
    caches) are excluded so the ledger answers questions about the repository,
    not about installed dependencies. Everything else - including ignored
    runtime state such as logs/, data/, backups/ and evidence reports - is
    listed with its git status, so nothing is silently absent from the output.
    """
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT)
        parts = rel_dir.parts
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not excluded_dir(d)
            and not (d == "target" and "rust" in parts)
        )
        for name in filenames:
            if name in EXCLUDE_FILES or name.endswith((".pyc", ".pyo")):
                continue
            out.append((rel_dir / name).as_posix())
    return sorted(out)


def parse_problem(rel: Path, size: int) -> tuple[str, str]:
    """Return (verdict, detail) for a cheap, side-effect-free syntax check.

    Only formats that can be validated without executing repository code are
    checked. TypeScript/JavaScript is intentionally left to the dashboard's own
    compiler and test run; pretending a regex proves it is valid would be worse
    than an explicit ``n/a``.
    """
    suffix = rel.suffix.lower()
    if suffix not in {".py", ".json", ".toml", ".yaml", ".yml"}:
        return "n/a", ""
    if size > MAX_PARSE_BYTES:
        return "skipped_large", f">{MAX_PARSE_BYTES} bytes"
    try:
        text = (ROOT / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return "unreadable", f"{type(exc).__name__}: {exc}"[:300]
    try:
        if suffix == ".py":
            ast.parse(text, filename=str(rel))
        elif suffix == ".json":
            json.loads(text)
        elif suffix == ".toml":
            import tomllib  # noqa: PLC0415

            tomllib.loads(text)
        else:
            _yaml_check(text)
    except Exception as exc:  # noqa: BLE001 - report the parser's exact words
        return "ERROR", f"{type(exc).__name__}: {exc}"[:300]
    return "ok", ""


def _yaml_check(text: str) -> None:
    """Validate YAML including multi-document files and CloudFormation tags.

    Kubernetes manifests use ``---`` separators and CloudFormation templates
    use short tags such as ``!Sub``; neither is a syntax error, so a plain
    ``safe_load`` would mislabel them.
    """
    import yaml  # noqa: PLC0415

    class _Loader(yaml.SafeLoader):
        pass

    def _any_tag(loader, _suffix, node):
        if isinstance(node, yaml.ScalarNode):
            return loader.construct_scalar(node)
        if isinstance(node, yaml.SequenceNode):
            return loader.construct_sequence(node)
        return loader.construct_mapping(node)

    _Loader.add_multi_constructor("!", _any_tag)
    list(yaml.load_all(text, Loader=_Loader))


def is_test_file(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    return (
        parts[0] == "tests"
        or "tests" in parts
        or "__tests__" in parts
        or ".test." in name
        or ".spec." in name
    )


def file_scope(rel: str) -> str:
    if rel.endswith(".log"):
        return "log"
    parts = rel.split("/")
    top = parts[0]
    if top in RUNTIME_TOP:
        return "runtime"
    if top == "external":
        return "external"
    if is_test_file(rel):
        return "test"
    if top in {"scripts", ".github", ".devcontainer", ".vscode", "deploy"}:
        return "tooling"
    if top == "archive":
        return "archive"
    if top in {"docs", "plan"} or rel.endswith(".md"):
        return "docs"
    if len(parts) == 1 and parts[0].startswith("."):
        return "tooling"
    return "source"


def module_name(rel: Path) -> str:
    parts = list(rel.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def package_name(rel: Path) -> str:
    parts = list(rel.parent.parts)
    return ".".join(parts) if parts else ""


def python_imports(rel: Path) -> set[str]:
    try:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, OSError):
        return set()
    mods: set[str] = set()
    pkg = package_name(rel)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = pkg.split(".") if pkg else []
                if node.level > 1:
                    anchor = anchor[: -(node.level - 1)]
                base = ".".join(anchor + ([base] if base else []))
            for alias in node.names:
                if alias.name != "*":
                    mods.add(f"{base}.{alias.name}" if base else alias.name)
                if base:
                    mods.add(base)
    clean: set[str] = set()
    for m in mods:
        m = m.strip(".")
        if not m:
            continue
        if m.startswith("quant_nanggroe"):
            clean.add(m)
        clean.add(m)
    return clean


def resolve_importers(modules: Iterable[str]) -> dict[str, set[str]]:
    known = {m for m in modules}
    reverse: dict[str, set[str]] = defaultdict(set)
    for rel in py_files:
        src = module_name(rel)
        for target in python_imports(rel):
            # exact module or a parent package import that exposes it
            if target in known:
                reverse[target].add(src)
            else:
                parts = target.split(".")
                for i in range(len(parts), 0, -1):
                    cand = ".".join(parts[:i])
                    if cand in known:
                        reverse[cand].add(src)
                        break
    return reverse


def imports_by_module() -> dict[str, set[str]]:
    known = {module_name(p) for p in py_files}
    graph: dict[str, set[str]] = defaultdict(set)
    for rel in py_files:
        src = module_name(rel)
        for target in python_imports(rel):
            parts = target.split(".")
            for i in range(len(parts), 0, -1):
                cand = ".".join(parts[:i])
                if cand in known:
                    graph[src].add(cand)
                    break
    return graph


def reachable_modules(graph: dict[str, set[str]], roots: set[str]) -> set[str]:
    seen = set(roots)
    queue = list(roots)
    while queue:
        cur = queue.pop()
        for dep in graph.get(cur, ()):
            if dep not in seen:
                seen.add(dep)
                queue.append(dep)
    return seen


def api_routes_from_app() -> list[dict[str, Any]]:
    sys.path.insert(0, str(ROOT))
    try:
        from quant_nanggroe.api.app import app  # noqa: PLC0415
    except Exception as exc:  # pragma: no cover - diagnostic path
        print(f"app import failed: {exc}")
        return []
    out = []
    def walk(routes, prefix=""):
        for route in routes:
            nested = getattr(route, "original_router", None)
            if nested is not None and hasattr(nested, "routes"):
                ctx = getattr(route, "include_context", None)
                walk(nested.routes, prefix + (getattr(ctx, "prefix", "") or ""))
                continue
            path = getattr(route, "path", None)
            methods = getattr(route, "methods", None) or []
            endpoint = getattr(route, "endpoint", None)
            kind = type(route).__name__
            if path is None:
                continue
            if not methods and "WebSocket" not in kind:
                continue
            out.append(
                {
                    "path": (prefix + path) or "/",
                    "methods": sorted(m.upper() for m in methods) or ["WEBSOCKET"],
                    "module": getattr(endpoint, "__module__", ""),
                    "name": getattr(endpoint, "__name__", ""),
                    "kind": kind,
                }
            )
    walk(app.routes)
    return out


def app_openapi() -> dict[str, Any]:
    """Schema straight from the app object, so `--no-sweep` works offline."""
    sys.path.insert(0, str(ROOT))
    from quant_nanggroe.api.app import app  # noqa: PLC0415

    return app.openapi()


def fetch_openapi(api: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{api}/openapi.json", timeout=30) as resp:
        return json.loads(resp.read().decode())


def concrete_path(path: str) -> str:
    out = path
    for key, val in SAFE_PARAM.items():
        out = out.replace("{" + key + "}", val)
    return re.sub(r"\{[^}]+\}", "missing", out)


def sweep(api: str, spec: dict[str, Any]) -> list[ApiResult]:
    results: list[ApiResult] = []
    for path in sorted(spec["paths"]):
        ops = spec["paths"][path]
        for method in ("GET", "HEAD"):
            if method.lower() not in ops:
                continue
            concrete = concrete_path(path)
            url = api + concrete
            res = ApiResult(method=method, path=path, url=url)
            started = datetime.now(timezone.utc)
            res.started_utc = started.isoformat()
            t0 = time.perf_counter()
            req = urllib.request.Request(url, method=method)
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    res.status = resp.status
                    raw = resp.read(4096)
                    res.body = raw.decode("utf-8", "replace")
            except urllib.error.HTTPError as exc:
                res.status = exc.code
                raw = exc.read(4096)
                res.body = raw.decode("utf-8", "replace")
            except Exception as exc:  # timeout, reset, DNS
                res.error = f"{type(exc).__name__}: {exc}"
            res.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            results.append(res)
            time.sleep(0.05)
    return results


def parse_api_logs(started: datetime) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    log_root = ROOT / "logs" / "backend" / "api"
    if not log_root.exists():
        return rows
    pat = re.compile(r"^(\S+) \[(\w+)\] (\S+) (\w+) (.*)$")
    for file in log_root.rglob("*.log"):
        rel = file.relative_to(ROOT)
        try:
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            m = pat.match(line)
            if not m:
                continue
            ts, status, category, event, payload = m.groups()
            if not event.startswith("api_request"):
                continue
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                continue
            rows.append(
                {
                    "file": str(rel),
                    "timestamp": ts,
                    "status": status,
                    "category": category,
                    "event": event,
                    "method": data.get("method", ""),
                    "path": data.get("path", ""),
                    "http_status": data.get("status"),
                    "duration_ms": data.get("duration_ms"),
                }
            )
    return rows


def correlate(results: list[ApiResult], log_rows: list[dict[str, Any]]) -> None:
    def parse(ts: str) -> datetime:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))

    for res in results:
        target = parse(res.started_utc)
        best: dict[str, Any] | None = None
        best_delta = 10**9
        for row in log_rows:
            if row["method"] != res.method or row["path"] != concrete_path(res.path):
                continue
            try:
                delta = abs((parse(row["timestamp"]) - target).total_seconds())
            except ValueError:
                continue
            if delta < best_delta:
                best_delta, best = delta, row
        if best is not None and best_delta <= 60:
            res.logged = True
            res.logged_status = best["http_status"]
            res.log_category = best["category"]


def classify(res: ApiResult) -> str:
    if res.error:
        return "DEFECT_TIMEOUT" if "timeout" in res.error.lower() else "DEFECT_TRANSPORT"
    if res.status is None:
        return "DEFECT_NO_STATUS"
    if res.status >= 500:
        if res.status in (501, 503):
            return "EXPECTED_REFUSAL"
        return "DEFECT_5XX"
    if res.status == 405:
        return "DEFECT_METHOD"
    if res.status == 404:
        return "EXPECTED_ABSENT_ID"
    if res.status in (401, 403):
        return "DEFECT_AUTH" if api_local else "EXPECTED_REFUSAL"
    if res.status in (409, 412, 422):
        return "EXPECTED_REFUSAL"
    return "OK"


def classify_files(
    tracked: set[str],
    untracked: set[str],
    ignored: set[str],
    routes: list[dict[str, Any]],
    reverse: dict[str, set[str]],
    reachable: set[str],
    dispositions: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    dispositions = dispositions or {}
    code_files = tracked | untracked
    modules = {module_name(Path(p)) for p in code_files if p.endswith(".py")}
    route_modules: dict[str, list[str]] = defaultdict(list)
    for r in routes:
        route_modules[r["module"]].append(f'{",".join(r["methods"])} {r["path"]}')
    nav = read_sidebar_links()
    dashboard_text: dict[str, str] = {}
    for p in code_files:
        if p.startswith("dashboard/src/") and p.endswith((".ts", ".tsx")):
            try:
                dashboard_text[p] = (ROOT / p).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    rows: list[dict[str, Any]] = []
    for rel_s in walk_all_files():
        rel = Path(rel_s)
        if rel_s in tracked:
            status = "tracked"
        elif rel_s in untracked:
            status = "untracked"
        else:
            status = "ignored"
        scope = file_scope(rel_s)
        stage = pipeline_stage(rel_s)
        size = size_of(rel)
        kind = rel.suffix.lstrip(".") or "no_ext"
        mod = module_name(rel) if rel.suffix == ".py" else ""
        known = bool(mod) and mod in modules
        imported_by = sorted(reverse.get(mod, ())) if known else []
        if known:
            reach = "reachable" if mod in reachable else "unreachable"
        else:
            reach = "n/a"
        parse_verdict, parse_detail = parse_problem(rel, size)
        wiring = " | ".join(route_modules[mod]) if known and mod in route_modules else ""
        orphan = ""

        if rel.suffix == ".py":
            if parse_verdict == "ERROR":
                exec_status = "PARSE_ERROR"
            elif reach == "reachable":
                exec_status = "REACHABLE"
            elif wiring:
                exec_status = "ROUTE"
            elif known and scope in {"test", "tooling", "docs", "archive", "external"}:
                exec_status = "STANDALONE"
            elif known:
                exec_status = "UNREACHABLE"
            else:
                exec_status = "STANDALONE"
        elif rel_s.startswith("dashboard/src/") and rel.suffix in {
            ".ts", ".tsx", ".css", ".svg",
        }:
            exec_status = (
                "n/a"
                if is_test_file(rel_s)
                else (
                    "UI_WIRED"
                    if has_dashboard_importer(rel_s, dashboard_text)
                    else "UI_ORPHAN"
                )
            )
        elif rel_s.startswith("dashboard/src/app/") and rel.name in {
            "favicon.ico", "icon.png", "apple-icon.png",
        }:
            exec_status = "UI_WIRED"
        else:
            exec_status = "n/a"

        if known and reach == "unreachable":
            if scope in {"test", "tooling", "docs", "archive", "external"} or stage in {
                "test", "tooling", "docs",
            }:
                reach = "standalone"
            elif not imported_by:
                orphan = "STATIC_ORPHAN"
            else:
                orphan = "STATIC_UNREACHABLE"
        if (
            rel.parent.as_posix() == "quant_nanggroe/api/routes"
            and rel.suffix == ".py"
            and rel.name != "__init__.py"
            and not wiring
        ):
            orphan = "UNMOUNTED_ROUTE_FILE"
        if rel_s.startswith("dashboard/src/app/") and rel.name == "page.tsx":
            page = dashboard_route(rel_s)
            wiring = f"page:{page}"
            if page not in nav and page not in {"/", "/trading/history"}:
                orphan = "NAV_ORPHAN"
        if (
            rel_s.startswith("dashboard/src/components/")
            and rel.suffix in {".tsx", ".ts"}
            and not is_test_file(rel_s)
        ):
            if not has_dashboard_importer(rel_s, dashboard_text):
                orphan = "UI_ORPHAN"

        if parse_verdict == "ERROR":
            in_pipeline = "n/a"
        elif scope in {"runtime", "log", "external", "archive"}:
            in_pipeline = "n/a"
        elif scope in {"test", "tooling", "docs"}:
            in_pipeline = "support"
        elif exec_status in {"REACHABLE", "ROUTE", "UI_WIRED"} or wiring:
            in_pipeline = "runtime"
        else:
            in_pipeline = "none"

        if orphan and rel_s in dispositions:
            orphan = "EXPECTED_ORPHAN"
        if parse_verdict == "ERROR":
            verdict = "ERROR_PARSE"
        elif status == "untracked":
            verdict = "UNTRACKED"
        elif status == "ignored":
            verdict = "IGNORED"
        elif orphan:
            verdict = orphan
        elif in_pipeline == "none":
            verdict = "NOT_IN_PIPELINE"
        else:
            verdict = "OK"

        rows.append(
            {
                "path": rel_s,
                "scope": scope,
                "git": status,
                "bytes": size,
                "kind": kind,
                "pipeline_stage": stage,
                "module": mod,
                "parse": parse_verdict,
                "parse_detail": parse_detail,
                "exec_status": exec_status,
                "in_pipeline": in_pipeline,
                "imported_by_count": len(imported_by),
                "imported_by": ";".join(imported_by[:6]),
                "reachability": reach,
                "wiring": wiring,
                "orphan": orphan,
                "verdict": verdict,
            }
        )
    return rows


api_local = True


def size_of(rel: Path) -> int:
    try:
        return (ROOT / rel).stat().st_size
    except OSError:
        return -1


def pipeline_stage(rel: str) -> str:
    for pattern, stage in PIPELINE_RULES:
        if re.search(pattern, rel):
            return stage
    return "other"


def read_sidebar_links() -> set[str]:
    sidebar = ROOT / "dashboard/src/components/layout/sidebar.tsx"
    if not sidebar.exists():
        return set()
    text = sidebar.read_text(encoding="utf-8", errors="replace")
    return set(re.findall(r'href:\s*"([^"]+)"', text))


def dashboard_route(rel: str) -> str:
    page = rel.removeprefix("dashboard/src/app").removesuffix("/page.tsx")
    page = re.sub(r"\([^)]*\)", "", page).replace("//", "/")
    return page or "/"


def has_dashboard_importer(rel: str, dashboard_text: dict[str, str] | None = None) -> bool:
    base = Path(rel).stem
    if base in {"layout", "page", "route", "proxy"}:
        return True
    if dashboard_text is None:
        return True
    pattern = re.compile(rf"(?<![\w-]){re.escape(base)}(?![\w-])")
    for path, text in dashboard_text.items():
        if path != rel and pattern.search(text):
            return True
    return False


def log_inventory(
    log_rows: list[dict[str, Any]],
    spec: dict[str, Any],
    dispositions: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    dispositions = dispositions or {}
    cats: dict[str, Counter] = defaultdict(Counter)
    latest: dict[str, str] = {}
    paths: dict[str, set[str]] = defaultdict(set)
    for row in log_rows:
        cats[row["category"]][str(row["http_status"])] += 1
        if row["path"]:
            paths[row["category"]].add(row["path"])
        if row["timestamp"] > latest.get(row["category"], ""):
            latest[row["category"]] = row["timestamp"]
    out = []
    for cat, counts in sorted(cats.items()):
        # The category is the request path with the final segment stripped
        # (e.g. .../vector/default for .../vector/default/search), so matching
        # it against OpenAPI generated false orphans. Match the real path.
        match = ""
        for path in sorted(paths[cat]):
            match = match_api_path(path, spec)
            if match:
                break
        if not match and paths[cat] & RETIRED_PATHS:
            match = "RETIRED"
        if not match and paths[cat] & NON_SCHEMA_PATHS:
            match = "NON_SCHEMA"
        out.append(
            {
                "category": cat,
                "api_path": "/" + cat.removeprefix("backend/"),
                "sample_paths": ";".join(sorted(paths[cat])[:4]),
                "matched_openapi": match,
                "statuses": json.dumps(dict(counts)),
                "total": sum(counts.values()),
                "latest_utc": latest[cat],
                "orphan": (
                    ""
                    if match or cat in dispositions
                    else "ORPHAN_LOG_CATEGORY"
                ),
                "disposition": dispositions.get(cat, ""),
            }
        )
    return out


def match_api_path(api_path: str, spec: dict[str, Any]) -> str:
    for path in spec["paths"]:
        if segment_match(api_path, path):
            return path
    return ""


def segment_match(actual: str, template: str) -> bool:
    a = actual.strip("/").split("/")
    t = template.strip("/").split("/")
    # FastAPI renders a `{symbol:path}` parameter as `{symbol}` in OpenAPI, so a
    # final parameter may legitimately absorb several segments:
    # /api/market/orderbook/BTC/USDT vs /api/market/orderbook/{symbol}.
    if len(a) > len(t) and t and t[-1].startswith("{"):
        absorbed = a[: len(t) - 1]
        return all(t[i].startswith("{") or t[i] == absorbed[i] for i in range(len(t) - 1))
    if len(a) != len(t):
        return False
    return all(t[i].startswith("{") or t[i] == a[i] for i in range(len(a)))


def md_cell(text: str) -> str:
    """Escape a value for a Markdown table cell (no backslash inside f-strings)."""
    return str(text).replace("|", "\\|")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def excluded_summary() -> tuple[Counter, Counter]:
    """File counts for toolchain/build directories left out of the ledger."""
    counts: Counter = Counter()
    sizes: Counter = Counter()
    for dirpath, dirnames, _ in os.walk(ROOT):
        rel = Path(dirpath).relative_to(ROOT)
        keep = []
        for d in sorted(dirnames):
            target = rel / d
            if excluded_dir(d) or (d == "target" and "rust" in rel.parts):
                total = 0
                byte_total = 0
                for sub, _, names in os.walk(ROOT / target):
                    for name in names:
                        try:
                            byte_total += (Path(sub) / name).stat().st_size
                        except OSError:
                            pass
                        total += 1
                counts[target.as_posix()] = total
                sizes[target.as_posix()] = byte_total
            else:
                keep.append(d)
        dirnames[:] = keep
    return counts, sizes


def orphans_md(out: Path, files: list[dict[str, Any]]) -> None:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in files:
        if f["orphan"]:
            groups[f["orphan"]].append(f)
    lines = [
        "# Orphan / unwired inventory",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "Every file the audit could not tie to a runtime path is listed here with "
        "the reason code. `STATIC_ORPHAN` means no first-party module imports it; "
        "`STATIC_UNREACHABLE` means it has importers but no path from an entry "
        "point. Neither is proof the file is dead - dynamic imports, plugin "
        "loaders, CLI use and reflective registries must be traced before "
        "deletion. This file records visibility, not a deletion mandate.",
        "",
    ]
    for code in sorted(groups):
        lines += [f"## {code} ({len(groups[code])})", ""]
        lines += [
            f"- `{f['path']}` — stage={f['pipeline_stage']}, "
            f"reach={f['reachability']}, importers={f['imported_by_count']}"
            for f in sorted(groups[code], key=lambda x: x["path"])
        ]
        lines.append("")
    untracked = [f for f in files if f["git"] == "untracked"]
    lines += [f"## UNTRACKED ({len(untracked)})", ""]
    lines += [
        f"- `{f['path']}` — scope={f['scope']}, verdict={f['verdict']}"
        for f in sorted(untracked, key=lambda x: x["path"])
    ] or ["- none"]
    errors = [f for f in files if f["parse"] == "ERROR"]
    lines += ["", f"## PARSE_ERROR ({len(errors)})", ""]
    lines += [
        f"- `{f['path']}` — {f['parse_detail']}" for f in errors
    ] or ["- none"]
    (out / "orphans.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def report(out: Path, files: list[dict[str, Any]],
           logs: list[dict[str, Any]], results: list[ApiResult],
           spec: dict[str, Any],
           file_dispositions: dict[str, str] | None = None,
           log_dispositions: dict[str, str] | None = None) -> None:
    file_dispositions = file_dispositions or {}
    log_dispositions = log_dispositions or {}
    if not files:
        raise RuntimeError(
            "file inventory is empty; refusing to publish a misleading report"
        )
    out.mkdir(parents=True, exist_ok=True)
    defects = [r for r in results if r.classification.startswith("DEFECT")]
    unlogged = [r for r in results if not r.logged]
    orphan_logs = [l for l in logs if l["orphan"]]
    nav_orphans = [f for f in files if f["orphan"] == "NAV_ORPHAN"]
    ui_orphans = [f for f in files if f["orphan"] == "UI_ORPHAN"]
    unmounted = [f for f in files if f["orphan"] == "UNMOUNTED_ROUTE_FILE"]
    static_orphans = [f for f in files if f["orphan"] in ("STATIC_ORPHAN", "STATIC_UNREACHABLE")]
    untracked = [f for f in files if f["git"] == "untracked"]
    parse_errors = [f for f in files if f["parse"] == "ERROR"]
    parse_skipped = [f for f in files if f["parse"] in ("skipped_large", "unreadable")]
    stages = Counter(f["pipeline_stage"] for f in files)
    kinds = Counter(f["kind"] for f in files)
    gits = Counter(f["git"] for f in files)
    scopes = Counter(f["scope"] for f in files)
    verdicts = Counter(f["verdict"] for f in files)
    execs = Counter(f["exec_status"] for f in files)
    pipeline = Counter(f["in_pipeline"] for f in files)
    excluded_counts, excluded_bytes = excluded_summary()
    lines = [
        "# QNA full-surface visibility audit",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Branch: `{run(['git', 'rev-parse', '--abbrev-ref', 'HEAD']).strip()}` "
        f"HEAD `{run(['git', 'rev-parse', '--short', 'HEAD']).strip()}`",
        "",
        "Every file in the worktree is listed in `files.csv` with its git status, "
        "syntax-check result, execution status, pipeline membership and orphan "
        "code. Only toolchain/build output is excluded, and the excluded totals "
        "are printed below so the omission is explicit rather than silent.",
        "",
        "## Coverage",
        "",
        "| Dimension | Count |",
        "|---|---|",
        f"| Files inventoried | {len(files)} |",
        f"| Tracked / untracked / ignored | {gits['tracked']} / {gits['untracked']} / {gits['ignored']} |",
        f"| OpenAPI operations | {sum(len(v) for v in spec['paths'].values())} |",
        f"| GET/HEAD probes | {len(results)} |",
        f"| API log categories | {len(logs)} |",
        f"| Logged probe responses | {len(results) - len(unlogged)} |",
        "",
        "### File scope",
        "",
        "| Scope | Files |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(scopes.items())],
        "",
        "### Excluded toolchain / build directories",
        "",
        "| Directory | Files | MiB |",
        "|---|---|---|",
        *[
            f"| `{k}` | {excluded_counts[k]} | {excluded_bytes[k] / (1024 * 1024):.1f} |"
            for k in sorted(excluded_counts)
        ],
        "",
        "### Per-file verdict",
        "",
        "| Verdict | Files | Meaning |",
        "|---|---|---|",
    ]
    meanings = {
        "OK": "inventoried, no defect found by this audit",
        "UNTRACKED": "present on disk, not in git",
        "IGNORED": "git-ignored runtime/state file",
        "ERROR_PARSE": "syntax/format check failed",
        "STATIC_ORPHAN": "no first-party importer",
        "STATIC_UNREACHABLE": "has importers, no path from an entry point",
        "UNMOUNTED_ROUTE_FILE": "api route module with no mounted operation",
        "NAV_ORPHAN": "dashboard page absent from the sidebar",
        "UI_ORPHAN": "dashboard component with no importer",
        "NOT_IN_PIPELINE": "source not reachable from any runtime path",
        "EXPECTED_ORPHAN": "orphan with a recorded disposition in config/visibility_dispositions.json",
    }
    lines += [
        f"| {k} | {v} | {meanings.get(k, '')} |" for k, v in sorted(verdicts.items())
    ]
    lines += [
        "",
        "### Execution status (.py and dashboard .ts/.tsx)",
        "",
        "| Status | Files |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(execs.items())],
        "",
        "### Pipeline membership",
        "",
        "| Membership | Files |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(pipeline.items())],
        "",
        "### Parse / syntax errors",
        "",
        f"Checked formats: `.py` (ast), `.json`, `.toml`, `.yaml`/`.yml`. "
        f"Errors: **{len(parse_errors)}**; skipped (large/unreadable): "
        f"**{len(parse_skipped)}**. TypeScript/JS is covered by the dashboard "
        "compiler and test run, not by this audit.",
        "",
        "| File | Detail |",
        "|---|---|",
    ]
    lines += [
        f"| `{f['path']}` | {f['parse_detail'].replace('|', chr(92) + '|')} |"
        for f in parse_errors
    ] or ["| - | - |"]
    lines += [
        "",
        "### Pipeline stage",
        "",
        "| Stage | Files |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(stages.items())],
        "",
        "### File kinds",
        "",
        "| Kind | Files |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(kinds.items())],
        "",
        "## Runtime verdict",
        "",
        f"- Defects: **{len(defects)}**",
        f"- Probe responses without a matching API log line: **{len(unlogged)}**",
        f"- Orphan log categories: **{len(orphan_logs)}**",
        f"- Static orphans/unreachable modules: **{len(static_orphans)}**",
        f"- Unmounted API route modules: **{len(unmounted)}**",
        f"- Dashboard pages absent from sidebar: **{len(nav_orphans)}**",
        f"- Dashboard components with no importer: **{len(ui_orphans)}**",
        f"- Syntax/format errors: **{len(parse_errors)}**",
        f"- Untracked files: **{len(untracked)}**",
        "",
    ]
    if defects:
        lines += ["### Defect probes", "", "| Method | Path | Status | ms | Error/Body |", "|---|---|---|---|---|"]
        for r in defects:
            body = (r.error or r.body).replace("|", "\\|")[:160]
            lines.append(f"| {r.method} | {r.path} | {r.status or '-'} | {r.latency_ms} | {body} |")
        lines.append("")
    slow = [r for r in results if r.latency_ms >= 3000]
    lines += [
        f"### Slow probes (>= 3000 ms): **{len(slow)}**",
        "",
        "A correct status does not make a multi-second handler acceptable when it "
        "runs on the event loop. These are listed as anomalies even when `OK`.",
        "",
        "| Method | Path | Status | ms |",
        "|---|---|---|---|",
    ]
    lines += [f"| {r.method} | `{r.path}` | {r.status or '-'} | {r.latency_ms} |" for r in slow] or ["| - | - | - | - |"]
    lines.append("")
    lines += ["### Unlogged probe responses", "", "| Method | Path | Status | Started UTC |", "|---|---|---|---|"]
    lines += [f"| {r.method} | {r.path} | {r.status or '-'} | {r.started_utc} |" for r in unlogged] or ["| - | - | - | - |"]
    lines += ["", "### Orphan log categories", "", "| Category | Statuses | Total |", "|---|---|---|"]
    lines += [f"| `{l['category']}` | {l['statuses']} | {l['total']} |" for l in orphan_logs] or ["| - | - | - |"]
    lines += ["", "### Static orphan / unreachable modules", "", "| File | Reachability | Stage |", "|---|---|---|"]
    lines += [f"| `{f['path']}` | {f['reachability']} | {f['pipeline_stage']} |" for f in static_orphans] or ["| - | - | - |"]
    lines += ["", "### Unmounted API route modules", "", "| File |", "|---|"]
    lines += [f"| `{f['path']}` |" for f in unmounted] or ["| - |"]
    lines += ["", "### Dashboard pages absent from sidebar", "", "| Page |", "|---|"]
    lines += [f"| `{dashboard_route(f['path'])}` |" for f in nav_orphans] or ["| - |"]
    lines += ["", "### Dashboard components with no importer", "", "| File |", "|---|"]
    lines += [f"| `{f['path']}` |" for f in ui_orphans] or ["| - |"]
    expected = [f for f in files if f["orphan"] == "EXPECTED_ORPHAN"]
    lines += ["", "### Dispositioned orphans", "",
              "Static analysis cannot see dynamic mounts or deliberate omissions. "
              "These are recorded in `config/visibility_dispositions.json` with a reason.",
              "", "| File | Reason |", "|---|---|"]
    lines += [
        f"| `{f['path']}` | {md_cell(file_dispositions.get(f['path'], ''))} |"
        for f in expected
    ] or ["| - | - |"]
    arbitrated_logs = [l for l in logs if l["disposition"]]
    if arbitrated_logs:
        lines += ["", "### Dispositioned log categories", "", "| Category | Statuses | Total | Reason |", "|---|---|---|---|"]
        lines += [
            f"| `{l['category']}` | {l['statuses']} | {l['total']} | {md_cell(l['disposition'])} |"
            for l in arbitrated_logs
        ]
    lines += ["", "### Untracked files", "", "| File | Scope | Verdict |", "|---|---|---|"]
    lines += [f"| `{f['path']}` | {f['scope']} | {f['verdict']} |" for f in untracked] or ["| - | - | - |"]
    lines += [
        "",
        "## Full probe table",
        "",
        "| Method | Path | Status | ms | Logged | Classification |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.method} | `{r.path}` | {r.status or '-'} | {r.latency_ms} | "
            f"{'yes' if r.logged else 'NO'} | {r.classification} |"
        )
    lines += ["", "## Mutating operations (inventoried, not exercised)", ""]
    for path, ops in sorted(spec["paths"].items()):
        methods = [m.upper() for m in ops if m.upper() in MUTATING]
        if methods:
            lines.append(f"- `{','.join(methods)} {path}` — NOT_EXERCISED (mutation safety)")
    (out / "VISIBILITY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_csv(out / "files.csv", files)
    write_csv(out / "endpoints.csv", [
        {**r.__dict__, "classification_note": r.error or r.body[:200]} for r in results
    ])
    write_csv(out / "logs.csv", logs)
    orphans_md(out, files)
    (out / "run.json").write_text(
        json.dumps(
            {
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "files": len(files),
                "git": dict(gits),
                "scope": dict(scopes),
                "verdict": dict(verdicts),
                "exec_status": dict(execs),
                "in_pipeline": dict(pipeline),
                "parse_errors": len(parse_errors),
                "excluded_files": dict(excluded_counts),
                "probes": len(results),
                "defects": len(defects),
                "unlogged": len(unlogged),
                "orphan_log_categories": len(orphan_logs),
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )


def main() -> int:
    global api_local
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=DEFAULT_API)
    ap.add_argument("--no-sweep", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    api_local = os.environ.get("QNA_AUTH_MODE", "local") == "local"
    day = datetime.now().strftime("%Y-%m-%d")
    out = ROOT / (args.out or f"plan/reports/qna_fullstack_{day}")
    out.mkdir(parents=True, exist_ok=True)

    tracked, untracked, ignored = git_files()
    global py_files
    py_files = [Path(p) for p in (tracked | untracked) if p.endswith(".py")]
    mods = [module_name(p) for p in py_files]
    reverse = resolve_importers(mods)
    graph = imports_by_module()
    roots = {"qna", "quant_nanggroe.api.app", "quant_nanggroe.__main__", "quant_nanggroe.services"}
    reachable = reachable_modules(graph, roots)
    routes = api_routes_from_app()
    spec = app_openapi() if args.no_sweep else fetch_openapi(args.api)
    file_dispositions, log_dispositions = load_dispositions()
    files = classify_files(
        tracked, untracked, ignored, routes, reverse, reachable,
        dispositions=file_dispositions,
    )

    results = [] if args.no_sweep else sweep(args.api, spec)
    log_rows = parse_api_logs(datetime.now(timezone.utc))
    correlate(results, log_rows)
    for r in results:
        r.classification = classify(r)
    logs = log_inventory(log_rows, spec, dispositions=log_dispositions)
    report(out, files, logs, results, spec, file_dispositions, log_dispositions)
    summary = json.loads((out / "run.json").read_text(encoding="utf-8"))
    print(f"inventory: {len(files)} files -> {out}")
    for label in ("git", "scope", "verdict", "exec_status", "in_pipeline"):
        counts = summary[label]
        print(f"  {label:12s} " + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(
        f"  probes={summary['probes']} defects={summary['defects']} "
        f"unlogged={summary['unlogged']} "
        f"orphan_log_categories={summary['orphan_log_categories']} "
        f"parse_errors={summary['parse_errors']}"
    )
    excluded = summary["excluded_files"]
    print(f"  excluded_build_dirs={len(excluded)} files="
          + ", ".join(f"{k}:{v}" for k, v in sorted(excluded.items())[:8]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
