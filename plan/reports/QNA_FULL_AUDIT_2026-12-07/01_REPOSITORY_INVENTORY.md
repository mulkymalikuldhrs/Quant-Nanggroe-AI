# Repository Inventory

**Audit date:** 2026-12-07 (WIB)

## Top-level structure

The repository contains a Python/FastAPI application and domain package, a Next.js dashboard, one Rust risk-core crate, tests, plans, documentation, and local development/audit artifacts. The working tree was already dirty before this audit; those changes were preserved and checkpointed externally.

## Measured inventory

| Surface | Count | Counting rule |
|---|---:|---|
| Dashboard pages | 46 | `dashboard/src/app/**/page.tsx`, including root `/` |
| Dashboard non-root pages | 45 | Same inventory excluding root |
| Next.js API route files | 11 | `dashboard/src/app/api/**/route.ts` |
| FastAPI route Python files | 47 | `quant_nanggroe/api/routes/*.py`, including `__init__.py` |
| FastAPI route decorator declarations | 208 | `@router` / `@app` GET/POST/PUT/PATCH/DELETE/WebSocket decorators; not deduplicated OpenAPI operations |
| Python files under `quant_nanggroe` | 1,062 | Recursive `*.py` count |
| Top-level Python test files | 282 | `tests/test_*.py` |
| Rust crates | 1 | `rust/**/Cargo.toml` |
| Dashboard test files | 55 | Current Vitest run |
| Dashboard tests | 507 | Current Vitest run |

## Dashboard route inventory

`/`, `/accounts`, `/agents`, `/api-explorer`, `/architecture`, `/assistant`, `/autonomous`, `/backtest`, `/brokers`, `/candle-monitor`, `/channels`, `/colony`, `/committee`, `/config`, `/config/files`, `/control`, `/data-pipeline`, `/evaluator`, `/events`, `/evolution`, `/export`, `/factors`, `/logs`, `/macro`, `/market`, `/memory`, `/monitor`, `/notifications`, `/orderflow`, `/pipeline`, `/portfolio`, `/projection`, `/qna-status`, `/risk`, `/runtime`, `/scheduler`, `/screener`, `/security`, `/signals`, `/strategies`, `/terminal`, `/tools`, `/trading`, `/trading/history`, `/vector`, `/walkforward`.

## Next.js API route inventory

`/api/candle-monitor`, `/api/cot-data`, `/api/crypto-pulse`, `/api/econcalendar`, `/api/logs`, `/api/logs/export`, `/api/macro-pulse`, `/api/news-scan`, `/api/notifications`, `/api/qna-status`, `/api/readiness`.

## Rust

The Rust workspace currently contains one crate: `rust/qna-risk-core` (`qna-risk-core`, version 0.1.0, edition 2021, declared `rust-version = 1.75`, `cdylib` + `rlib`). It is described as deterministic risk kernels with a C ABI for the Python runtime. Tests, ABI parity, Python bindings, release build, and rollback verification remain pending.

## Important limitations

Counts are file/decorator inventory, not proof that every page is linked, every route is mounted, or every API contract is implemented. The 208 FastAPI decorators are declarations, not a count of unique, reachable, healthy operations. Runtime health probes on ports 3000 and 8000 were unavailable at audit time.
