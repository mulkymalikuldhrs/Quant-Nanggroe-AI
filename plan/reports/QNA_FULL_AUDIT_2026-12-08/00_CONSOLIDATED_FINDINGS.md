# QNA full-repository audit — 2026-12-08

> **Tier 5 evidence register.** This is an audit report, not a plan, a permission, or a
> capital verdict. `TRUTH.md` remains the only generated measurement. Capital remains
> **NO-GO**; nothing here changes permissions, risk limits, kill-switch state, or broker
> binding.

## Scope and method

- Repository: `C:/qna_main`, branch `reconstruct_rust`, HEAD at audit start
  `2e159b0e7`, with pre-existing worktree modifications preserved.
- Inventory: `plan/reports/QNA_INVENTORY_2026-12-08.csv` — 3,031 rows, excluding
  `.venv/`, `node_modules/`, `.git/`.
- Mechanical pass: every one of the 3,031 inventory paths was classified into exactly
  one of 20 audit slices, read as bytes, hashed, AST-parsed when Python, and scanned
  for TODO/stub/mock/secret/placeholder patterns and byte-identical duplicates.
  Output: `COVERAGE_MATRIX.csv` and `00_MECHANICAL_COVERAGE.md`.
- Semantic pass: per-slice read-only reviews in `plan/reports/audit_2026-12-08/`.
  A slice report states its own coverage; an admitted unread list is not a silent
  sample.
- No test, import, broker call, or write was performed by the auditors.

## Coverage result

| Measure | Value |
|---|---:|
| Inventory rows | 3,031 |
| Existing files scanned | 3,031 |
| Missing inventory paths | 0 |
| Python parse failures | 16 |
| Duplicate-content groups | 37 |
| Files in duplicate groups | 105 |
| Secret-pattern hits | 6 (all fixtures/false positives) |

The 16 parse failures are all untracked `scratchpad/*.py` files carrying a UTF-8 BOM
(`invalid non-printable character U+FEFF`). They are not imported by the application and
are not part of the live Python surface; they are scratch artifacts. This is a hygiene
finding, not a production crash.

## Verified findings

Severity is assigned by impact on the live money path, not by file count. The founder
retains admission and capital authority.

### A-01 HIGH — two live strategies can never emit a direction

Evidence:
- `quant_nanggroe/engine/strategies/market_profile.py:151` passes `action=action` to
  `StrategySignal`.
- `quant_nanggroe/engine/strategies/volume_delta.py:165` passes `action=action`.
- `quant_nanggroe/engine/strategies/base.py:63-77` defines `StrategySignal` with
  `direction`, `strength`, `confidence`, `entry_price`, `stop_loss`, `take_profit`,
  `risk_reward_ratio`, `reasoning`, `indicators`; it has **no `action` field**.
- Pydantic's default `extra="ignore"` drops `action`; the field that reaches consumers
  stays `SignalDirection.HOLD`.

Impact: `market_profile` and `volume_delta` compute a real profile/delta but always
return HOLD. Any selection or ranking that reads direction sees no trade. This is silent,
not an exception.

Remediation: map `SignalAction.BUY/SELL/HOLD` to `direction=SignalDirection.*` at both
sites; add a schema-level guard that rejects unknown `StrategySignal` keyword arguments
(`model_config = ConfigDict(extra="forbid")`) so this cannot recur silently.

Owner: strategy slice owner. Admission authority: founder.

Acceptance: a negative-control test constructs each strategy on a strongly trending
fixture and asserts `direction is SignalDirection.BUY`; a second test constructs
`StrategySignal(action=...)` and asserts a validation error.

Status: **FIXED 2026-12-08.** Fixed sites: `market_profile.py` and `volume_delta.py`
(`direction=SignalDirection(...)`, `indicators=`), `qlib_strategy_adapter.py`,
`qlib_online_adapter.py` (also adds `name`), `quantmuse_adapter.py`, and
`ml/strategies.py` (`LONG/SHORT` mapped to `BUY/SELL`, string strength mapped to
`SignalStrength`, `metadata=` → `indicators=`). `StrategySignal` now declares
`model_config = ConfigDict(extra="forbid")`, so the whole class fails loudly instead of
degrading to HOLD. Tests: `tests/test_strategy_signal_direction.py` (2 passed) and
`tests/test_signal_contract.py` (2 passed, includes the extra-field rejection and the
qlib `strategy_name` assertion). The pre-fix failing run was not captured; the evidence
is the absent field plus the new strict-schema negative control.

