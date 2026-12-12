> **ARCHIVED _ui_inventory.md — do not act on this file at the repo root.**
>
> Scratch inventory. Superseded by docs/REPO_CLEANUP_2026-10-02.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `_ui_inventory.md`.

---

# UI Inventory — QNA Dashboard

**Generated:** 2026-09-27 (re-derived directly; the delegated sub-agent for this
task failed with a connection error, so this was produced locally)

| Metric | Value |
|---|---|
| Routes (`app/**/page.tsx`, excluding `app/api`) | **35** |
| Page LOC total | **11,446** |
| Client components | 34 of 35 |
| Next API route handlers (`app/api/**/route.ts`) | **105** |
| Backend routes (live OpenAPI) | **179** |
| Truly dangling frontend contracts | **0** |
| Confirmed dead components | **0** |

## Routes

| Route | LOC | Kind | /api refs |
|---|---:|---|---|
| `/trading` | 1022 | client | 1 |
| `/settings` | 615 | client | 2 |
| `/risk` | 610 | client | 2 |
| `/autonomous` | 534 | client | 4 |
| `/evolution` | 522 | client | 4 |
| `/strategies` | 515 | client | 1 |
| `/market` | 502 | client | 1 |
| `/backtest` | 490 | client | 1 |
| `/` | 475 | client | 1 |
| `/candle-monitor` | 438 | client | 1 |
| `/pipeline` | 394 | client | 1 |
| `/walkforward` | 383 | client | 1 |
| `/agents` | 349 | client | 1 |
| `/config` | 345 | client | 1 |
| `/portfolio` | 332 | client | 1 |
| `/trading/history` | 311 | client | 1 |
| `/macro` | 299 | client | 1 |
| `/data-pipeline` | 278 | client | 1 |
| `/committee` | 256 | client | 1 |
| `/export` | 249 | client | 3 |
| `/notifications` | 247 | client | 1 |
| `/brokers` | 243 | client | 1 |
| `/colony` | 228 | client | 1 |
| `/evaluator` | 223 | client | 1 |
| `/control` | 212 | client | 1 |
| `/channels` | 208 | client | 1 |
| `/qna-status` | 205 | client | 1 |
| `/security` | 196 | client | 1 |
| `/tools` | 194 | client | 1 |
| `/memory` | 133 | client | 1 |
| `/architecture` | 109 | client | 1 |
| `/orderflow` | 109 | client | 1 |
| `/terminal` | 95 | client | 1 |
| `/factors` | 81 | client | 1 |
| `/vector` | 48 | client | 1 |

## Two false positives I ruled out

Recorded because a naive scan reports both as defects:

1. `/autonomous -> /api/autonomous/${action}` looks dangling, but the backend
   has 8 real routes under it: `evaluate, evolve, reallocate, self-awareness,
   start, status, stop, validate`. It is a template literal; the matcher
   collapsed it to `{}` and failed to compare. **Not dangling.**

2. Six components look unreferenced by filename count — `app-layout`,
   `command-palette`, `assistant-widget`, `agent-card`, `dialog`, and the new
   `CommandBar.test.tsx`. Filename matching is the wrong test; they are
   imported by *symbol*: `app/layout.tsx:5-6,43-44` (AppLayout, CommandPalette)
   and `app-layout.tsx:7,38` (AssistantWidget). **All live.**

## Lint baseline (measured, not inherited)

`npx eslint` -> **219 problems (95 errors, 124 warnings)**, exit 1.

| Rule | Count |
|---|---:|
| `@typescript-eslint/no-explicit-any` | 54 |
| `react-hooks/set-state-in-effect` | 33 |
| `@typescript-eslint/no-unused-vars` (warn) | 116 |
| `react-hooks/immutability` | 3 |

Worst files by error count: `strategies/page.tsx` (18), `page.tsx` (10),
`terminal/page.tsx` (10), `portfolio/page.tsx` (4).

## Other gates

| Gate | Result |
|---|---|
| `pytest` | 77 passed, 3 skipped, 0 failed (362s) |
| `tsc --noEmit` | exit 0 |
| `vitest run` | 4 files, 94 passed, 0 failed |

## Known live defects (not in the lint count)

- `/channels` conditional `useEffect` **crashed** the page — fixed `88535554`.
  Missed by the earlier 10-page browser sweep.
- `.vxc` broker symbols in two live defaults — fixed `c774d17b`. See
  `SYMBOL_SUFFIX_DEFECT.md`.
- `/orderflow` renders blank (returns `null`) on a 503, with no
  "market closed" message. Not fixed.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
