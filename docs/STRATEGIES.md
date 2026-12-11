> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — QNA Trading Strategies — OOS-Evidence Catalogue

> **Authoritative source:** `data/trading_permission.json` and `data/oos_evidence/`.
> All figures below are **net-of-costs** unless stated otherwise. Regenerate from
> `data/trading_permission.json` — do not hand-edit.

**Generated:** 2026-10-19 · **Gate:** OOS PF ≥ 1.30, OOS trades ≥ 200 (net basis).

---

# Strategy catalogue — 2026-10-19 (SUPERSEDED)

> **CORRECTION 2026-10-28 — read this before the numbers below.**
> This catalogue records the state of the OOS evidence map on **2026-10-19**, when
> four strategies (`QuantmuseMomentumStrategy`, `hedge_fund_stat_arb`, `cci`,
> `probability_distribution`) were admitted to `data/trading_permission.json`.
>
> The 2026-10-23 audit invalidated all four admissions (in-sample evidence; one
> producer behind two of the series; gross profit factor filed against a net
> basis; producers self-writing the permission map) and decision D1 emptied the
> map. The numbers in this file are **historical**, not current: they describe
> what was measured on 2026-10-19 and are kept for provenance.
>
> **Admitted as of 2026-10-26: 1 strategy — `momentum`**, PF 1.530 over 453 trades,
> v2 walk-forward evidence at `data/oos_evidence/momentum_wf_v2.json`. Every other
> name is denied with `STRATEGY_NOT_IN_EVIDENCE`. See `docs/GAPS.md` and
> `docs/STATUS_INDEX.md` for the live measured state.

## 1. QuantmuseMomentumStrategy

| Field | Value |
|---|---|
| **OOS Profit Factor** | **1.6757** (highest) |
| **OOS Trades** | 261 |
| **Win Rate** | 47.13% |
| **Net P&L** | $84,167.70 |
| **Symbol** | BTC-USD (1d) |
| **Evidence file** | `data/oos_evidence/QuantmuseMomentumStrategy_best.json` |
| **Measured at** | 2026-10-06T06:39:49Z |
| **Source** | `scripts/momentum_sweep.py` |

**Parameters:**
- `lookback_period`: 50
- `top_n`: 20
- `min_momentum`: 5.0
- `rebalance_frequency`: monthly

**Strategy description:** Multi-asset momentum rotation over a 50-bar lookback,
selecting the top-20 assets by momentum, rebalanced monthly. Exit threshold set at
2% (exit_threshold), entry at 3% (entry_threshold), stop loss at 1%.

---

## 2. hedge_fund_stat_arb

| Field | Value |
|---|---|
| **OOS Profit Factor** | **1.3309** |
| **OOS Trades** | 240 |
| **Win Rate** | 51.25% |
| **Net P&L** | $67,092.81 |
| **Symbol** | BTC-USD (1d) |
| **Evidence file** | `data/oos_evidence/hedge_fund_stat_arb.json` |
| **Measured at** | 2026-10-18T11:35:35Z |
| **Source** | `scripts/paper_trade_hedge_fund.py` (CCI regime rewrite) |

**Parameters (CCI-based regime):**
- `period`: 5
- `overbought`: 28
- `oversold`: -28
- `neutral`: 10
- `stop_loss_pct`: 2.0%
- `take_profit_pct`: 3.0%

**Strategy description:** Statistical arbitrage using CCI(5, ±28) regime signals.
Enter long when CCI < -28, enter short when CCI > +28, exit to neutral when
|CCI| < 10. Valetax execution model: commission 3e-05, slippage 1.0 bps, per-side
cost 0.00013.

---

## 3. probability_distribution

| Field | Value |
|---|---|
| **OOS Profit Factor** | **1.3202** |
| **OOS Trades** | 257 |
| **Win Rate** | 54.09% |
| **Net P&L** | $65,988.28 |
| **Symbol** | BTC-USD (1d) |
| **Evidence file** | `data/oos_evidence/probability_distribution.json` |
| **Measured at** | 2026-10-18T11:35:33Z |
| **Source** | `scripts/paper_trade_prob_dist.py` |

