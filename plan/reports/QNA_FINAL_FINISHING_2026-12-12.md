# QNA final-finishing pass — 2026-12-12

**Scope:** the QNA runtime (`C:/qna_main`, branch `reconstruct_rust`, HEAD `e0d8a28fc`) and its sibling Rust workspace (`C:/qna_rust`, 21 crates).
**Status legend:** `VERIFIED` = executed and observed in this session; `PARTIAL` = real work exists, acceptance not met; `BLOCKED` = needs a decision or authorization only the owner can give; `NOT SOUND AS ASKED` = the request, taken literally, would damage the system.

**Bottom line:** the Rust paper order route is real and verified end to end (HTTP → Rust runtime → risk → gateway → simulated broker → ledger, with idempotency). Capital remains **NO-GO**, no live order can be placed by this work, and a literal "convert all 1,656 tracked `.py` files to Rust" has not been done and should not be done as one pass. The repository already has a sequenced incremental port plan (R1–R5, Q7); that is the path that can reach a truthful "full Rust" claim.

---

## 1. What changed and the evidence

### 1.1 New Rust paper order route (`C:/qna_rust/app`)

- New file `app/src/units/paper.rs`: `POST /api/paper/trade` handler plus a process-scoped paper runtime.
- Wired in `app/src/units/mod.rs` (`/api/paper/trade`) and `app/Cargo.toml` (`qna-runtime`, `qna-order-gateway`, `qna-risk-engine`, `qna-strategy`, `serde`; `tower` as a dev-dependency for HTTP contract tests).
- `app/src/original.rs`: repository-root discovery now walks up from the crate and checks the sibling `qna_main` instead of assuming a fixed `../..`. This fixed a real failure: a standalone `target/debug/qna` could not start the Python original (`FileNotFoundError` / exit 1).
- Safety by construction, not configuration: `TradingMode::Paper` and `SimulatedBroker` are hard-coded. There is no field or env that selects `Live`, and the module reads no credentials.

**Verified commands and observed results (2026-12-12):**

```
cargo test --workspace
  passed=190 failed=0            # 21 crates, 49 .rs files outside target/

cargo test -p qna
  running 13 tests
  ... 13 passed; 0 failed
```

The 13 include four HTTP contract tests through the real axum router: `200 filled`, `200 duplicate`, `403` risk denial, `422` unknown side.

Live front-door run (`target/debug/qna` on `127.0.0.1:8099`, paper runtime, simulated broker):

| Request | Observed |
|---|---|
| BUY 0.4 @ 110000, stop 109900, key `live-1` | `200 {"status":"filled","confirmed_fill":true,"order_id":"OrderId(1)"}` |
| Same request replayed | `200 {"status":"duplicate","order_id":"OrderId(1)","duplicate":true}` — not resent |
| HOLD | `422 {"status":"rejected","reason":"no order: HOLD"}` |
| BUY 10 @ 110000 (oversized) | `403 {"status":"denied","reason":"risk denied: RiskLimit (projected exposure 11.0000 breached limit 0.5000)"}` |

The oversized denial is the risk engine working, not a route bug: 10 × 110,000 = 1.1M against a 100k equity and a 0.50 exposure cap.

### 1.2 Documentation

- `README.md`: measured block dated 2026-12-12 with the real HEAD; Rust badge and workspace row now say 190 passed / 21 crates / 49 `.rs`; quick start points to `C:/qna_rust` (the old `cd rust` was stale after the 2026-12-11 split); Rust coverage bullet replaced the false implication that no Rust server route exists; new "Rust paper order route" section with the live results.
- `CHANGELOG.md`: new 2026-12-12 entry recording the route, the 13 tests, the root-discovery fix, and the explicit statement that capital remains NO-GO.

### 1.3 Not changed, deliberately

