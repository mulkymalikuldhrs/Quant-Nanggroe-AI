ARCHIVED 2026-11-24 — superseded by dashboard/DESIGN.md

> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

<!-- BEGIN:nextjs-agent-rules -->

# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

---

## QNA Dashboard — New Features (CANONICAL v8.2.0)

- `/terminal` — Bloomberg Terminal clone (`src/app/terminal/page.tsx:1`) — amber-on-black, 12-col grid, live prices/positions/risk 9-gate, orderbook L2. Polls `/api/market/price` + `/api/trading/positions` + `/api/market/orderbook/{symbol}` every 3s, fail-closed empty on no feed.
- `/architecture` — Visual 15-stage pipeline + deployment 4-surface (`src/app/architecture/page.tsx:1`) — daemon→CandleScheduler→MT5→journal→evolve, cards for Daemon/API/Dashboard/TUI-Tray. SSOT CANONICAL v8.2.0.
- Orderbook MT5 fallback — `api/routes/orderbook.py:90` Binance→CCXT→`mt5.market_book_get` for FX (`EURUSD.vxc`), 503 when all sources fail, no fake depth.
- TUI — `qna.py:539 run_tui()` Rich Live 0.5Hz polls `/health`, fallback plain loop when rich missing, `q/Ctrl+C` quit.
- Tray completeness — `qna_tray.py:101` Start/Stop daemon, Open Dashboard/Architecture/Pipeline/API/Health, Launch TUI (`qna.py tui`), icon green/red, 3s refresher.

---

> **SSOT:** `CANONICAL.md` v8.2.0 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:07:01 -->

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
