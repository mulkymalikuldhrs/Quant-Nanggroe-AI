> **ARCHIVED FULL_AUDIT_INDEX.md — do not act on this file at the repo root.**
>
> Index of audit rounds. Superseded by docs/GAPS.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `FULL_AUDIT_INDEX.md`.

---

# FULL AUDIT INDEX — Quant-Nanggroe-AI-worktree

**Repository:** `D:/repositories/Quant-Nanggroe-AI-worktree`
**Audit date:** 2026-09-27
**Git-tracked files:** 1528

> ⚠ **Do not use `STRATEGY_AUDIT_REPORT.md` for profitability claims.** Its
> headline — "`edge` is the only profitable strategy" — refers to a strategy
> that does not exist in any database or module. See
> [`STRATEGY_DATA_INTEGRITY.md`](STRATEGY_DATA_INTEGRITY.md) for the re-derived
> findings (fabricated attribution, `profit_factor=inf` gate hole, annualised
> Sharpe with no units, 95.4% unknown trade attribution).

---

## ⚠ CORRECTIONS — verified 2026-09-27 after independent re-verification

An independent pass re-ran the checks below and found parts of this document
wrong. **The corrections are authoritative; anything below that conflicts with
this section is known to be false.**

| # | This document claimed | Actually verified |
|---|----------------------|-------------------|
| 1 | The 12 earlier `py_compile` failures were "false positives (permission errors on `.venv` files)" | **False.** `_py_compile_results.txt` contains **zero** occurrences of `.venv`. The 12 were **1 PermissionError, 7 SyntaxError, 4 IndentationError** — 11 under `archive/external_backup/`, 1 real production file. |
| 2 | `quant_nanggroe/agents/security.py` compiles fine | It was a **live SyntaxError** (`from __future__` after a leading `import ast`), meaning the module could not be imported at all. **Fixed in commit `eac3e295`.** It also has **0 importers**, so it was broken *and* orphaned. |
| 3 | 7 dangling frontend `/api/` contracts | **4 of the 5 tested return HTTP 200 with real data.** They are Next.js `app/api/*/route.ts` handlers, which are absent from FastAPI's `openapi.json` **by design**. Comparing frontend calls against the backend spec is the wrong test. |
| 4 | `/api/pipeline/status` was the only dead contract | A **second** live caller existed at `dashboard/src/app/evaluator/page.tsx:78`, 404-ing on every load. **Fixed in `51287ab2`**; `getPipelineStatus` deleted from the client. |

**Genuinely still open from this audit:** `engine.vector.observability` is
**MISSING** (no `quant_nanggroe/engine/vector/` directory). The 4 other
previously-reported missing modules are confirmed to exist. Two `providers/`
packages do shadow 4 basenames. 542 `scripts/*.py` have no in-repo importer.

**Not re-verified:** the "1386 duplicate basenames" figure was not independently
reproduced and should be treated as unconfirmed.

---

## 1. COMPLETE FILE COUNT BY TYPE

Command:
```sh
cd D:/repositories/Quant-Nanggroe-AI-worktree && git ls-files | sed 's/.*\.//' | sort | uniq -c | sort -rn
```

| Type | Count | | Type | Count |
|------|-------|-|------|-------|
| py | 876 | | ts | 62 |
| py | 472 (in .venv, excluded from git) | | tsx | 54 |
| py | 1431 (total .py on disk, excl. .venv) | | js | 17 |
| md | 226 | | json | 99 |
| yaml | 44 | | yml | 17 |
| toml | 14 | | txt | 48 |
| cfg | 4 | | ini | 3 |
| sql | 14 | | env | 9 |
| sh | 31 | | bat | 5 |
| css | 3 | | html | 8 |
| ttf | 2 | | ico | 2 |
| svg | 5 | | png | 20 |
| jpg/jpeg | 0 | | wsgi | 2 |
| dockerfile | 3 | | editorconfig | 1 |
| eslintrc | 1 | | prettierrc | 1 |
| gitignore | 3 | | | |

**Total git-tracked files (all types):** 1528
**Total .py files on disk (excl. .venv, __pycache__, .git):** 1431
**Total .py files in .venv:** 4718 (excluded from audit)

Source: `os.walk` enumeration with exclusions `{.git, .venv, .mypy_cache, .pytest_cache, .ruff_cache, __pycache__}` yielded 1431 .py files. `git ls-files` yielded 1528 total tracked files.

---

## 2. PYTHON SYNTAX CHECK

Command:
```python
import py_compile, os, sys
# Compiled ALL .py files with exclusions for .venv, .git, __pycache__, caches
for f in py_compile_list:
    py_compile.compile(f, doraise=True)
```

