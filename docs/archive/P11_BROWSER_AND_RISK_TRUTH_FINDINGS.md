> **ARCHIVED P11_BROWSER_AND_RISK_TRUTH_FINDINGS.md — do not act on this file at the repo root.**
>
> Round P11. The browser/risk display findings were fixed in 6e56a284; detail in docs/SESSION-SYNC-2026-10-02-MEASUREMENT-HONESTY.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `P11_BROWSER_AND_RISK_TRUTH_FINDINGS.md`.

---

# P11 BROWSER PROOF + RISK-TRUTH DIVERGENCE — 2026-09-28

Verdict: **UI UNVERIFIED** (partial browser evidence obtained), and a
**money-relevant divergence introduced by my own P1 change** is documented below.

---

## 1. Browser automation: the tool is dead, the fallback works

`browser_exec` timed out on **three** attempts today, including a control
`about:blank` that touches no QNA code at all:

```
new_tab("about:blank") -> timed out after 420.0s
```

That is decisive: the failure is in the browser driver/environment, **not** in
QNA, the dashboard, or the page under test. No UI conclusion can be drawn from
those timeouts.

**Working fallback used instead:** headless Chrome `--dump-dom`, which executes
real JavaScript and returns the post-hydration DOM.

```
C:/Program Files/Google/Chrome/Application/chrome.exe --headless --dump-dom
```

First attempt used `--virtual-time-budget=12000`, which is methodologically
wrong for this purpose: it fast-forwards timers without waiting for real
network responses. Repeated with a real wait (`--timeout=15000`). **Byte count
was identical (24,823) in both runs**, so the virtual-time result was not
merely early — the DOM genuinely does not change.

---

## 2. What the browser actually renders — honest, and non-functional

`http://localhost:3000/control`, real client-rendered DOM:

```
QNA Quant Nanggroe AI
CONTROL PANEL   read-only surface
COMMAND CENTER  loading… awaiting backend…
OPEN POSITIONS  0  no open positions
STREAM DOWN     0  waiting for events — socket not connected …
Loading health…
Market Regime   POST /ap…
```

Markers present: `Loading health` ×1, `OFFLINE` ×1. **No** `halted_no_validated_edge`,
**no** `NO_STRATEGY_VALIDATED`, **no** health payload.

**Interpretation — this is a partial pass, not a failure of honesty.**
The panel is NOT showing a fake green "LIVE" badge. It correctly reports
OFFLINE / STREAM DOWN / awaiting backend. Under Rule 4 that is the right
behaviour. But it also means **the control panel currently displays no live
data at all**, so SHIP_GATE item 3 cannot be satisfied.

**The proxy is not the problem.** Verified directly:

| Request via :3000 | Result |
|---|---|
| `/health` | 200, real backend payload |
| `/api/risk-config` | 200, real config (401 when called straight at :8000) |

So server-side auth injection and rewriting work. The failure is in the
client-side fetch/hydration path and is **not yet root-caused**.

Note: `NEXT_PUBLIC_WS_URL=ws://localhost:8000/api/ws/stream` is cross-origin
from :3000, which is the likely cause of `STREAM DOWN` and needs testing.

Also recorded: the comment in `dashboard/src/lib/api-client.ts:3` says the key
is "injected server-side by middleware (not NEXT_PUBLIC)" and refers to
`proxy.ts`. **Neither `proxy.ts` nor `middleware.ts` exists in `dashboard/`.**
The injection demonstrably works, so it happens somewhere else; the comment is
stale and misleading.

---

## 3. RISK-TRUTH DIVERGENCE — caused by my own P1 change

**The API tells the UI the daily loss limit is 1%. The engine enforces 2%.**

| Source | maxDailyLoss |
|---|---|
| Fresh engine process, `engine.risk.constants.MAX_DAILY_LOSS` | **0.02** |
| `GET /api/risk-config` (what the dashboard is told) | **0.01** |

**Mechanism.** `api/routes/risk_config.py` persists to `config/risk_config.json`
— the file I deleted in P1. Its own schema states *"missing on read =
default-fill"*. With the file gone, the route falls back to `_DEFAULTS`.

That fallback exposed something worse: **`risk_config.py` contains two
conflicting risk policies in a single file.**

```
risk_config.py:46   "maxDailyLoss": 0.02,   # 2%
risk_config.py:47   "maxWeeklyLoss": 0.05,  # 5%
risk_config.py:48   "maxDrawdown": 0.15,    # 15%

risk_config.py:75   "maxDailyLoss": 0.01,   # 1%   <- _DEFAULTS, what the API returns
risk_config.py:76   "maxDailyTrades": 5,
risk_config.py:77   "maxWeeklyLoss": 0.03,  # 3%
risk_config.py:78   "maxDrawdown": 0.10,    # 10%
```

**This is my regression and I am recording it as one.** Before P1 the override
file said 0.02, so the API and the engine agreed by coincidence. Deleting the
override removed the coincidence and revealed that the API path never read the
engine's values at all.

**Root cause: risk policy has no single source of truth.** At least four
definitions exist:

1. `config/settings.py` → 0.02 — the engine's authority
2. `engine/risk/constants.py` → derived from (1)
3. `api/routes/risk_config.py:_DEFAULTS` → 0.01
4. `api/routes/risk_config.py:46-48` → 0.02

P1 removed a fifth (the JSON override) that was masking the divergence. The
correct fix is to make the API derive its display values from the same engine
constants the engine enforces, so a UI number can never disagree with the
enforced number.

**NOT FIXED — `risk_config.py` is risk code and this is held at the live-money
risk gate.** It also changes what the UI displays about risk, which must not be
altered silently.

---

## 4. `/health` figures do not reconcile

```
total_trades 723 | wins 135 | losses 223 | unknown_attribution 167
```

135 + 223 + 167 = **525**, which is **198 short of 723**. The reported win rate
(18.67%) is therefore computed over a subset, and the endpoint does not
account for the remaining 198 rows. A dashboard tile showing "723 trades" next
to "18.67% win rate" invites the reader to assume the rate covers all 723.

Recorded for P4 (journal integrity). Not fixed.

---

## SHIP_GATE status after this pass

| # | Item | Status |
|---|---|---|
| 1 | 0 compile failures, import failures attributed | **MET** — 0 compile, 64→5 imports each attributed in ORPHAN_AND_PHANTOM_FINDINGS.md |
| 2 | Python suite green, build reproducible | **MET** — 106 passed, 3 skipped |
| 3 | Browser proof for every route and control | **NOT MET** — panel renders but shows no live data; driver itself is broken |
| 4 | Permission deny-all or OOS-backed | **MET** — deny-all |
| 5 | Journal truthful and attributable | **NOT MET** — 198 rows unaccounted, display/enforced risk diverges |
| 6 | No untracked file alters risk | **MET** — override deleted, constants asserted in agents/state.py |
| 7 | Choke point before `order_send` | **NOT MET** — no universal boundary |
| 8 | Docs describe verified reality | **PARTIAL** |
| 9 | No real-money authorisation | **MET** |

**Final verdict: NOT READY.**

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