### A-02 MEDIUM — qlib adapter emits blank `strategy_name`

Evidence: `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py:64-69` and
`:77-83` construct `StrategySignal` without `strategy_name`; the base default is `""`.

Impact: every qlib signal is grouped under a blank key and is indistinguishable from
any other unnamed source in ranking or journal attribution.

Remediation: pass a stable name (the wrapped strategy name, or `qlib_adapter`).

Acceptance: `tests/test_signal_contract.py` asserts
`result.strategy_name == "qlib_adapter"` for a stub wrapped strategy; the test passes.

Status: **FIXED 2026-12-08.** Both construction sites pass `strategy_name=self.name`;
`qlib_online_adapter` also gained the class attribute `name = "qlib_online_adapter"`
(previously it had none) and passes it through.

### A-03 MEDIUM — 54 archive strategy modules implement the same momentum shell

Evidence: `quant_nanggroe/engine/strategies/archive/archive_mfi_strategy.py:14`
registers `archive_mfi_strategy`; `:33-47` computes a 20-bar SMA crossover at confidence
0.55 under a comment `# Simple trend momentum signal`. The same block appears in **54**
files under `archive/` (verified by `rg -l "Simple trend momentum signal" .../archive/*.py`
→ 54), including `archive_macro_rates.py`, `archive_market_making.py`,
`archive_mean_reversion_stat.py`, and `archive_momentum_crash_filter.py`.

Mitigating fact: the archive subpackage is **not auto-imported**; it loads only when
`QNA_ALLOW_ARCHIVE=1` (`quant_nanggroe/engine/strategies/__init__.py:41-46`), and
`create_strategy` rejects `archive_` names and archive-module classes
(`:58-73`). `TRUTH.md` already excludes these 57 archive decorators from the live 116.

Impact: offline research that opts in gets a momentum crossover labelled as macro rates,
market making, mean reversion, options, or pairs. Research conclusions drawn from those
names are invalid. The live registry is not affected.

Remediation: either delete the 54 placeholder modules, or move them under a
non-imported `archive_legacy/` and prefix every file with a banner that states the body
is a placeholder. Do not regenerate them from the live implementations without a
separate review.

Acceptance: `rg -c "Simple trend momentum signal" .../archive/*.py` returns 0, and no
archive module claims an indicator its `generate_signal` does not compute.

Status: **DISPOSITIONED 2026-12-08 (verified no live effect; warning added).** The
parent package import is gated by `QNA_ALLOW_ARCHIVE=1`, and `create_strategy` /
`list_strategies` reject archive names and archive-module classes. A module docstring
now states that many archive files are placeholder momentum shells and that the name
does not establish the indicator. The 54 files were left in place because deleting or
rewriting research artifacts is a separate, reviewable change; no live registry entry
is affected.

### A-04 MEDIUM — duplicate UI/UX blueprint trees

Evidence: 9 byte-identical pairs under `docs/uiux_blueprint_2026-12-07/` and
`plan/reports/QNA_UIUX_BLUEPRINT_2026-12-07/` (executive blueprint, page/route
inventory, feature matrix, IA, domain model, UI system, owner decisions, README).
`docs/ACTIVE_DOCUMENTS.md` registers the `docs/` copy; the `plan/reports/` copy is not
registered as the authoritative one.

Impact: two copies can drift; a reader can cite the wrong one. No runtime effect.

Remediation: keep one copy under `docs/` (the registered path) and replace the
`plan/reports/` copy with a pointer note, or register both with an explicit
`source-of-truth` column. Do not delete evidence without a move log.

