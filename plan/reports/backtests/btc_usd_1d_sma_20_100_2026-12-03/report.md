# BTC-USD 1d baseline — SMA 20/100

Status: **exploratory baseline, not evidence of alpha, not admissible**.
Capital remains **NO-GO**.

## Identity

- Generated (UTC): `2026-12-03T10:14:41+00:00`
- Branch / HEAD: `reconstruct_rust` / `dcc7f60ba430a53abc6c87a54ed1e475142f92e0`
- Working tree dirty: `True`
- Data: `data/cached_ohlcv/BTC-USD_1d.tradeable.csv`
- SHA-256: `999d7b2bfb6a7e7acd43f53fdf26d11d21995d706b0057fd69d1154ef3206d00`
- Rows / span: `730` / `2024-11-25` .. `2026-11-24`
- Python: `3.11.15`; pandas `3.1.1`

**Provenance limit:** the cache file carries no embedded upstream
source record. The authenticity baseline was calibrated against genuine
Yahoo BTC-USD daily bars, and this file passes that structural audit,
but the lineage itself is unverified. This run is therefore internal
research evidence only and may not be used for admission.

## Data authenticity

- Verdict: **CLEAN** (daily_or_longer/continuous_247, rho=0.004697575286589294)
- Skipped checks: `none`
- Failures: `0`

## Specification (single trial)

- Strategy: long while SMA(20) > SMA(100), else flat
- Execution: next-bar target weight via `BacktestEngine`
- Costs: commission=0.001, slippage=5.0 bps
- Initial capital: 1,000,000; max positions 1; crypto calendar 365
- Splits: 60% in-sample, 20% validation, 20% out-of-sample, contiguous
- Trials: 1. No parameter sweep was run, so no multiple-testing correction applies.

## Results

| Period | Bars | Start | End | Return | CAGR | Sharpe | Max DD | PF | Trades | Win rate | Buy & hold | Excess |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| in_sample | 438 | 2024-11-25 | 2026-02-05 | 0.0117 | 0.0097 | 0.4253 | -0.0211 | 2.7017 | 4 | 0.2500 | -0.3265 | 0.3382 |
| validation | 146 | 2026-02-06 | 2026-07-01 | -0.0191 | -0.0470 | -2.5394 | -0.0273 | 0.0000 | 2 | 0.0000 | -0.1496 | 0.1305 |
| out_of_sample | 146 | 2026-07-02 | 2026-11-24 | -0.0141 | -0.0349 | -1.2407 | -0.0233 | 0.0000 | 2 | 0.0000 | -0.0343 | 0.0201 |

## Leakage negative control

- Probes: `[0, 66, 133, 199, 265, 331, 398, 464, 530, 596, 663, 729]`
- Causal signal mismatches: `0`
- Injected next-bar signal mismatches: `3`
- Verdict: **PASS**

The check recomputes each target with only bars up to that decision and
compares it with the full-series target. A next-bar peeking signal failed
the check, proving the detector is not blind. The causal signal passed.

## Verdict

The configuration loses money out-of-sample in absolute terms. Its
positive excess versus buy-and-hold only reflects carrying less
exposure during a falling market; it is not alpha. It is rejected for
admission. No parameter was tuned after seeing OOS.
The next experiment must be a separately pre-registered hypothesis; this
report must not be cited as support for trend-following or for promotion.

## Reproduce

```powershell
env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/backtest_baseline.py --out plan/reports/backtests/btc_usd_1d_sma_20_100_2026-12-03
```
