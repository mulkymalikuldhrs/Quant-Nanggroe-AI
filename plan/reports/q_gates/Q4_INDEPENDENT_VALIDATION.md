# Q4.5 — Independent Validation and Admission Dossier (2026-11-27)

Scope: Q4.5. This dossier decides admission for every candidate that has machine-written OOS evidence. The decision is **REJECT ALL**, and the dossier records why so that the refusal is reproducible rather than editorial.

## Gate evidence

- Gate: Q4
- Result: FAIL — admission rejected for all candidates; this dossier is not an independent reproduction (O10 reviewer absent)
- Command: `.venv/Scripts/python.exe -c "import json,pathlib; [print(json.loads(p.read_text())['admission_decision'], json.loads(p.read_text())['strategy']) for p in pathlib.Path('data/oos_evidence').glob('*.json')]"`
- Exit code: 0
- Output: GATE_FAILED amihud_reversal; GATE_FAILED hawkes_momentum; GATE_FAILED vol_managed_momentum

## Candidate dossier

| Candidate | Evidence file | Schema | PF net | PF gross | Trades | Net PnL | Win rate | Admission |
|-----------|---------------|--------|--------|----------|--------|---------|----------|-----------|
| amihud_reversal | `data/oos_evidence/amihud_reversal.json` | v1 | 1.015875 | 1.036987 | 96 | +1,633.07 | 38.54% | REJECTED |
| hawkes_momentum | `data/oos_evidence/hawkes_momentum.json` | v1 | 0.865496 | 0.882989 | 229 | -36,212.16 | 30.13% | REJECTED |
| vol_managed_momentum | `data/oos_evidence/vol_managed_momentum.json` | v1 | 1.020302 | 1.041009 | 270 | +6,071.54 | 33.70% | REJECTED |

Gate reference carried in each file: `min_oos_profit_factor=1.3`, `min_oos_trades=200`, `required_basis=net`. Data: BTC-USD 1h, 17,317 bars, `generated_utc` 2026-11-25, costs `commission_rate=3e-05`, `slippage_bps=1.0`, `per_side_cost=0.00013`.

## Rejection reasons, one per candidate

- **amihud_reversal** — PF net 1.0159 sits inside the cost band, and 96 trades is below the 200-trade floor. A 1.6% gross edge on 96 observations cannot be separated from noise.
- **hawkes_momentum** — PF net 0.8655 means the strategy loses money after and before costs; -36,212.16 over 229 trades with a 30% win rate is a losing distribution, not an unlucky one.
- **vol_managed_momentum** — clears the trade floor (270) but PF net 1.0203 is far under 1.30; the 4.1% gross edge is nearly halved by modeled costs.

## Multiple-testing and evidence-age gates

The canonical gate additionally requires DSR > 0, PBO <= 0.5, evidence age <= 90 days and schema v2. None of the three artifacts carries a `deflated_sharpe_ratio` or `pbo` field (verified by key listing), and their schema is `qna.oos_evidence.v1`. The admission gate therefore has no compliant input even before PF is considered — fail-closed by construction.

## Portfolio-level conclusion

`data/trading_permission.json` holds `{"strategies": {}}` and its sha256 is `c9262be6e8a8c11a03419b268bb78ee2769502cd87b49149b33998822817938c`. No strategy is admitted, no capital is authorized, and the capital status remains **NO-GO**. The 94-strategy walk-forward registry contains one positive Sharpe (1.2709) on 33 trades with negative PnL and in-sample/OOS sign disagreement — not a candidate.

## Decision

Admission is refused for all three candidates. New hypotheses must arrive as schema-v2 evidence with DSR/PBO computed over the full search before this dossier can be revised.
