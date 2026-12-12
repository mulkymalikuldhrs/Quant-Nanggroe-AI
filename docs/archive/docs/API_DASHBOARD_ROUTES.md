# Dashboard Local API Routes
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


90+ same-origin routes under `dashboard/src/app/api/`. Browser calls same-origin (`NEXT_PUBLIC_API_URL=""`);
auth key injected server-side by `dashboard/src/proxy.ts:12-21`. Empty `NEXT_PUBLIC_API_URL` required —
absolute backend URL bypasses proxy and causes browser 401s.

---

## 1. `candle-monitor/route.ts`

**File:** `dashboard/src/app/api/candle-monitor/route.ts:43`

**Purpose:** Read local `data/candle_scheduler_state.json` (written by CandleScheduler daemon),
return paged candle-close events + aggregated per-TF / per-symbol performance. Fully local —
no backend fetch. Returns empty shape when file missing/unparseable (`route.ts:66-68`).

**Query params** (`route.ts:44-48`):

| Param | Default | Notes |
|---|---|---|
| `page` | `1` | 1-indexed |
| `limit` | `50` | Clamped `Math.min(..., 200)` |
| `symbol` | `""` | Exact match filter `e.symbol === filterSymbol` |
| `timeframe` | `""` | Exact match filter `e.timeframe === filterTf` |

**Response shape** (`route.ts:124-137`):

```json
{
  "status": {
    "running": "boolean",
    "symbols": "string[]",
    "timeframes": "string[]",
    "total_events": "number",
    "last_event": "string | null",
    "uptime_seconds": "number"
  },
  "events": [
    {
      "symbol": "string",
      "timeframe": "string",
      "timestamp": "string",
      "signal": "string (buy/sell/hold)",
      "confidence": "number",
      "traded": "boolean",
      "notified": "boolean",
      "error": "string | null",
      "duration_ms": "number"
    }
  ],
  "tf_performance": {
    "<TF>": {
      "total": "number", "traded": "number", "avg_confidence": "number",
      "signals": { "buy": "number", "sell": "number", "hold": "number" }
    }
  },
  "symbol_performance": {
    "<SYM>": {
      "total": "number", "traded": "number",
      "signals": { "buy": "number", "sell": "number", "hold": "number" },
      "avg_confidence": "number"
    }
  },
  "pagination": { "page": "number", "limit": "number", "total": "number", "pages": "number" }
}
```

---

## 2. `trade-history/route.ts`

**File:** `dashboard/src/app/api/trade-history/route.ts:8`

**Purpose:** Thin proxy to backend `GET {API_BASE}/api/trading/history?<querystring>`.
Forwards all query params verbatim (`route.ts:9-10`). Server-side `Authorization: ApiKey` header
(`route.ts:13`). Never returns non-200 — catch returns `status: 200` with empty envelope (`route.ts:20-23`).

**Backend base** (`route.ts:5`): `QNA_API_URL || NEXT_PUBLIC_API_URL || "http://localhost:8000"`.

**Query params:** Passthrough — whatever backend accepts (`symbol`, `date_from`, `date_to`,
`strategy`, `limit`; see `api-client.ts:266-277` for client-side builder).

**Response shape:** Backend body verbatim (status forwarded). Error envelope:

```json
{
  "events": [],
  "stats": null,
  "pagination": { "page": 1, "limit": 50, "total": 0, "pages": 0 },
  "error": "<String(e)>"
}
```

---

## 3. `notifications/route.ts`

**File:** `dashboard/src/app/api/notifications/route.ts:29`

**Purpose:** Read local `data/notifications.json`, return all notifications + computed stats.
Fully local — no backend fetch. Returns empty envelope when file missing/unparseable
(`route.ts:31-35`, `route.ts:40-42`).

**Query params:** None (signature `_request` unused, `route.ts:29`).

**Response shape** (`route.ts:58`):