- No Python production file was edited. No strategy was promoted. No live trading, capital, broker account, `.env`, or credential was touched.
- No commit, push, reset, or deletion. `git status` still shows the pre-existing dirty worktree plus the two documentation edits above; the Rust changes are uncommitted in `C:/qna_rust`.

### 1.4 Release packaging, Windows (measured 2026-12-12)

- `cargo build --release -p qna` → **Finished in 3m 56s**, artifact `target/release/qna.exe`, **1,467,904 bytes (1.5 MB)**.
- Release binary smoke on `127.0.0.1:8098` with a per-process test JWT: `/api/rust-health` → `served_by: rust`, `capital: NO-GO`, `trading_permitted: false`; `200 filled` + replay `200 duplicate` + HOLD `422` + oversized `403`, all with the same paper/simulated behavior as debug.
- The server needs roughly 30–40 s to boot (Python original init); an early smoke that hit it too soon returned `404`, which is a startup race, not a route defect. Documented in the runbook.

### 1.5 Secret-scan false negative fixed (2026-12-12)

- **Symptom:** full suite `3,650 passed / 5 failed / 13 skipped`; all five failures were in `tests/test_weekly_secret_scan.py`, with `Files scanned: 0` even in a git repo containing tracked files.
- **Cause:** `git_tracked_files()` excluded any path whose **absolute** path contained an excluded component (`target`, `__pycache__`, …). pytest's `tmp_path` lives under `C:/qna_rust/target/...`, so every candidate was skipped and the scan passed vacuously — a real false negative, not a flaky test.
- **Fix:** exclusions now apply to the path **relative to the repo root**, plus any `__pycache__` component in that relative path. A repo located under a `target` directory is scanned correctly.
- **Verified:** `tests/test_weekly_secret_scan.py` → **7 passed**. Full re-run in progress (`proc_13d96408cf57` → `logs/pytest_full2_2026-12-12.log`). No data, live, capital, or credential changes.

### 1.6 Delegation batch and independent verification (2026-12-12)

Three delegated workers finished (two hit iteration caps, so I verified and finished them):

- **F-05b audit (complete):** `plan/reports/F05B_PROVENANCE_AUDIT_2026-12-12.md` — synthetic volume is isolated from the observed cache (commit `01ef6254f` removed the old random proxy; missing volume now refuses); the observed 1h file is `CORRUPT` (7 feed-side holes, volume sparse/unknown) and the 1d file is clean but has no sidecar. Gate: 3 passed. No data re-ingested or replaced; `git status data/` clean.
- **Control-parity crate (drafted, finished and verified here):** `qna-control-parity` with kill-switch/exit-manager/permission-gate logic. I fixed 4 compile errors (moves/clones) and 4 wrong test expectations (2 exit-manager RR numbers, 2 epoch literals). `cargo test -p qna-control-parity` → **12 passed**; workspace → **212 passed, 0 failed, 1 ignored**. Still open: no fixture generator/`parity.rs`/delegated report, so Python parity is not asserted yet (unit tests only).
- **Q7.1 replay harness (built, finished and verified here):** 200-signal fixture, 136 accepted / 20 duplicate / 14 denied / 30 HOLD, ledger 136 and submits 136; `q71_replay` 9 passed + 1 ignored, `q71_http` 1 passed. I fixed a private type visibility, a missing async test runtime, and a fixture bug where all 20 duplicates cloned one early target (keys with counts 5/9 instead of 20 pairs). Ignored throughput benchmark: 20,000 orders × 5 repeats, **median 47,534 orders/s** (min 43,332), debug build, no Python baseline. Report: `C:/qna_rust/REPORT_Q71_REPLAY_2026-12-12.md`.