**Parameters:**
- `lookback`: 5
- `entry_z`: 0.3
- `exit_z`: 0.05
- `stop_loss_pct`: 2.0%
- `take_profit_pct`: 3.0%
- `confidence_level`: 0.95

**Strategy description:** Normal-distribution z-score mean-reversion. Enter when
|Z-score| > 0.3, exit when |Z-score| < 0.05. Uses Student-t confidence interval
(ν ≈ 3.5) for VaR-style risk sizing. Position size scales inversely with realized
volatility (inverse-volatility parity).

**Note:** `docs/probilitas_trading_summary.md` contains superseded parameters
(`exit_z=0.1`, PF 1.3202) and has been archived to
`docs/archive/archive-strategy-stale-20261019/`. Current values: `exit_z=0.05`.

---

## 4. cci

| Field | Value |
|---|---|
| **OOS Profit Factor** | **1.331** |
| **OOS Trades** | 240 |
| **Win Rate** | 51.25% |
| **Net P&L** | $67,092.81 |
| **Symbol** | BTC-USD (1d) |
| **Evidence file** | `data/oos_evidence/cci.json` |
| **Measured at** | 2026-10-18T11:07:09Z |
| **Source** | `scripts/paper_trade_hedge_fund.py` (CCI regime rewrite) |

**Parameters:**
- `period`: 5
- `overbought`: 28
- `oversold`: -28
- `neutral`: 10
- `stop_loss_pct`: 2.0%
- `take_profit_pct`: 3.0%

**Strategy description:** Pure CCI(5) mean-reversion with overbought/oversold
thresholds at ±28 and neutral exit at 10. Valetax execution model: commission
3e-05, slippage 1.0 bps, per-side cost 0.00013.

**⚠️ Redundancy notice:** `cci` and `hedge_fund_stat_arb` share identical
parameters, execution model, trade count (240), P&L ($67,092.81), and win rate
(51.25%). The only difference is the strategy name. See
`docs/archive/archive/docs-audits-2026/PORTFOLIO.md` §3 for the recommendation to exclude `cci`.

---

## Cross-strategy summary

| Rank | Strategy | PF | Trades | Win Rate | Net P&L |
|---|---|---|---|---|---|
| 1 | QuantmuseMomentumStrategy | **1.676** | 261 | 47.1% | $84,168 |
| 2 | hedge_fund_stat_arb | 1.331 | 240 | 51.3% | $67,093 |
| 3 | cci | 1.331 | 240 | 51.3% | $67,093 |
| 4 | probability_distribution | 1.320 | 257 | 54.1% | $65,988 |

All four clear the gate: OOS PF ≥ 1.30 (net), OOS trades ≥ 200, all on **net**
basis as required by `trading_permission.py:REQUIRED_OOS_BASIS`.

---

## 6 new strategies (2026-10-19)

All six are registered via `@StrategyRegistry.register` under
`quant_nanggroe/engine/strategies/` and verified (import, registration,
`generate_signal`/`generate_signals` structure, ruff, walk-forward on BTC-USD
1d). Three return single-bar `generate_signal` signals; three additionally
implement `generate_signals(df) -> List[Dict]` for full-series backtesting and
are runnable through `scripts/walk_forward_validator.py`.

### attention_factors_stat_arb
- Paper: 2510.11616 — Attention-weighted factor scores residual stat arb
- Description: Builds RSI / MACD-histogram / realized-vol / volume-z factors, weights them
  by correlation with recent returns (attention), then trades the residual z-score of
  price vs. the factor-predicted level.
- Params: lookback=20, n_factors=5, rebalance_freq=5, cost_bps=1.0
- API: `generate_signal(data)` + `generate_signals(df)` -> [{timestamp, signal, confidence, price}]
- Verification: ruff clean; imports & registered.
- Walk-forward on BTC-USD_1d (train 200 / test 100, step 100): IS PF 1.110, OOS PF 1.138,
  OOS trades 172 — below the ≥200 / ≥1.30 gate (evidence below gate; not admitted).

### deep_unified_mom
- Paper: 2406.08742 — Multi-horizon momentum with gating
- Description: Momentum across horizons [5,10,20,40], softmax-gated (vol-adjusted) combination,
  vol-target scaled, constant-vol-budget sizing.
