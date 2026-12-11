ARCHIVED 2026-11-26 — superseded by plan/UNIFIED_MASTER_PLAN.md and plan/qna_plan.json (see plan/reports/PLAN_CONSOLIDATION_AUDIT_2026-11-26.md)

> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# UI Roadmap — Quant Tower (Bloomberg-grade)

> Owner: dashboard agent. Python backend side owns `quant_nanggroe/**` only; anything marked
> **[backend]** needs a FastAPI route added by the Python agent before the widget can go live.
> Data rule (load-bearing): a value that was not measured renders `—` (amber `unmeasured`),
> never `0`, never green. Absent ≠ zero. A failed feed = explicit "unavailable" state + Retry.
> Identity: amber `#FFA500` on black, mono, tabular-nums. `DESIGN.md` is the token SSOT.

Status legend: `[x]` live · `[…]` wave 1 (this session) · `[ ]` later wave · **[backend]** blocked on Python side.

## A. Market data & charts (15)
- [x] Live quote cards with change, honest `—` when not reported
- [x] Candlestick (lightweight-charts) — `/market` OHLC tab
- [x] Area + high/low guide lines (recharts)
- [x] Volume bars
- [x] Multi-timeframe 15m/1h/4h/1D
- [x] Entry/SL/TP overlay, drag + arrow-key resize, live WS price badge
- [x] Honest error/empty states for candle feed
- [ ] Crosshair + OHLC readout on hover
- [ ] Session ruler (London/NY/Asia shading) on chart
- [ ] Symbol search in command palette
- [ ] Watchlist pinning (localStorage)
- [ ] Compare mode (2 symbols, normalised %)
- [ ] Percent scale toggle
- [ ] Mint-chart repaint (amber identity for area/grad instead of blue)

## B. Microstructure & flow (10)
- [x] L2 orderbook ladder (`OrderFlowMap`) with depth bars, imbalance, spread sep
- [x] Mounted on market Chart tab — wave 3 (under candle chart, `selectedSymbol`, coarse tick guess per asset class)
- [x] Source badge (Binance/CCXT/MT5 fallback), 503 → quiet no-feed state
- […] Liquidity heatmap (rolling depth snapshots, time x price grid)
- [ ] Spread history sparkline
- [ ] Imbalance flapping detector (bid% crossing 55/45)
- [ ] Time & sales print feed **[backend — needs broker trade prints]**
- [ ] Cumulative delta chart **[backend]**
- [ ] Volume profile / POC / value area **[backend]**
- [ ] Absorption flags
- [ ] Depth refresh rate setting

## C. News, macro & positioning (14)
- [x] News tape (reads `/api/news-scan` daemon file; honest empty while daemon not run) — wave 1 (component + radar mount, 503 → unavailable)
- [ ] News sentiment score bars (when scorer data present)
- [ ] Filter news by pair
- [ ] Economic calendar this week (unofficial FF JSON; fail-closed gateway if blocked) — wave 1
- [ ] High-impact-only filter + event countdown
- [ ] Event → price reaction snapshot **[backend]**
- [ ] COT positioning card (CFTC Socrata, futures majors incl. crypto/EMDX) — wave 1
- [ ] COT net-position trend graph
- [ ] COT per-pair mapping table + unmapped honest state
- [x] FedWatch rate probabilities — wave 3 (backend `engine/macro/fedwatch.py` yfinance ZQ → CME probability tree; `/macro` page fail-closed)
- [ ] Hawkish/dovish tone meter **[backend — news scorer]**
- [ ] Fear & Greed index (alternative.me) — wave 1
- [ ] Retail sentiment (broker positioning) **[backend]**
- [ ] DXY/yields/spread snapshot card **[backend]**

## D. Screening (10)
- [x] Scanner page with results table — new `/screener` page (sort/filter/CSV/presets/deep-link/refresh)
- [x] Sortable columns (ATR%, trend state, RSI) — CHANGE%, PRICE, RSI14, ATR14 header-click sort
- [x] Asset-class filter (FX/crypto/metals/indices) — FX/Crypto/All chips + symbol search
- [ ] Signal-strength column with score — needs `/api/market/signals` to carry per-symbol strength (currently single-symbol only)
- [x] Save filter presets (localStorage) — `qna.scan.default`
- [x] Export CSV
- [x] Screener refresh cadence setting — fixed 30s auto-refresh
- [x] Screener → chart deep link — row click `/market?symbol=`
- [x] Screener honest-unavailable state (currently blank on 502) — explicit down state + Retry
- [ ] Screening alerts feed **[backend]**

Wave-2 note: `/scanner` route never existed on this tree; screener was built as `/screener` (nav "Screener", trading group). RSI14/ATR14 computed client-side from `/api/market/candles/{sym}?limit=100` for all 6 mapped symbols.

## E. Backtest & analytics (12)
- [x] Equity curve (recharts area)
- [x] Walk-forward per-symbol status (double-bezel)
- [x] OOS evidence verdict display
- [ ] Drawdown curve
- [ ] Sharpe / Sortino / PF / expectancy tiles
- [ ] Win-rate + R-multiple distribution histogram
- [ ] Monthly returns heatmap
- [ ] Strategy comparison table
- [ ] Trade list with journal drill-down
- [ ] Regime lens overlay
- [ ] Risk gauge (exists `risk-gauge.tsx`) — keep, restyle amber
- [ ] Kelly sizing explainer card