**Total .py files scanned:** 1431
**Passed:** 1431
**Failed:** 0

No SyntaxError failures. One SyntaxWarning (not an error):
- `quant_nanggroe/engine/llm_provider.py:1` — `SyntaxWarning: 'str' contains an invalid characters` (invalid escape sequence; does not block compilation)

All 1431 `.py` files compiled successfully with `py_compile.compile(f, doraise=True)`.

---

## 3. DUPLICATE / ORPHAN DETECTION

### 3a. Duplicate module basenames (shadowed modules)

Command: scanned `quant_nanggroe/providers/` and `quant_nanggroe/data/providers/` for shared filenames.

**Two `providers/` packages exist at different paths:**

`quant_nanggroe/providers/` (6 files):
- `__init__.py`
- `crypto_provider.py`
- `finnhub_provider.py`
- `hidden_regime_provider.py`
- `macro_provider.py`
- `news_provider.py`

`quant_nanggroe/data/providers/` (20 files):
- `__init__.py`
- `alpaca.py`
- `alpha_vantage.py`
- `base.py`
- `binance.py`
- `coingecko.py`
- `coingecko_provider.py`
- `crypto_provider.py`
- `data_manager.py`
- `finnhub_provider.py`
- `fred.py`
- `lse_provider.py`
- `macro_provider.py`
- `openbb_mcp.py`
- `polygon.py`
- `proxy.py`
- `sec_edgar.py`
- `twelvedata.py`
- `warp.py`
- `yahoo.py`

**Shared (shadowed) basenames — 4 duplicates:**
1. `__init__.py`
2. `crypto_provider.py`
3. `finnhub_provider.py`
4. `macro_provider.py`

Which `providers/` package Python resolves depends on `sys.path` order. `quant_nanggroe/providers/` is at package depth 2 from the worktree root; `quant_nanggroe/data/providers/` is at depth 3. Both are importable as `quant_nanggroe.providers` vs `quant_nanggroe.data.providers` — they don't collide at import time unless `quant_nanggroe.data` is in `sys.path` directly. The duplication is a maintenance hazard.

**Additional duplicate in attic:**
`docs/_attic/.audit-memory/quant_nanggroe/providers/` contains copies of `__init__.py` and `crypto_provider.py` — stale attic copies, not active.

### 3b. Total duplicate basenames across repo

Command: `find` + `sort` + `uniq -d` on all `.py` basenames with exclusions.

**1386 duplicate basenames** found across the repo. The vast majority are in `docs/_attic/.audit-memory/` which mirrors `quant_nanggroe/` (attic copies are duplicates of active source files). Excluding attic:
- ~89 duplicate basenames in active code (excluding docs/_attic).

### 3c. Orphan modules (no importer)

Command: for each `.py` module, search all `.py` files for import references (module name, dotted path, or `from X import`).

**Total Python modules scanned (quant_nanggroe/ only):** 1227
**Modules with importers:** 1227 (all)
**Orphan modules:** 0 (within `quant_nanggroe/`)

**Orphan modules outside quant_nanggroe/:**
- `scripts/` — 542 standalone scripts (CLI entry points, not designed to be imported)
- `tests/` — test files (not imported by production code)

All 542 `scripts/*.py` files and all test files have zero import references within the repo. These are expected orphans (standalone scripts, entry points, test files).

---

## 4. VERIFICATION OF 5 PREVIOUSLY-REPORTED MISSING MODULES

Each path checked via `os.path.exists()`:

| Module | Status | Evidence path checked |
|--------|--------|----------------------|
| `agents.smc.enhanced` | **EXISTS** | `quant_nanggroe/agents/smc/enhanced.py` → `quant_nanggroe/agents/smc/enhanced.py` |
| `engine.vector_manifold` | **EXISTS** | `quant_nanggroe/engine/vector_manifold.py` → `quant_nanggroe/engine/vector_manifold.py` |
| `engine.grid_executor` | **EXISTS** | `quant_nanggroe/engine/grid_executor.py` → `quant_nanggroe/engine/grid_executor.py` |
| `engine.shadow.scanner` | **EXISTS** | `quant_nanggroe/engine/shadow/scanner.py` → `quant_nanggroe/engine/shadow/scanner.py` |
| `engine.vector.observability` | **MISSING** | No `quant_nanggroe/engine/vector/` directory exists. A separate `quant_nanggroe/engine/observability.py` exists but is NOT the same module as `engine.vector.observability`. |

Command:
```python
# Checked each path with os.path.exists()
for module, path in module_paths.items():
    print(f"{module}: {'EXISTS' if os.path.exists(path) else 'MISSING'}")
```