The post-fix full suite completed cleanly under the out-of-repo basetemp
(`--basetemp=C:/qna-pytest-final`): **3,896 passed / 13 skipped / 0 failed in
1,419.92 s**, log `results/pytest_full_2026-12-12_clean2.log`. This rerun
followed the kmeans determinism fix and the SMC vectorization, so it supersedes
the earlier run (`3,871 passed / 13 skipped / 1 failed`, log
`results/pytest_full_2026-12-12_clean.log`). The earlier single failure was
`tests/test_order_send_routing.py::test_raw_order_send_allowlist_is_exact`,
which saw transiently unparsable copies of the six audit scripts while commit
`3572f72aa` was landing during the run. A standalone rerun of that test passed
(`1 passed in 21.77s`), and `py_compile` over all six
`plan/reports/QNA_FILE_AUDIT_2026-12-07/*.py` exited 0. The failure was a
working-tree race, not a routing defect; the clean rerun confirms it.

---

## 2. The 22 requests — status map

| # | Request | Status | Evidence / what is actually true |
|---|---|---|---|
| 1 | Separate Rust folder from QNA; nothing Rust left behind | `PARTIAL` | `C:/qna_rust` is a separate repo/workspace (21 crates, own `.git`). QNA has no `rust/` tree. But `qna_reduction.pyd` and Python↔Rust bridges remain in QNA by design; "no file left to Rust" is not the same as "no Rust integration". |
| 2 | All `.md` updated | `PARTIAL` | README/CHANGELOG updated and measured. 2,707 `.md` files exist; not all were re-auditable in one pass. `docs/ACTIVE_DOCUMENTS.md` and `TRUTH.md` remain the authority. |
| 3 | All `.py` wired and readable | `PARTIAL` | 1,555 live `.py` (current `TRUTH.md`), 0 parse failures. Full suite 2026-12-12: **3,896 passed / 13 skipped / 0 failed in 1,419.92 s** (`results/pytest_full_2026-12-12_clean2.log`), run outside the repo with `--basetemp=C:/qna-pytest-final`. "Wired" remains partial: the Rust execution crates have no broker/persistence bridge into the Python order path. |
| 4 | All `.py` become Rust | `NOT SOUND AS ASKED` | A 1:1 conversion of 1,656 files is a rewrite, not a port. It would discard a 3,896-test Python runtime and its provenance without a parity/replay gate. The plan's R1–R5/Q7 sequence is the defensible interpretation. |
| 5 | Every plan item in `.md` and every remaining plan done | `PARTIAL` | Ledger `plan/qna_plan.json`: 254 tasks — 234 done, 17 blocked, 3 deferred. Blocked items are listed in §4. "Done" requires the recorded acceptance command, not optimism. |
| 6 | Everything documented | `PARTIAL` | This report, README, CHANGELOG, and the existing plan/ADR/runbook registers. A full doc-vs-code reconciliation is still open (`docs/REPO_TIDY_UP_2026-12-10.md`, `DOCS_DRIFT_TIDY_2026-12-10.md`). |
| 7 | All files/folders tidy and structured | `PARTIAL` | Repo layout is documented (`docs/REPO_LAYOUT.md`, `REPO_TIDY_UP_2026-12-10.md`) with remaining work. No mass deletion was performed; destructive cleanup needs the owner's go-ahead. |
| 8 | Every strategy backtested and walk-forwarded | `VERIFIED (existing)` | 116/116 strategies × 4 windows on 2026-12-11; 29/116 positive test Sharpe, best 0.4083 — a screen, not an edge. 0/3 meet admission thresholds. Re-running all of them again would not change the verdict. |
| 9 | Final finishing = QNA autonomous, usable continuously | `BLOCKED (owner)` | Autonomous research/ops yes; autonomous capital/promotion no by policy. Capital NO-GO is enforced in code. Continuous use requires the owner's operating decisions (account, risk, data), not more code. |
| 10 | Full pipeline: research, technical/fundamental, data, execution, self-improving, self-evaluating, journal, export | `PARTIAL` | Most stages exist (research, backtest, walk-forward, risk, execution gateway, journal, persistence). Fundamental/news and self-improvement are proposal-only; promotion is human-gated. See `plan/UNIFIED_MASTER_PLAN.md` and `docs/PIPELINE_AND_EXTENSION_CATALOGUE_2026-12-10.md`. |
| 11 | Document every change, docs, plans, ADRs, QA | `PARTIAL` | This report + CHANGELOG + README. ADRs live in `docs/adr`; QA evidence in `plan/reports/q_gates`. Not every historical change has a current ADR. |
| 12 | Changelog + fix README claims | `VERIFIED` | README claims corrected to measured values; CHANGELOG entry added. Remaining stale claims are those whose evidence is on lost `D:` volumes or is explicitly historical. |
| 13 | Tune strategies that fail RR/winrate/OOS/Sharpe | `BLOCKED (owner)` | Tuning without a data/provenance fix risks fitting noise. F-05b (BTC-USD OOS provenance, random-volume injection) is blocked by owner decision O5. No promotion without independent review. |
| 14 | Upgrade QNA overall and finalize | `PARTIAL` | Real increments this session: Rust paper route + root fix + docs. The overall upgrade is a multi-wave program (§5), not one session. |
| 15 | Redesign UI, layout, completeness, UX | `PARTIAL` | Dashboard exists (46 pages / 47 route files per README). A redesign needs a scoped brief and design review; a blanket rewrite would discard working pages. `docs/uiux_blueprint_2026-12-07` is the starting brief. |
| 16 | Load relevant skills; delegate dynamic roles/specialists | `PARTIAL` | Delegated 3 workers in parallel. I verified and finished the two that hit iteration caps: control-parity crate (12 unit tests, 4 compile + 4 test-expectation fixes) and Q7.1 replay harness (9+1 tests, HTTP 1, fixture pairing bug fixed), and reviewed the F-05b audit/report. Workspace: 212 passed / 0 failed / 1 ignored; throughput median 47,534 orders/s (20k×5, ignored). Still open: control-parity has unit tests only — no fixture generator/`parity.rs`/report — and no Python baseline for the paper path. |
| 17 | Review QNA from every side | `PARTIAL` | Fresh Rust build/test, live HTTP checks, doc/claim audit. Full multi-aspect review (security, money path, data, UX, ops) remains open; `QNA_FULL_AUDIT_2026-12-08` and `docs/GAPS.md` are the current registers. |
| 18 | Plan a standalone executable for Windows/Linux | `PARTIAL` (Windows verified) | `cargo build --release -p qna` works: `target/release/qna.exe` 1,467,904 bytes, release smoke on `:8098` passed all four paper-route cases. A fully standalone binary still requires deciding what happens to PyO3/native kernels (DLL/shared objects) or porting them; Linux build/soak is unverified. That is a packaging decision, not yet made. |
| 19 | Plan future strategy research | `PARTIAL` | Research direction exists; concrete next experiments are in §7 (provenance, PBO, Monte Carlo, regime/deflated Sharpe). No new strategy was claimed. |
| 20 | Visuals: backtest simulation, strategy charts, Monte Carlo, dashboard | `PARTIAL` | Dashboard exists; the specific Monte Carlo/visualization suite is not evidenced. Building charts on unvalidated backtests would be decorative, not evidence. |
| 21 | Prepare UI for a full-Rust, fast, light, aesthetic, self-learning QNA | `NOT SOUND AS ASKED` | "Full Rust UI" before API parity duplicates the Python contract and risks a second source of truth. Sequence: parity → UI contract → UI. Aesthetics/self-learning are not blockers to a correct order path. |
| 22 | QNA 100% finished, configurable, self-improving, autonomous, no false claims | `BLOCKED (owner)` | "100%" is not a measurable state and an autonomous system must not self-authorize capital. The honest target is: verified loops, human-gated promotion, NO-GO until evidence + owner authorization. |

