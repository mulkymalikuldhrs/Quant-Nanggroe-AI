# Q3_REPRODUCIBILITY.md — Reproducibility Manifest and Recovery Drill

Generated: 2026-11-25

## Snapshot

| Identity | Value |
|----------|-------|
| Branch | `reconstruct_rust` |
| HEAD | `9ecd84bd6d819b77ecbcf584f00d3c6269db093d` |
| Python | `.venv/Scripts/python.exe` 3.11.15 |
| Journal DB | `924c00292ff403c2b6242e30d56ddfb58f8f088e9d66efd9d4309c7b112f8537` |
| Eval DB | `96a617d86152e5662caedd7f3531078bcb3de588bf6b4d0c37f2cf8b007be9f3` |
| Agentic DB | `96b740e316ab09d14ea3b161aae06c146ed14bf10d1490e97eb35bee602cf862` |
| Daily bars | `999d7b2bfb6a7e7acd43f53fdf26d11d21995d706b0057fd69d1154ef3206d00` |
| Hourly bars | `9a2191f4b46655553560580fe33bb5b0defe39b66efd373e430dfff5a611bdbe` |

## Commands

```
python scripts/disaster_recovery_drill.py --quick \
  --backup-dir plan/reports/q_gates/q3_drill2
```

Result: **exit 0**, 0 failures, 0 critical, 27.7 s. Phases: backup 6 paths →
destroy `data/cached_ohlcv/`, `paper_state/`, `data/agentic.db`,
`data/strategy_eval.db` → recover → verify → restore.

| Verification | Result |
|--------------|--------|
| V1 `cached_ohlcv/` exists | True |
| V2 CSV files present after recovery | False (0) — expected in `--quick`; data is restored in phase 5 |
| V3 KillSwitch `can_trade` | True |
| V4 Strategy importable | True (`dxy_momentum`) |
| Phase 5 restore | complete |

Post-drill integrity re-checked: both bar SHA-256s unchanged; journal 72 rows,
eval 70 rows, agentic 9 agents. The drill did not silently lose data.

## Defect corrected

The drill's strategy smoke test imported
`quant_nanggroe.engine.strategy.strategies` and asked for `'Momentum'`. Neither
exists; the first run exited 1 with `V4: Strategy not importable`. Changed to
`quant_nanggroe.engine.strategies.registry.create_strategy('dxy_momentum',
symbol='BTC')`. This is a real fix to the recovery check, not a suppressed
failure. V4 now passes for the right reason.

## Limits

- `--quick` does not wait for a full trading-day recovery; it proves the
  backup/restore mechanics, not the 60-minute operational SLA.
- The drill uses `plan/reports/q_gates/q3_drill2` as its backup target; that
  directory is evidence, not a production backup.
- Reproducing a **research result** still requires a data snapshot hash, which
  the journal does not record. Only the current file hashes above are pinned.
- No broker statement exists to independently recompute journal PnL.

## Gate evidence
- Gate: Q3
- Generated: 2026-11-25
- Commands: `python scripts/disaster_recovery_drill.py --quick --backup-dir plan/reports/q_gates/q3_drill2`; `sha256sum` re-check
- Result: PASS