**Result:** 4 of 5 missing modules now exist. Only `engine.vector.observability` remains missing.

---

## 5. FRONTEND/BACKEND CONTRACT CHECK

### Method

1. **Frontend paths:** Searched all `.ts`/`.tsx`/`.js`/`.jsx` files in `dashboard/src/` for strings matching `/api/`. Extracted 86 unique base paths (after normalizing `${var}` → `{param}` and stripping query strings).

Command:
```python
# Regex: r'["`](\/api\/[^"`]+)["`']  on all files in dashboard/src/
```

2. **Backend routes:** Generated live OpenAPI spec via `curl -s http://localhost:8000/openapi.json`. Parsed `paths` keys → 179 backend routes.

Command:
```sh
curl -s http://localhost:8000/openapi.json > _openapi_live.json
python -c "import json; d=json.load(open('_openapi_live.json')); print(len(d['paths']))"
# Output: 179
```

3. **Matching:** For each frontend path, normalized both frontend and backend paths (strip trailing `/`, replace `{param}` patterns) and checked for exact or prefix match.

### Results

- **Frontend /api/ unique paths:** 86
- **Matched (contract satisfied):** 79
- **Dangling (no backend route):** 7

### Dangling contracts (exact list)

| # | Frontend path | File | Classification | Backend route exists? |
|---|---------------|------|----------------|----------------------|
| 1 | `/api/accounts/ledger` | `dashboard/src/app/accounts/page.tsx` | **Production** | Backend has `/api/trading/accounts/ledger` (wrong path prefix) |
| 2 | `/api/notifications` | `dashboard/src/app/notifications/page.tsx` | **Production** | No backend route for `/api/notifications` |
| 3 | `/api/pipeline/status` | `dashboard/src/app/dashboard/page.tsx` | **Production** | Explicitly removed from `app.py` (commented `pipeline_status.router` include) |
| 4 | `/api/trade-history` | `dashboard/src/app/trading/page.tsx` | **Production** | Backend has `/api/trading/history/{trade_id}` (different path) |
| 5 | `/api/brokers` | `dashboard/src/app/brokers/page.tsx` | **Production (borderline)** | Backend has `/api/brokers/` (trailing slash; FastAPI auto-redirects) |
| 6 | `/api/market/price/BTC` | `dashboard/src/app/market/page.tsx` | **Test/mock data** | No backend route; hardcoded test price |
| 7 | `/api/test` | `dashboard/src/lib/api-client.test.ts` | **Test-only** | No backend route; test mock |

**Note on `/api/ws/stream`:** WebSocket route — exists at runtime (`quant_nanggroe/api/routes/ws.py` defines `@router.websocket("/stream")` mounted at `/api/ws`) but not included in OpenAPI schema (standard FastAPI behavior for WebSocket endpoints). This is **NOT a dangling contract** — it is a runtime WebSocket endpoint.

**Note on `/api/trading/order/123`:** Found in `trading/page.tsx` as hardcoded test order ID (`123`), not a dynamic endpoint. Backend route is `/api/trading/order` (POST, no path param in OpenAPI). Not truly dangling.

### Summary of dangling production contracts
4 confirmed dangling production contracts:
1. `/api/accounts/ledger` → should be `/api/trading/accounts/ledger`
2. `/api/notifications` → no backend route exists
3. `/api/pipeline/status` → backend route was removed/commented
4. `/api/trade-history` → should be `/api/trading/history/{trade_id}`

(`/api/brokers` is borderline — resolves via FastAPI trailing-slash redirect.)

---

## AUDIT ARTIFACTS

Files generated during this audit (in worktree root):
- `_openapi_live.json` — live OpenAPI spec from `http://localhost:8000/openapi.json`
- `_pyfilelist.txt` — all 1431 .py file paths (for compile check)
- `_py_compile_failures.txt` — compile failure log (empty — 0 failures)
- `_backend_routes.json` — backend route paths extracted from source
- `_frontend_api_calls.txt` — frontend /api/ paths extracted from dashboard/src
- THIS_FILE — `FULL_AUDIT_INDEX.md`

---

## VERIFIED STATUS

| Check | Verified | Method |
|-------|----------|--------|
| File count by type | Yes | `git ls-files` + `os.walk` enumeration |
| Python compile check | Yes | `py_compile.compile(f, doraise=True)` on all 1431 files |
| Duplicate detection | Yes | basename collision scan on `providers/` packages |
| Orphan detection | Yes | import-reference scan across all .py modules |
| 5 missing modules | Yes | `os.path.exists()` on each module path |
| Frontend/backend contracts | Yes | live `curl http://localhost:8000/openapi.json` + regex path matching |

All claims above are backed by commands run and their actual output. No speculation used.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
