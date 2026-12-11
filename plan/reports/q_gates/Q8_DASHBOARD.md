# Q8 dashboard verification — 2026-11-26

Environment: `C:\qna_main\dashboard`, Node `v26.4.0`, npm `11.17.0`.
Dependencies were installed with `npm ci --no-audit --no-fund` (557 packages,
~2 min). `node_modules/` is gitignored. No application environment variables
were added; no backend was started.

## Defect found and fixed

The first full test run failed one test:

```
FAIL src/components/layout/__tests__/nav-routes.test.ts
AssertionError: expected [ '/doctor' ] to deeply equal []
Test Files 1 failed | 46 passed (47)
Tests      1 failed | 462 passed (463)
```

`sidebar.tsx` advertised `/doctor`, but `dashboard/src/app/doctor/page.tsx`
does not exist. The backend has `GET /doctor`, but the dashboard page was never
built. The dangling nav entry was removed (honest UI: no link to a 404). The
backend endpoint is unchanged.

## Results after the fix

| Command | Result | Exit |
|---|---|---|
| `npm test` | **47 files / 463 tests passed**, 116.65 s | 0 |
| `npx tsc --noEmit --skipLibCheck` | no diagnostics, 37.13 s | 0 |
| `npm run build` | production build completed, 73.48 s | 0 |
| `nav-routes.test.ts` | 6/6 passed | 0 |

After `T6.7` added the provenance badge and its render test (2026-11-26):

| Command | Result | Exit |
|---|---|---|
| `npx vitest run provenance` | 2 files / 8 tests passed, 4.49 s | 0 |
| `npm test` | **48 files / 465 tests passed**, 74.65 s | 0 |
| `npx tsc --noEmit --skipLibCheck` | no diagnostics | 0 |
| `npm run build` | production build completed, 29.33 s | 0 |

CI already runs the same typecheck and `npm run test` on Node 20
(`.github/workflows/ci.yml` lines 64–79). Local run used Node 26, so CI parity is
not proven by this run.

## Scope

Read-only UI verification plus one nav-list correction. No trading path,
backend route, permission, risk limit, or kill-switch state was changed. The
production build (`npm run build`) completed with exit 0 in 73.48 s; `.next/`
is build output and not committed.
