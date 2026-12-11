# Demo Go-Live Runbook — MT5X demo account 113901763 (2026-12-01)

Scope: **demo-only trading**. The live-capital gate in `CANONICAL.md` §2
remains SHUT; nothing in this runbook authorizes live money.

## What changed today

`quant_nanggroe/engine/execution/order_gateway.py` — `_gate_admission` now
takes the terminal-reported `account_type` and waives the PAPER/LIVE ledger
requirement only when BOTH hold:

1. `account_type is AccountType.DEMO` — positively identified from the MT5
   terminal's `trade_mode=0` (UNKNOWN is live-equivalent, never relaxed);
2. the strategy is listed in `QNA_DEMO_STRATEGIES` — the same operator
   authorization list the OOS edge gate uses.

Every other gate still runs on demo orders: kill switch, session gate,
risk limits (MAX_RISK_PER_TRADE, size caps), account policy deny list.

## Operator steps (human actions only)

1. **Set the authorization list** — agent must NOT do this; it is an
   operator authorization action:

   ```
   set QNA_DEMO_STRATEGIES=<comma-separated strategy names>
   ```

   Read fresh on every order; empty/unset = deny everything (default).
   Example: `set QNA_DEMO_STRATEGIES=ensemble`

2. **Verify the terminal session is the demo account** before the first
   order — `MT5XBroker._live_identity()` re-reads `account.info` per order
   and refuses on identity mismatch, but the first sanity check is cheaper:

   ```powershell
   .venv\Scripts\python.exe scripts\broker_diagnostic.py
   ```

   Expect login `113901763`, server `MetaQuotes-Demo`, `trade_mode: demo`.

3. **First order is observed, not assumed**: run the engine's normal demo
   flow and confirm the journal records `DEMO ADMISSION RELAXATION` in the
   log alongside the edge gate's `DEMO EDGE-GATE RELAXATION` (both log at
   WARNING level, greppable in `logs/`).

## Negative controls pinned by tests (do not weaken)

`tests/test_order_send_routing.py`:

- `test_candidate_refused_on_live_and_unknown_even_when_listed` — a listed
  CANDIDATE is refused on LIVE and UNKNOWN accounts.
- `test_demo_candidate_unlisted_or_unset_still_refuses` — unset or
  non-matching env refuses on demo.
- `test_demo_relaxation_reads_the_env_fresh_not_cached` — revoking the
  listing between orders revokes the relaxation.
- `test_paper_and_live_stages_still_trade_on_live_accounts` — PAPER/LIVE
  stages trade on LIVE accounts with no env var, as before.
- `test_the_oos_thresholds_were_not_weakened` (in
  `tests/test_mt5_demo_account_scope.py`) — PF 1.30 / 200 trades unchanged.

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\test_mt5_demo_account_scope.py tests\test_order_send_routing.py tests\test_live_order_path.py -q -p no:cacheprovider
```

## Rollback

The relaxation is contained in `_gate_admission`'s demo branch. To disable
entirely without a code change: unset `QNA_DEMO_STRATEGIES` — demo orders
then refuse with `ADMISSION_REFUSED`, live behavior unchanged.

## Exness credentials (NOT part of demo go-live)

`EXNESS_API_KEY` / `EXNESS_API_SECRET` stay in the environment / `.env`
(gitignored). The key file on the Desktop must never be committed; the
client is inert (fail-closed) when the vars are absent. Demo trading uses
the MT5X path and needs no Exness credentials.
