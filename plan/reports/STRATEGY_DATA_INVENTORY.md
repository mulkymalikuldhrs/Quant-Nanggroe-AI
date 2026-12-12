# Strategy Data Inventory (T12.1)

Measured 2026-11-24 on `C:\qna_main`. Evidence-only: every number below comes from
`data/trading_permission.json` or a registry scan; `—` means not measured, never zero.

## Method

- Sources: `data/trading_permission.json` (admission ledger with v2 evidence),
  `quant_nanggroe/engine/strategies/registry.py` (live decorators),
  `engine/strategies/archive/` (excluded), `TRUTH.md` (counts),
  `scripts/run_wf_validation.py` (batch runner).
- Absent on disk: `data/strategy_eval.db`, `walk_forward_registry*.json`, `oos_evidence/`.
  Where a source is absent the cell is `—`.

## Inventory

| Strategy | Provider / id | Bars | Test trades | OOS PF net | OOS PF gross | Purge / embargo | Last run | v2 gate |
|---|---|---|---|---|---|---|---|---|
| momentum | engine (live) | — | 453 | 1.5301 | 1.5370 | 50 / 50 (warmup 50) | 2026-10-26T05:31:45Z | PASS |
| momentum_breakout_strategy | engine (live) | — | 453 | 1.5301 | 1.5370 | 50 / 50 (warmup 50) | 2026-10-26T05:31:45Z | PASS |
| Other 101 live strategies | — | — | 0 | — | — | — | — | FAIL (no evidence) |
| 57 archived | `archive/` | excluded | — | — | — | — | — | excluded |

## Ranking criteria (decision value)

1. **(a) Trade count ≥ 200 and ≥ 12 months of data** — the minimum for a decision.
2. **(b) PF nearest the 1.30 bar while still ≥ 200 trades** — the cheapest evidence to
   overturn.
3. **(c) Everything else** — no measured evidence; cannot be ranked.

Buckets: (a) 2, (b) 2 (same two), (c) 158 (101 live + 57 archived).

## Top-2 shortlist for T12.2

`momentum`, `momentum_breakout_strategy`.

⚠️ **Both rows are byte-identical** (same trades, PF, purge, timestamp). One evidence blob
is attached to two strategy ids. Until T12.2 re-runs them separately, treat them as **one**
admitted strategy, not two: either they are aliases of one implementation, or the second
id inherited the first's evidence file. This must be resolved before any promotion claim
counts them twice.

Re-run:

```bash
PYTHONPATH= .venv/Scripts/python.exe scripts/run_wf_validation.py
```

Promotion is a separate, deliberate step:

```bash
PYTHONPATH= .venv/Scripts/python.exe scripts/promote_strategy.py --strategy momentum
PYTHONPATH= .venv/Scripts/python.exe scripts/promote_strategy.py --strategy momentum_breakout_strategy
```

## Gaps

| Candidate | Gap | What unblocks it |
|---|---|---|
| 101 live strategies | zero journal or walk-forward evidence | run `scripts/run_wf_validation.py`, then promote per strategy |
| momentum / momentum_breakout_strategy | bar count and date span not stamped in the evidence JSON; ids not proven independent | re-run WF with per-strategy output paths and bar/date metadata |
| all | `strategy_eval.db` absent on this clone | rely on WF JSON outputs; regenerate rather than restore |

## Capitals

Capital stays **NO-GO**: 2 (possibly 1) admitted strategies with 453 trades is below the
portfolio-level evidence bar; the hard gates (PF ≥ 1.30, ≥ 200 trades, net) are evaluated
per strategy, and the fund-level score lives in `scripts/readiness_score.py`.