## F. Risk & portfolio (10)
- [x] Kill-switch state in rail + HALTED chip in header
- [x] Risk-profile apply UI (settings Risk Limits card) — wave 3; profile chips fill `riskLimits` state and reuse existing `save()` PUT flow, confirm dialog
- [x] Portfolio exposure charts (`/portfolio`)
- [ ] Portfolio heat meter (daily/weekly loss vs limit bars)
- [ ] Weekly-loss veto indicator **[backend gap P1]**
- [ ] Account selector + tradable-accounts warning state
- [ ] Margin usage gauge
- [ ] Risk-check preview endpoint integration (deny reasons surfaced)
- [ ] Position sizing calculator
- [ ] Loss-limit alert strip

## G. Trading actions (8)
- [x] Order ticket with risk-check denial surfacing (`/trading`)
- [x] SL/TP modify on chart (`/market` overlay)
- [ ] Pending orders list + cancel-all (advisory copy) **[backend wiring]**
- [ ] Partial close controls
- [ ] Order audit trail drawer
- [ ] Rate-limit / broker error surfacing (dedicated error strip)
- [ ] One-click flatten (confirm modal, fail-closed)
- [ ] Ticket presets (risk % → lot preview)

## H. Agents & committee (10)
- [x] Assistant chat SSE (`/assistant`) with error frames
- [x] Self-improvement gate panel
- [x] Five-member committee display (Bull/Bear/Macro/Risk/Exec) — `/api/council/members` roster + MemberRoster in committee/page.tsx
- [x] VETO badge for RiskOfficer (confidence zeroed ≠ low conviction) — committee/page.tsx RISK VETO badge
- [x] Quorum state indicator — QUORUM/NO QUORUM badge + Quorum Met stats card (threshold 3/5)
- [x] Vote history table — `/api/council/vote-history` + VoteHistoryTable in committee/page.tsx
- [x] Agent registry live status list — agents/page.tsx honest idle/not-reported (liveness not reported by /api/agents/status)
- [x] Chat session export (md/json) — assistant/page.tsx download buttons in Exchange header
- [x] Custom LLM provider override (base URL + key) — Settings card + api-client API_BASE resolution
- [x] Prompt/response log viewer — assistant/page.tsx session-scoped client-side log with viewMode toggle

## I. Terminal surface (8)
- [x] `/terminal` Bloomberg clone: quotes, positions, risk 9-gate, L2 orderbook
- [x] Terminal command bar + panels (`TerminalLayout`, `CommandBar`)
- [ ] Terminal watchlist drag-reorder
- [ ] Terminal layout presets
- [ ] Terminal focus mode (single panel)
- [ ] Terminal macro panel (rates + DXY strip)
- [ ] Terminal news strip (same feed as C)
- [ ] Terminal palette `/` hotkey

## J. Settings & config (10) — wave 1 foundation
- […] `/settings` page: theme accents, density, font size
- [x] LLM base URL override (localStorage → `API_BASE` resolution in `api-client.ts`) — shipped with Settings card
- [ ] Widget custom source override (per-widget data URL)
- [ ] Polling interval per widget
- [ ] Timezone switch (local/UTC/broker)
- [ ] Notification preferences
- [ ] Data-source status matrix (which feeds alive, cached, dead)
- [ ] Hotkey reference sheet
- [ ] Danger zone: reset localStorage, clear cache
- [ ] Import/export settings JSON

## K. Responsibility quality (cross-cutting) (7)
- [x] Four-state cards (loading/measured/empty/unmeasured) in shared `status-card`
- [x] pct-input guardrails, honest purple warning states
- [ ] Apply four-state rule uniformly across every new component
- [ ] Global error strip (top banner for failed feeds)
- [ ] Skeletons for every polling widget
- [ ] Keyboard nav + visible focus rings everywhere
- [ ] aria-labels on all interactive data rows

## L. Global HUD (6)
- [x] Status strip: feed state, HALTED chip, refresh, notifications
- [x] Command palette
- [ ] Latency badge (last request RTT)
- [ ] Connection status pill for WS + polling
- [ ] Event feed (exists `EventStream`) — surface in header drawer
- [ ] Bump all-refresh button (parallel refetch)

## Waves
1. **Wave 1 (this session):** Liquidity heatmap, News tape, Econ calendar, COT card, Fear&Greed,
   Settings page + LLM override, radar tab on `/market`.
2. **Wave 2:** Screening upgrades (D), analytics tiles (E), portfolio heat (F), terminal polish (I).
3. **Wave 3 (backend-dependent):** FedWatch, time&sales, delta/volume profile, committee display,
   hawk/dove, retail sentiment, correlation matrix.
4. **Wave 4:** Cross-cutting polish pass (K) + per-page restructure.

Broken windows from audit: `emoji` icon maps (channels/notifications/agents), missing exit
animation for `slide-down`, 43 pages still using per-page ad-hoc styling.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:30:00 - Session sync: markdown updated, goal continuation planned -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
