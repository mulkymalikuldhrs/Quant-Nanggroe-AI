# TRACE_SIGNAL — autonomous pipeline hop-by-hop
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Chain (join key = ticket)
1. `autonomous.py:792 run` df→PipelineResult, fail-closed per-step.
2. `:1926 _fetch_data` MT5 `get_rates :1964`; EM+fail→None `:2002`.
3. `:2038 _validate_ohlcv` NaN/inf/drop, <50 bars→None. `:2089 _reject_stale` age>4×TF→None.
4. `:860 trailing_stop.update` exc→debug skip. `:888 regime` exc→legacy→unknown.
5. `:922 AIHF / :943 HF override` conf<0.6 + override lebih tinggi → swap; exc→skip.
6. `:1481 _generate_signal`→`:1501 ensemble` 0.30; evaluator gate `:1488/:1590` exc→pass (fail-open ✗); CPCV `:1556` None→keep-all.
7. `:1016 EnsembleVoter` consensus>0.6 swap; exc→skip sinyal lama.
8. `:1040 convene_council` bila conf<DEBATE_THRESHOLD; exc→skip.
9. `:1060 committee_debate` portfolio dari rm_state else equity=0 → RiskOfficer VETO (fail-closed ✓); risk_vetoed→failed; buy/sell perlu consensus>0.1 else dissent-margin hold.
10. `vote_chamber.py:109 convene` quorum 3; threshold 0.10; crash risk→vetoed hold ✓.
11. `agents.py:251 RiskOfficer` daily≥1% / DD≥3% / pos≥5 / lot>1.0 → VETOED; equity≤0 → VETOED ✓.
12. `:1149 context_gate` vetoed→blocked; crash→CALENDAR_UNKNOWN veto ✓ (tapi 1-2 fail balikan neutral ✗).
13. `:1267 FinalDecider` exc→sinyal lama survive (lemah, bukan veto).
14. `:1833 _check_risk` EM/risk/kill hilang→False; kill→False; exc→False; conf<0.08→False; hold→False.
15. `:2235 _make_decision` hold→no order; lot/SLTP/poll helpers; rejected→stop (no fake Telegram ✓).
16. `journal_sync.py:95` record context; `:116` link ticket tol 0.001.
17. `strategy_evaluator.py:147` record_signal (ticket falsy→SKIP ✗); `:164` outcome UPDATE else INSERT orphan.
18. `run_batch:2511 sync_mt5_deals` group position_id; join symbol+|Δ|<0.002; `:1773 _settle_from_journal` pending≤7d else drop diam.
19. `run_batch:2550` NEGATIVE_EDGE+n≥20→KILLED; `:2588 review_all` disable; keduanya try/except debug (silent ✗).

## Breaks
- S1 ticket join rapuh: hash(order_id) fallback, poll fail→0 skip record, tol 0.001 vs 0.002, "unknown"→"ensemble" fold → strategi nyata tak capai MIN_TRADES=5.
- S2 evaluator gate fail-open + CPCV None→keep-all.
- S3 settlement pending busuk → lifecycle/evolve kelaparan saat journal absen.
- S4 skips pertahankan sinyal basi (1029/1056/1116).
- S5 threshold bertumpuk tak sepakat (0.10 vs 0.30 vs 0.08).

## Verify
Temp-DB roundtrip `test_closer_ledger.py` 4/4. Live join perlu trace daemon.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