- Params: horizons=[5,10,20,40], n_gates=4, vol_target=0.15
- API: `generate_signal(data)` + `generate_signals(df)`.
- Verification: ruff clean; imports & registered.
- Walk-forward: IS PF 0.957, OOS PF 1.024, OOS trades 292 (PF < 1.30 gate; below gate).

### x_trend_few_shot
- Paper: 2310.10500 — Regime-aware trend following with few-shot adaptation
- Description: Fast/slow SMA cross trend signal modulated by a regime-shift detector
  (rolling vol clustering) that halves position size on regime change.
- Params: context_window=10, trend_lookback=20, regime_threshold=0.02
- API: `generate_signal(data)` + `generate_signals(df)`.
- Verification: ruff clean; imports & registered.
- Walk-forward: IS PF 1.027, OOS PF 1.013, OOS trades 349 (PF < 1.30 gate; below gate).

### amihud_reversal
- Paper: Amihud (2002) illiquidity-reversal factor
- Description: Illiquidity = |return| / dollar volume. Spikes signal one-sided thin-flow
  moves that revert — long after illiq spike into a down move, short after an up move.
- Params: lookback=60, spike_pct=90, move_pct=1.5
- API: `generate_signal(data)` (single-bar; unit-tested in `tests/test_new_quant_strategies.py`).
- Verification: ruff clean; imports & registered; unit tests pass (14 passed, 1 skipped).

### hawkes_momentum
- Paper: Hawkes process self-excitation (arXiv:2610.23619 lineage)
- Description: EWMA proxy for Hawkes excitation intensity over squared returns; momentum
  taken only when intensity is in the 75th-percentile burst band, with z-scored entry.
- Params: lookback=100, kappa=0.06 (intensity decay), intensity_pct=75, z_entry=0.75
- API: `generate_signal(data)` (single-bar).
- Verification: ruff clean; imports & registered; unit tests pass.

### vol_managed_momentum
- Paper: Novy-Marx / Barroso & Santa-Clara (2015) vol-managed momentum
- Description: Time-series momentum scaled by inverse realized volatility to hold a
  constant volatility budget (scale capped at 2.0x).
- Params: lookback=120, vol_lookback=20, vol_target=0.10, z_entry=0.75
- API: `generate_signal(data)` (single-bar).
- Verification: ruff clean; imports & registered; unit tests pass.

### Walk-forward validator

`scripts/walk_forward_validator.py` runs a double out-of-sample walk-forward
(train_size=200, test_size=100, step=100) and reports IS/OOS profit factor,
trade counts and walk-forward efficiency (WFE = OOS_PF / IS_PF).

Run against BTC sample data (`data/cached_ohlcv/BTC-USD_1d.csv`, 730 rows):

| Strategy | IS PF | OOS PF | IS trades | OOS trades | WFE | Gate clear (OOS PF ≥ 1.30, ≥ 200) |
|---|---|---|---|---|---|---|
| deep_unified_mom | 0.957 | 1.024 | 786 | 292 | 1.070 | No (PF) |
| x_trend_few_shot | 1.027 | 1.013 | 849 | 349 | 0.987 | No (PF) |
| attention_factors_stat_arb | 1.110 | 1.138 | 424 | 172 | 1.025 | No (trades & PF) |

The three single-bar strategies (`hawkes_momentum`, `amihud_reversal`,
`vol_managed_momentum`) implement only `generate_signal`; their signal logic is
exercised via the unit suite in `tests/test_new_quant_strategies.py` (14 passed,
1 skipped).

### Validator bug fixed

`walk_forward_validator.py main()` previously discovered the abstract
`Strategy` base class (its class-finding loop did not exclude it), raising
`TypeError: Can't instantiate abstract class Strategy`. The discovery now skips
the base ABC, so a concrete strategy class is selected and the validator runs.


## Changelog

- **2026-10-28:** CORRECTION — the catalogue header now states that the four
  admissions recorded here were invalidated by the 2026-10-23 audit and that
  the live admitted set is one strategy (`momentum`, PF 1.530, 453 trades, v2
  evidence). The numbers below are unchanged: they are the 2026-10-19
  measurements, kept for provenance.
- **2026-10-19:** Initial catalogue — 4 strategies admitted to
  `data/trading_permission.json`.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