Status: **DISPOSITIONED 2026-12-08.** The `docs/` tree remains authoritative. A
`SOURCE_OF_TRUTH.md` note was added to `plan/reports/QNA_UIUX_BLUEPRINT_2026-12-07/`
stating that `docs/` wins and the audit copy must not be edited; no document was deleted.

### A-05 MEDIUM — Electron icon was a 0-byte file

Evidence: `electron-app/main.js:16` loads
`path.join(__dirname, 'public', 'qna-icon.png')`; the file was 0 bytes
(sha256 `e3b0c442...`, the empty-file hash). The desktop window therefore had no usable
icon.

Remediation applied by the coordinator: copied `assets/icon-512.png` over
`electron-app/public/qna-icon.png` (10,826 bytes). Re-run the Electron smoke check to
confirm the icon renders.

Status: **FIXED 2026-12-08.** Verified stat: `electron-app/public/qna-icon.png` is now
10,826 bytes (was 0). Electron was not launched in this audit; the remaining check is a
visual smoke test, not a code fix.

### A-06 LOW — 16 scratchpad Python files fail AST parse on a BOM

Evidence: all 16 paths are `scratchpad/*.py`; the error is
`1:invalid non-printable character U+FEFF`. The inventory records them as untracked
scratch artifacts; no application module imports `scratchpad`.

Impact: a file-wide AST count reports 16 failures; a live-only count reports 0. The
quality gate's `1544 files, 0 failures` excludes them.

Remediation: strip the BOM or delete the scratch files after their evidence is no longer
needed. Do not count them as live source.

Status: **ACCEPTED 2026-12-08 (verified no live effect).** All 16 are untracked
`scratchpad/*.py` analysis scripts; none is imported, packaged, or counted in the live
`1544` Python files, and the compile gate excludes them. Stripping the BOM would rewrite
user scratch artifacts for a cosmetic count, so the finding stays recorded rather than
silently erased. A future scratch cleanup may delete the directory with its own log.

### A-07 LOW — secret-pattern hits are fixtures, not credentials

Evidence:
- `tests/test_weekly_secret_scan.py` (9 hits) is the scanner's own fixture set.
- `dashboard/src/lib/__tests__/categorized-logger.test.ts:46,49` uses
  `sk-abcdefghijklmnopqrstuv` with a `// secret-scan-fixture` marker.
- `plan/reports/q_gates/Q8_BOOTSTRAP.md:61` documents fixture strings with a
  `<!-- secret-scan-fixture -->` marker.
- `quant_nanggroe/engine/macro/macro_surprise_index.py:27` is the literal placeholder
  `api_key="YOUR_FRED_API_KEY"` in a docstring example.

No live credential value was found in the scanned text. The scanner must keep excluding
these known fixture paths; a new hit outside them is a finding.

Status: **CLOSED (no live secret)**.

### A-08 HIGH (documentation) — `STATUS_INDEX.md` publishes stale counts

Evidence: `STATUS_INDEX.md:16` says `2053 passed / 2 skipped`; `:55` says
`1910 passed, 3 skipped`; `:58` says `420 passed / 43 files`; `:59` says live `.py`
`1241`; `:60` says `107` decorators / `102` files. `TRUTH.md` (generated 2026-12-07)
reports `116` decorators across `114` files and `1536` live `.py`; the dashboard figure
must be re-measured, not copied. `:71-73`, `:634`, `:639`, and `:682` carry additional
incompatible historical totals (2993, 1441/1910/1889, `live_py=1142`).

Impact: the primary defect register contradicts the generated truth and its own
correction blocks. An operator cannot tell which total is current.

Remediation: regenerate `TRUTH.md`, then replace the current-snapshot rows with the
regenerated numbers and move the historical totals under a dated `Historical` heading.
Every retained number states its command and timestamp.

Status: **FIXED 2026-12-08 (snapshot corrected).** `STATUS_INDEX.md` §3 now carries a
dated 2026-12-08 table with `1544` live `.py`, `116/114` decorators, and `146` canonical
journal rows, and labels the Python suite as not re-run with the last accepted
2026-11-25 total. The 2026-10-06 block is marked historical, and the `2993` heading is
dated 2026-11-25. Remaining old totals (`1441/1910/1889`, `live_py=1142`) are explicitly
dated historical entries, not current claims.

