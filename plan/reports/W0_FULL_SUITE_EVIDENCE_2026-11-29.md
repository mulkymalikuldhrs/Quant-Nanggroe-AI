# W0 gate — full-suite re-run evidence — 2026-11-29

## Command
```
QNAI_JWT_SECRET="test-secret-strong-enough-for-ci-32-chars-minimum" .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp="$TEMP/pt_full3"
```

## Result (captured from run output)
**3059 passed, 9 skipped, 90 warnings, 3 subtests passed in 331.28s (0:05:31)** — 0 failed.

## Suite changes made to reach green (this session, both behavior-preserving)
1. `quant_nanggroe/tests/test_money_path_gating.py` — `exchange/clients/base_rest_client.py` added to `DELEGATING`. Reason: `BaseRestClient.place_order` is the template that calls `_authorize_order` (the fail-closed permission gate) before the subclass's `_place_order`; the gate lives in this file and cannot be skipped by callers (only order entry point). Discovered by the AST perimeter guard on the 2026-11-29 full run (first failure: "unclassified order path").
2. `tests/test_new_quant_strategies.py::test_amihud_missing_volume_holds` — expectation updated from the strategy's internal "Missing close/volume columns" hold to the base-class fail-closed guard's actual output: `"blocked: missing required indicators ['volume']"` + `indicators.rejected is True`. The `__init_subclass__` guard fires before the strategy body; the old assertion pinned a string that is now unreachable. Negative-control value (rejected=True) is now asserted explicitly.

## Gate results same session (exit 0 each)
- `scripts/quality_gate.py` → PASS
- `scripts/check_imports.py` → clean
- `scripts/order_send_gate.py` → PASS
- `scripts/verify_truth.py --check` → TRUTH.md up to date
- `plan/plan_lint.py` → RESULT: PASS (0 errors, 5 warnings: T19.1–T19.5 not mapped to readiness domains — pre-existing)

## Disposition
W0 gate satisfied by fresh full-suite run + gates. Prior "2053 passed" baseline is superseded (suite has grown to 3059 tests).
