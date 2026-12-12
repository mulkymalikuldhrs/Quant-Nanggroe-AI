# Audit 13 - dashboard_src

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **197** (1,993,050 bytes, 0 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **0**; NotImplemented: **0**; mock references: **5**; TODO/FIXME: **0**; placeholders: **115**; secret-pattern hits: **2**
- Byte-identical groups inside this slice: **0**

## Findings

### Secret-pattern hits (values never printed)

- `dashboard/src/lib/__tests__/categorized-logger.test.ts` — 2 hit(s); classify fixture vs live before acting.

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `dashboard/src/app/agents/page.tsx` | 275 | unknown_signal_kwarg | `action={` |
| `dashboard/src/app/assistant/page.tsx` | 334 | mock | `patch(id, { text: acc, deltaCount });` |
| `dashboard/src/app/assistant/page.tsx` | 336 | mock | `patch(id, { statusDetail: frame.detail });` |
| `dashboard/src/app/assistant/page.tsx` | 338 | mock | `patch(id, {` |
| `dashboard/src/app/assistant/page.tsx` | 353 | mock | `patch(id, {` |
| `dashboard/src/app/assistant/page.tsx` | 365 | mock | `patch(id, {` |
| `dashboard/src/app/config/files/page.tsx` | 251 | unknown_signal_kwarg | `action={` |
| `dashboard/src/app/config/page.tsx` | 685 | unknown_signal_kwarg | `<ChartCard title="API Keys" subtitle="Third-party API credentials" action={` |
| `dashboard/src/app/config/page.tsx` | 729 | unknown_signal_kwarg | `<ChartCard title="Exchange Credentials" subtitle="Connected exchanges" action={` |
| `dashboard/src/app/config/page.tsx` | 764 | unknown_signal_kwarg | `<ChartCard title="Broker Credentials" subtitle="MT4/MT5/cTrader account management — Exness, IC Markets, etc." action={` |
| `dashboard/src/app/config/page.tsx` | 862 | unknown_signal_kwarg | `<ChartCard title="LLM API Keys" subtitle="AI provider credentials" action={` |
| `dashboard/src/app/config/page.tsx` | 894 | unknown_signal_kwarg | `action={` |
| `dashboard/src/app/config/page.tsx` | 949 | unknown_signal_kwarg | `<ChartCard title="Risk Limits" subtitle="Live — entire QNA follows (per-trade, daily, weekly, drawdown) — no restart needed" action={` |
| `dashboard/src/app/config/page.tsx` | 1047 | unknown_signal_kwarg | `<ChartCard title="Per-Symbol Risk" subtitle="More configurable — overrides global (e.g., EURUSD 0.3%, XAU 0.7%, all 28) — entire QNA follows" action={` |
| `dashboard/src/app/config/page.tsx` | 1096 | unknown_signal_kwarg | `<ChartCard title="Per-Regime Risk" subtitle="More configurable — overrides global by HMM regime (trending, ranging, crisis, bullish, bearish, neutral) — entire ` |
| `dashboard/src/app/config/page.tsx` | 1153 | unknown_signal_kwarg | `<ChartCard title="Agent Model Selection" subtitle="LLM model per agent" action={` |
| `dashboard/src/app/config/page.tsx` | 1410 | unknown_signal_kwarg | `action={` |
| `dashboard/src/app/config/page.tsx` | 1560 | unknown_signal_kwarg | `action={` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
