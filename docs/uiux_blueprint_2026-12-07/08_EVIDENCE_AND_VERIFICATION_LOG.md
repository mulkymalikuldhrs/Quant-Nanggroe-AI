# Evidence & Verification Log

**Audit date:** 2026-12-07 (WIB)

| Check | Result | Notes |
|---|---|---|
| Dashboard route inventory | 46 page files | Root plus 45 non-root pages |
| Next.js API route inventory | 11 route handlers | Dashboard-side proxies/handlers |
| FastAPI route inventory | 208 decorator declarations | Not deduplicated OpenAPI operation count |
| Dashboard Vitest | 507 passed / 55 files | Passed before latest concurrent OMP UI changes; rerun after UI merge |
| Dashboard TypeScript | Passed | `tsc --noEmit --incremental false`; rerun after UI merge |
| Dashboard ESLint | 0 errors / 116 warnings | `src` scope; rerun after UI merge |
| Python full suite | 3,531 passed / 13 skipped / 90 warnings | Exit 0; 3 subtests passed |
| Python compile/quality gate | Passed | 1,511 files, 0 parse failures; path gate 0 violations (2 allowlisted); permission and order-send gates passed |
| Permission evidence gate | No strategies in ledger | Valid NO-GO; no strategies promoted |
| Scorer imports | 8/8 passed | All 8 scorers importable |
| Truth source-of-truth | `TRUTH.md up to date` | Generated via sanctioned script; 116 strategy decorators; 46 pages |
| Rust tests | 9 passed | `cargo test --locked --offline` |
| Rust release build | Up to date | Exit 0; existing DLL/RLIB artifacts; clean rebuild not forced |
| Rust clippy/rustfmt | Blocked | Toolchain components not installed; no download attempted |
| Runtime | Partial | Dashboard root 200; API `/health` 503; readiness 25/120 CAPITAL NO-GO; guardian 8/10 with api_health and heartbeat failing |

## Important limitation

Dashboard test/typecheck/lint results were captured before the current OMP UI merge completed. They must be rerun against the final merged UI. Python tests and gates were rerun after the targeted backend test fixes.
