# TRACE_EXEC — guard pipeline → submit → fill
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Chain (`execution/manager.py`)
1. Broker truth positions `:283` suffix-proof `base_name :288`; query-fail→BLOCK `:345`.
2. Kill switch `:348` auto-activate + block + audit KILL_SWITCH_BLOCKED; wire `set_kill_switch_active(True)` ✓.
3. RiskManager verdict `:415` VETOED→block + audit RISK_VETOED.
4. Guards `:589` cooldown 60s / maxpos fail-closed / whitelist / governance (daily/weekly/DD/kill live-fed `:242`).
5. Submit `:464` broker.submit_order → track.
6. Fill gate `:473` non-FILLED→None (no phantom Fill, no fake Telegram ✓).
7. Slippage `:519` `fill.slippage_bps` tercatat.
8. Builder `:205` REAL-ONLY raise tanpa MT5 (tanpa fallback paper ✓).
9. MT5 connector `mt5_broker.py:66-95,250-278` raise-on-fail; filling bitmask `:181-202`; `.vxc` suffix (bare=trade_mode 4).

## Breaks
- E1 RiskManager sizing = single truth (veto_guard per-trade dihapus ✓).
- E2 MT5 C-API tak thread-safe — copy_rates hanya thread pemanggil initialize.
- E3 `get_rates` numpy structured — jangan `list()` (hancurkan dtype); `np.asarray`.

## Verify
252 passed risk+factory+tools+personas. Live submit perlu terminal MT5.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
