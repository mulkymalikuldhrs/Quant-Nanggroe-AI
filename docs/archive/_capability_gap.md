> **ARCHIVED _capability_gap.md — do not act on this file at the repo root.**
>
> Scratch analysis. Superseded by docs/GAPS.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `_capability_gap.md`.

---

# Backend Capability vs UI Exposure

**Date:** 2026-09-27 · **Updated 2026-09-28**

> ## ✅ UPDATE 2026-09-28 — 5 of these routes now HAVE a UI surface
>
> `dashboard/src/components/control/OpsPanels.tsx` was added to `/control` and
> surfaces 5 of the previously-invisible read-only routes:
>
> | Route | Panel | Notes |
> |---|---|---|
> | `POST /api/market/regime` | Market Regime | typed from `MarketRegimeResponse` (9 fields) |
> | `POST /api/trading/risk-check` | Risk Check | typed from `RiskCheckResponse` (13 fields) |
> | `GET /api/trading/trades` | Trade History | schema is `{}` → rendered raw |
> | `GET /api/trading/accounts/ledger` | Account Ledger | schema is `{}` → rendered raw |
>
> **Correction to the original brief:** two of these are **POST, not GET**.
> `/api/market/regime` and `/api/trading/risk-check`. Verified against the live
> OpenAPI spec.
>
> **Not yet surfaced** (still no UI): `/api/portfolio/stress-test`,
> `/api/trading/purified/status`, `/api/market/pressure/{symbol}`,
> `/api/brokers/{name}/account`, `/api/brokers/{name}/positions`.
> **Effective not-exposed count: ~66 (was 71).**
>
> The original text below is unchanged and still accurate for the remaining set.

**Date:** 2026-09-27

Produced locally — all three delegated sub-agents for this work failed with
`Connection error` (`kc/kilo-auto/free` unresponsive on 3/3 attempts, `api_calls=1`
each, so they never executed). Re-derived against the live OpenAPI spec.

| Metric | Value |
|---|---|

| Backend routes (live OpenAPI) | **179** |

| Exposed in the dashboard | **108** |

| **Not exposed** | **71 (40%)** |


## Correction — my first count was inflated

A first pass reported 91 not-exposed. That matcher stopped at `$`, so it could not
see template-literal paths like `` `/api/market/orderbook/${sym}` `` — which I had
already seen in use at `OrderFlowMap.tsx:58`. Fixing the pattern captured 158 UI
path literals instead of ~120 and moved 20 routes from "missing" to "exposed".
The real figure is **71**.


## Not-exposed routes by tag

| Tag | Count |
|---|---:|
| Trading | 11 |
| Market | 8 |
| Causal Engine | 7 |
| Memory | 6 |
| memory | 6 |
| options | 6 |
| Strategies | 5 |
| signals | 4 |
| RL | 3 |
| autonomous | 3 |
| config | 3 |
| Credentials | 2 |
| debate | 2 |
| Monitor | 2 |
| Risk Config | 2 |
| Backtest | 1 |
| Portfolio | 1 |
| Colony | 1 |
| council | 1 |
| Config Files | 1 |
| Export | 1 |
| export | 1 |

## Operator-critical gaps (risk / execution / P&L)

These are the ones that matter for running the fund — a human cannot see or use
them from the dashboard today:

| Route | Tag |
|---|---|
| `/api/portfolio/stress-test` | Portfolio |
| `/api/trading/accounts/ledger` | Trading |
| `/api/trading/cycle` | Trading |
| `/api/trading/purified/close/{ticket}` | Trading |
| `/api/trading/purified/cycle` | Trading |
| `/api/trading/purified/positions` | Trading |
| `/api/trading/purified/start` | Trading |
| `/api/trading/purified/status` | Trading |
| `/api/trading/purified/trade` | Trading |
| `/api/trading/purified/trades` | Trading |
| `/api/trading/risk-check` | Trading |
| `/api/trading/trades` | Trading |

**Notable:** the entire `/api/trading/purified/*` family (6 routes — start, stop,
status, cycle, positions, trade, trades, close) has **no UI surface at all**. If
`purified` is a live execution path, that is a significant blind spot; if it is
experimental, it should be labelled so, not left ambiguous.


## Method and its limits

A backend route is counted EXPOSED if a literal in `dashboard/src/**/*.{ts,tsx}`
normalises to that route's path shape. This is a **static** check: it cannot see a
path assembled at runtime from fragments, and it does not prove a route is
*reachable* — only that some code names it. Two corrections were required before
this number was trustworthy, which is itself the caveat: treat 71 as a floor to
verify, not a settled fact.


## Cross-references

- `_ui_inventory.md` — 35 routes, 0 dangling contracts, 0 dead components
- `CONTROL_PANEL.md` — the read-only command surface and its refusal tests
- `SYMBOL_SUFFIX_DEFECT.md` — live defaults using non-existent broker symbols

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