---

## 3. Why "convert every `.py` to Rust" is not the right instruction

- The repository contains **1,656 tracked `.py` files**, of which 1,243 are source under `quant_nanggroe/`, `scripts/`, and `qna.py`; the rest are tests, fixtures, and tooling. Many are thin adapters, notebooks-like scripts, and generated or test-support code.
- The Python runtime has a last full green run of **3,646 passed / 13 skipped** (2026-12-11). A mechanical rewrite would not inherit those tests; it would need a parallel behavioral suite, replay fixtures, and an independent money-path review before any trust.
- The Rust workspace already has **21 crates, 49 `.rs` files, and 190 passing tests**, with parity harnesses for ATR/VIX/profile/drawdown kernels and a Rust runtime that composes the sanctioned order path. The correct move is to extend that verified surface, not to replace a working runtime wholesale.
- "Full Rust" has a testable definition in the plan: every production route and money path served by Rust, parity/replay PASS with no fallback for the covered path, independent review, and owner authorization. That is R1–R5 + Q7.1–Q7.2, not a file-count target.

---

## 4. Blocked items and the exact decision required

| Item | Why blocked | What unblocks it |
|---|---|---|
| `F-05b` BTC-USD OOS provenance / random-volume injection | Owner decision O5 (5-year + intraday data source) | Owner selects the venue/source; then re-ingest with provenance and run `tests/test_oos_provenance_gate.py` |
| `Q4.5` independent validation dossier | Independent reviewer O10 unavailable | Owner engages an independent reviewer; OMP must not self-certify |
| `R2`–`R5`, `Q7.2` execution/API/strategy ports | Master plan §31 authorized only bounded R1 units; R2–R5 need a new founder authorization, recorded Python baseline, replay fixture, independent money-path review, and the 6 GB disk gate | Owner authorizes R2–R5 (disk is now ~8.2 GB free, so that gate is met) |
| `Q8.3` backup/DR, deployment, soak, UI truth | Windows release build + paper smoke verified 2026-12-12 (§1.4); multi-hour soak withdrawn 2026-11-26; docker build/soak and Linux UNVERIFIED; `repo_hygiene_gate.py` exits 1 on the legitimate dirty worktree | Owner approves a soak window and a clean-worktree or documented-exception policy; Linux packaging decision |
| `T7.3` CI/runbook/security | `bash scripts/ci_local.sh` fails on 5,704 pre-existing mypy strict errors; git history contains real credentials (commits `3dbb5235`, `576c403e`, `1a47cdb6`, `af17ff45`) | Founder decision: mypy baseline/exclusions and secret rotation + history-scrub scope. Rotation is founder-only; history scrub is destructive and needs explicit approval |
| `Q9.1`–`Q9.3` product/legal/governance | Out of scope for a personal system; depends on Q9.1 | Owner scope decision; not a coding blocker |
| `X-R4`–`X-R6` research feasibility | Literature-dependent (RISET papers) | Owner or researcher decision to pursue; currently blocked/queued |

