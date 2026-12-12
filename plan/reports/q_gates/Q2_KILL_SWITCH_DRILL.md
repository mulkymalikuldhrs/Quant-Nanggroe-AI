# Q2_KILL_SWITCH_DRILL.md — Activation, Refusal, and Reset Drill

Generated: 2026-11-25

## Scope

This is a **controlled test-environment drill**, not a live-account drill. Every
test constructs a temporary kill-switch state file; the real
`data/kill_switch_state.json` was not created, changed, or cleared. The root
`conftest.py` points the whole session at a `tmp_path_factory` file.

## Levels and expected behaviour

| Level | Meaning | New risk | Holding | Reset |
|-------|---------|----------|---------|-------|
| 1 | daily loss limit | refused | allowed | confirmation; auto-expires next UTC day |
| 2 | drawdown/weekly | refused | allowed | explicit human review |
| 3 | systemic | refused | **refused** | explicit approval; a confirmation string alone cannot clear it |

## Evidence

`tests/test_kill_switch_*.py` — **121 tests collected**, all passing within the
170-test Q2 run.

| Property | Test |
|----------|------|
| Fresh level-1 blocks trading | `test_a_fresh_level_1_halt_blocks_trading` |
| Stale level-1 expires; level-2 does not | `test_a_stale_level_1_expires_but_level_2_does_not` |
| Every halt level blocks trading | `test_every_halt_level_blocks_trading` |
| Close still permitted while halted | `test_a_close_is_still_permitted_while_halted` |
| Cross-process activation visibility | `test_a_running_process_sees_a_halt_activated_after_it_started` |
| Reset propagates across processes | `test_a_reset_in_one_process_reaches_the_others` |
| Confirmation string cannot clear level 3 | `test_the_confirmation_string_alone_does_not_clear_a_level_3` |
| API failure cannot return 200 | `test_failed_activation_raises_instead_of_returning_200`; `test_failed_reset_raises_instead_of_returning_200` |
| Private switch cannot ignore a live halt | `test_private_kill_switch_would_ignore_a_live_halt` |
| Flatten uses broker trade day, not a clock | `test_the_boundary_comes_from_the_broker_not_a_clock` |
| Repeated session runs do not double-close | `test_repeated_runs_in_one_session_do_not_reclose_or_re_report` |

## Defect found and corrected in test code

`tests/test_order_send_routing.py` hard-coded `activated_at = 2026-11-24`. On
2026-11-25 a level-1 halt is correctly treated as stale and auto-expires, so the
test received `TRADING_PERMISSION_DENIED` instead of `KILL_SWITCH_ACTIVE`. The
fixture now uses the current UTC time. The production expiry rule was not
changed; the test was asserting yesterday's halt.

## Residual risks

1. The drill proves behaviour with temporary files, not with a live terminal or
   a real broker disconnect.
2. `KillSwitch` auto-expiry for level 1 is day-scoped; an operator must know
   that a daily halt clears at UTC midnight unless re-armed.
3. Level-3 reset requires approval, but the approval mechanism itself is a
   human process, not cryptographically enforced by this test suite.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python -m pytest tests/test_kill_switch_*.py -q` (121 tests, part of the 170-test Q2 run)
- Result: PASS
