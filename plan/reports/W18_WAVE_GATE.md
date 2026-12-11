# W18 Wave Gate (G18) — Evidence

Date: 2026-11-28
Branch: `reconstruct_rust`
Python: `.venv/Scripts/python.exe`
Capital status: **NO-GO** (unchanged). No strategy admitted. No order sent.

## Gate command (as recorded in `plan/qna_plan.json` → W18 gate)

```powershell
.venv\Scripts\python.exe -m pytest tests/test_dhaher_lookahead.py tests/test_gene_loader_sandbox.py tests/test_cot_guard_on_both_entry_points.py tests/test_required_indicators.py tests/test_ml_label_alignment.py tests/test_strategy_class_uniqueness.py tests/test_trading_adapter_lifecycle.py tests/test_rest_client_order_gating.py -q
```

## Observed output

```
C:\qna_main\.venv\Lib\site-packages\pytest_asyncio\plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope to "function" scope. Valid fixture loop scopes are: "function", "class", "module", "package", "session".
  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))
........................................................                 [100%]
56 passed in 7.36s
```

Exit status: pass (pytest exit 0; all files collected, no failures, no errors).

## Per-task mapping

| Task | Test file | Negative control |
|---|---|---|
| T18.1 | `tests/test_dhaher_lookahead.py` (4) | lookahead assertions fail on the pre-fix loop |
| T18.2 / T20.1 | `tests/test_gene_loader_sandbox.py` (9) | `::test_malicious_gene_excluded` |
| T18.3 | `tests/test_cot_guard_on_both_entry_points.py` (10) | `::test_an_aborted_cycle_does_not_run_the_guard` |
| T18.4 | `tests/test_required_indicators.py` (8) | missing-indicator signals are blocked HOLD with `confidence=0.0` |
| T18.5 | `tests/test_ml_label_alignment.py` (3) | misaligned frame raises instead of silently truncating |
| T18.6 | `tests/test_required_indicators.py::test_smc_params_used`, `::test_smc_ob_lookback_changes_detection` | parameter change alters detection |
| T18.7 | `tests/test_strategy_class_uniqueness.py` (3) | duplicate class name is rejected |
| T18.8 | `tests/test_trading_adapter_lifecycle.py` (7) | `::test_killed_strategy_not_loaded`, `::test_missing_lifecycle_manager_denies_loading` |
| T18.9 | `tests/test_trading_adapter_lifecycle.py` (7) | `::test_killed_strategy_not_instantiated`, `::test_active_strategy_votes_and_dict_slice_works` |
| T18.10 | `tests/test_rest_client_order_gating.py` (12) | `::test_empty_permission_map_denies_before_network` |

## Negative control, run individually

```
$ .venv/Scripts/python.exe -m pytest "tests/test_gene_loader_sandbox.py::test_malicious_gene_excluded" -q -p no:cacheprovider --basetemp="$TEMP/pt_nc18"
1 passed in 2.22s
```

## No-regression check for the T18.4 `__init_subclass__` indicator guard

```
$ .venv/Scripts/python.exe -m pytest tests/test_signal_generation.py -q -p no:cacheprovider --basetemp="$TEMP/pt_sg18"
21 passed in 5.69s
```

## Scope statement

A gate pass is evidence that the ten listed defect families are covered by
tests that fail on the described defects. It is **not** an end-to-end trading
readiness claim, a profitability claim, or permission to trade. Evidence per
task: `plan/reports/W18_T18.1_EVIDENCE.md`,
`plan/reports/W18_T18.2_EVIDENCE.md`,
`plan/reports/W18_T18.3-T18.7_EVIDENCE.md`,
`plan/reports/W18_T18.8-T18.10_EVIDENCE.md`.

Known limitation recorded in the T18.10 report: the seven convenience REST
clients cannot execute an order at all (their `_request(json_body=...)` call
signature is not implemented by `BaseRestClient._request`, and their per-venue
`_sign_request` is dead code). They are fail-closed on the authorization side
and non-functional on the transport side.