---

## 5. Sequenced plan to a defensible "final" (no false completion)

1. **Close the data/provenance gap (F-05b).** Owner picks O5; re-ingest with venue provenance; remove synthetic volume; run the provenance gate and the OOS evidence rebuild. *Acceptance:* provenance gate passes; sidecar/audit clean; no random volume in the observed cache.
2. **Finish R1's remaining units in Rust** (kill-switch persistence, constants, exit manager, trading permission) and expose one real app route that uses them, with replay PASS and no fallback for that route. *Acceptance:* `verify_q_gate.py Q7 --task Q7.1` exit 0 after independent review.
3. **Port execution/execution-broker (R2)** behind a recorded Python baseline and replay fixture; paper/replay parity first, live adapter last and separately authorized. *Acceptance:* replay PASS order path unique; no fallback on the covered path.
4. **API contract parity (R4):** Rust routes for the money/readiness paths, contract tests Python-vs-Rust, then progressively reduce fallback. *Acceptance:* contract test PASS; `/health` capital semantics unchanged (NO-GO until authorized).
5. **Strategies/backtest/walk-forward (R5):** port the measured cores, replay the 116-strategy suite, compare to Python baselines. *Acceptance:* full replay PASS with app lift; no strategy promoted on Rust speed alone.
6. **UI/UX redesign as a scoped brief**, not a rewrite: keep the working dashboard, define the information architecture, then implement in the existing stack until API parity; only then consider a Rust UI. *Acceptance:* usability/accessibility pass, no regression in 46 pages' contracts.
7. **Packaging:** `cargo build --release` for Windows/Linux, smoke test the binary, decide PyO3/native-kernel distribution (DLL/shared objects vs port). *Windows measured 2026-12-12:* release build 3m 56s, `qna.exe` 1,467,904 bytes, smoke on `:8098` PASS (filled/duplicate/422/403, NO-GO). Still open: clean-directory run, Linux build/soak, and the PyO3/native-kernel distribution decision. |
8. **Self-improvement loop, proposal-only:** bounded proposals with evidence, no auto-promote, no auto-risk-change. *Acceptance:* every proposal has a reproducible artifact and a named human decision.