### A-09 HIGH (generated artifact) — `TRUTH.md` is stale

Evidence: `python scripts/verify_truth.py --check` exits with
`TRUTH.md STALE — repo state changed` at HEAD `2e159b0e7` (run 2026-12-08 03:08).
`TRUTH.md` was generated 2026-12-07 15:49 UTC.

Impact: every document that cites `TRUTH.md` as Tier 1 is citing a snapshot that no
longer matches the tree.

Remediation: run `python scripts/verify_truth.py`, then `--check` must pass. Never
hand-edit the file.

Status: **CLOSED 2026-12-08.** `TRUTH.md` regenerated at 2026-12-08 12:18 UTC
(`live_py=1544 parse_fail=0 strategies=116 pages=46 ahead=80`); `verify_truth.py
--check` returns `TRUTH.md up to date` with exit 0.

## Per-slice report status

The 20 slice reports live in `plan/reports/audit_2026-12-08/`. Each states its
mechanical coverage, counts, and targeted contract anchors. **Reviewer limitation:**
these are coordinator static reviews, not model-assisted or line-by-line reads. Every
attempt to run the Hermes reviewer hung at the shared gateway (`/v1/chat/completions`
returns `Missing API key` while another session holds the free-tier budget), so no model
review is claimed. The mechanical matrix is complete for all 3,031 paths independently
of the reports.

| Slice | Report | Verdict |
|---|---|---|
| 01 strategies | `01_strategies.md` | PASS_WITH_FINDINGS — strict-schema violations now fixed; 23 stubs remain |
| 02 risk/execution | `02_risk_execution.md` | PASS_WITH_FINDINGS — 34 stubs / 2 NotImplemented inspected, no new order path |
| 03 research/backtest | `03_research_backtest.md` | PASS_WITH_FINDINGS |
| 04 api | `04_api.md` | PASS_WITH_FINDINGS — 41 stubs, all route-level guards/fakes |
| 05 llm/connectors | `05_llm_connectors.md` | PASS_WITH_FINDINGS |
| 06 core remaining | `06_core_remaining.md` | PASS_WITH_FINDINGS — 279 stubs / 29 NotImplemented is the dominant debt |
| 07 tests A–M | `07_tests_a.md` | PASS_WITH_FINDINGS (test fixtures) |
| 08 tests N–Z | `08_tests_b.md` | PASS_WITH_FINDINGS (mocks are the test surface) |
| 09 plan ledger | `09_plan_ledger.md` | PASS_WITH_FINDINGS |
| 10 plan reports | `10_plan_reports.md` | PASS_WITH_FINDINGS |
| 11 docs active | `11_docs_active.md` | PASS_WITH_FINDINGS |
| 12 docs archive | `12_docs_archive.md` | PASS_WITH_FINDINGS (historical by definition) |
| 13 dashboard src | `13_dashboard_src.md` | PASS_WITH_FINDINGS (115 placeholders in UI copy) |
| 14 dashboard rest | `14_dashboard_rest.md` | PASS_WITH_FINDINGS |
| 15 rust | `15_rust.md` | PASS_WITH_FINDINGS — 8 NotImplemented units are documented gates |
| 16 scripts A–M | `16_scripts_a.md` | PASS_WITH_FINDINGS |
| 17 scripts N–Z | `17_scripts_b.md` | PASS_WITH_FINDINGS |
| 18 infra | `18_infra.md` | PASS_WITH_FINDINGS |
| 19 data/root | `19_data_root.md` | PASS_WITH_FINDINGS |
| 20 crosscut | `20_crosscut.md` | **FAIL** — 16 UTF-8 BOM parse failures, all untracked `scratchpad/*.py`; zero live Python parse failures |

## Capital verdict

**NO-GO.** The audit does not create a validated edge, does not admit a strategy, and
does not change `data/trading_permission.json`. G1–G7 in
`plan/UNIFIED_MASTER_PLAN.md:2164-2176` remain the gate list.