```json
{
  "notifications": [
    {
      "id": "string",
      "type": "\"trade\" | \"signal\" | \"alert\" | \"system\"",
      "symbol": "string?",
      "timeframe": "string?",
      "message": "string",
      "signal": "string?",
      "confidence": "number?",
      "traded": "boolean?",
      "timestamp": "string"
    }
  ],
  "stats": {
    "total": "number",
    "trades": "number",
    "signals": "number",
    "alerts": "number",
    "system": "number",
    "last_hour": "number",
    "last_24h": "number"
  }
}
```

---

## 4. `auth/token/route.ts`

**File:** `dashboard/src/app/api/auth/token/route.ts:1-25`

**Purpose:** Backend JWT issuer proxy for WS. Proxies `POST {BACKEND}/api/auth/token` with server-side `ApiKey` (`route.ts:9-14`); backend issues short-lived JWT per `quant_nanggroe/api/routes/auth.py:24-38`. WS `?token=` requires JWT — raw ApiKey gets 4001 loop. `GET` + `POST` both serve `issue()` (`route.ts:19-25`).

**Response shape** (`auth.py:18-21`):

```json
{ "token": "string", "expires_at": "number" }
```

---

## 5. Strategies performance (batch + per-name)

**Files:** `quant_nanggroe/api/routes/strategies.py:280-281` batch, `:309` per-strategy

**Purpose:** One call not N. Batch returns all WF in one call; missing entries map to `null` (`strategies.py:294-295`). Per-name 404 JSON when unknown / no WF entry (`strategies.py:313-321`).

**Shapes** (`strategies.py:298-305`, `:323-329`):

```json
// GET /api/strategies/performance
{ "<strategy>": { "winRate": "number", "sharpe": "number", "totalPnl": "number", "trades": "number", "period": "walk-forward", "name": "string" } | null }
// GET /api/strategies/{name}/performance
{ "winRate": "number", "sharpe": "number", "totalPnl": "number", "trades": "number", "period": "walk-forward", "name": "string" }
```

---

## Session fixes 2026-09-07

- **Auth/WS:** `dashboard/src/app/api/auth/token/route.ts:3-4,8-14` proxies backend JWT issuer. Raw ApiKey in `?token=` gets WS 4001 disconnect loop. WS requires JWT per `dashboard/src/lib/websocket.ts:63-64,86-104`; 4001/4003 no-retry per `:196-198`. Key injected server-side by `dashboard/src/proxy.ts:12-21`.
- **Shape unwraps** at `dashboard/src/lib/api-client.ts` boundary: tools `{tools}` `:402-406`; council `{sessions}` `:811-814`; memory `{results}` `:343-349`; walk-forward `{results}` `:240-244`; SMT `{pairs}` map `:862-876`; thesis guard `:878-887`; biases `{asset_biases}` `:889-905`; pipeline phases `:919-935`; COT flat → `{instruments}` `:852-858`; weather `:907-918`; registry sparse fields `:827-839`.
- **Batch perf:** `GET /api/strategies/performance` in `quant_nanggroe/api/routes/strategies.py:280-306` returns all WF in one call; kills 180-row x 1-req storm that tripped limiter (see `:284-285`). Per-name still at `:309`.
- **Rate limiter 60→180/min:** `quant_nanggroe/api/app.py:303-305`.
- **MT5:** suffix probe in `quant_nanggroe/exchange/mt5_broker.py:826-839` (bare → `.vxc`/`.vx`/`.m`, first hit wins); no-creds terminal-attach in `connect()` `:243-250`.
- **Launcher:** `launch.bat:45-47,62-76` uses detached `start ... /min` for `:api`/`:dashboard`; old `/B` died with parent.
- **Env rule:** `NEXT_PUBLIC_API_URL` must be empty (same-origin; absolute backend URL bypasses proxy → browser 401s). Client uses `""` per `dashboard/src/lib/api-client.ts:1`; base fallback at `dashboard/src/app/api/auth/token/route.ts:5`.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