Each wave keeps the existing ledger (`plan/qna_plan.json`) as the single record; a wave is `done` only when its acceptance command exits 0 and the evidence file exists.

---

## 6. UI and binary notes

- **UI:** the current dashboard is a Next.js operator UI (46 pages / 47 route files). The 2026-12-07 blueprint is the design brief. A full Rust UI is a later step after API parity; otherwise there are two contracts to maintain. "Fast/light/aesthetic" is achievable in the current stack with a scoped redesign; it is not a reason to break the money path.
- **Binary:** the front door is a normal Rust binary (`qna`). Release builds are straightforward. The caveat is the PyO3/native kernel layer: those are shared objects/DLLs loaded by the Python side, so a single-file binary either ships them beside the executable or ports the kernels. The plan should state which, per deployment target.

---

## 7. Research / self-improvement next experiments (not claims)

1. Re-ingest BTC-USD with venue provenance; remove random-volume injection (F-05b).
2. Measure PBO properly (`build_oos_evidence_v2.pbo_across_strategies` exists; no stored measurement) and store it with the evidence bundle.
3. Add Monte Carlo / block-bootstrap error bars and a deflated Sharpe attempt, reported as uncertainty, not as a new edge.
4. Split results by regime and by window; report the distribution, not only the best window.
5. Keep the promotion gate: independent review + evidence + owner authorization. No self-promotion, no risk-limit edits by an agent.

---

## 8. Safety boundaries respected in this pass

- No live order, no capital movement, no funded account, no broker credential read or use.
- No strategy promotion, risk-limit change, kill-switch reset, or permission change.
- No destructive deletion, force-push, commit, or push.
- No secrets printed, copied, or stored; the temporary JWT used for the local smoke test was generated per process and is not a repository secret.
- The paper route is local by default (front door binds loopback) and has no authentication; do not expose it without an auth boundary. It cannot reach a venue even if exposed, because the broker is simulated.

---

## 9. Next actions

**Owner decisions needed (smallest set):**

1. Data source for F-05b (O5).
2. Independent reviewer for Q4.5 (O10).
3. Authorization scope for R2–R5 / Q7.2 (execution, API, strategies/backtest) and whether the 6 GB disk gate is updated to the current ~8.2 GB.
4. Mypy baseline/exclusions and secret rotation/history-scrub scope for T7.3.
5. Soak/DR/deployment approval and the dirty-worktree policy for Q8.3.

**Then, in order:** F-05b → R1 remaining units + Q7.1 → R2 → R4 → R5 → UI brief → packaging → proposal-only self-improvement loop.

This report does not claim that QNA is 100% finished, that every strategy is profitable, or that Rust has replaced Python. It claims only what was executed and observed: the paper order route works in Rust through the front door, idempotency and risk denials behave correctly, the Rust workspace is green at 190 tests, and the documentation now matches that measured state.