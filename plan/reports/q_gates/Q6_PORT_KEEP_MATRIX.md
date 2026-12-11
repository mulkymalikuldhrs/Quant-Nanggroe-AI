# Q6 — Port / Keep matrix, contracts, and replay fixtures

Date: 2026-11-29
Status: **DECISION SUPPORT COMPLETE — no Rust port authorized (O9).**
**2026-12-07 amendment:** the founder mandate now authorizes the Rust
realization and the R1.1 drawdown kernel is ported (`rust/qna-risk-core`,
27 pytest + 9 cargo parity tests). Every other `qna-risk` unit remains DEFER
pending the R1 gates; no execution, broker, or data unit is PORT. Capital and
trading permissions are unchanged.
Supersedes the earlier stub, whose blocker ("no Rust toolchain") was factually
wrong: rustc/cargo 1.100.0 and rustup are installed at `C:/Users/Hi/.cargo/bin`
(off PATH). The matrix is the input to O9, not a consequence of it.

## 1. Method

Decisions are driven by **measured** behaviour, not by line count or preference.

Measurements used (all reproduced in `Q6_INVENTORY.md`):

| Measurement | Command | Result |
|---|---|---|
| Startup import cost | `python -X importtime -c "import quant_nanggroe.engine.backtest.walk_forward"` | 7.42 s cumulative; `fama_french` alone 4.20 s for an 8.8 ms import |
| Profile of a full baseline run | `python -m cProfile -s tottime scripts/r0_baseline.py --check` | 22.4 s profiled / 15.9 s unprofiled; top cost `io.open_code` 4.34 s, `nt.stat` 1.85 s, `marshal.loads` 1.05 s |
| Synthetic backtest (250 bars × 3 symbols) | same profile | **not** a hotspot — no compute-bound workload observed |
| Strategy wiring | app/script start | `WIRED 96/96` providers every start |
| Module inventory (this run, 2026-11-29) | per-package `rglob('*.py')` + line count | `quant_nanggroe/` 1 007 files / 234 250 lines; `engine/` 567 / 123 422 |

Conclusion carried forward: the measured cost is **Python import and filesystem
behaviour**, which a selective port makes *worse* by splitting the runtime. A
port is only justified for a workload that the profile actually shows to be
compute-bound.

## 2. Decision taxonomy

| Decision | Meaning |
|---|---|
| **KEEP** | Retain in Python. No measured reason to port; porting adds a second runtime for no measured gain. |
| **DEFER** | Port candidate in principle, blocked on a measured trigger (below). Not started. |
| **PORT** | Approved for implementation under Q7 — none today (O9 not granted and no trigger met). |
| **REPLACE** | Replace *within Python* (lazy import, deduplication). Not a Rust decision. |
| **REMOVE** | Delete. None authorized: AGENTS §5 forbids deletion on import-scan evidence alone. |

Port triggers (any one, evidenced by a reproducible benchmark):

1. p95 latency of a single pure-compute operation exceeds its documented budget
   by > 2×, and profiling attributes > 60 % of that time to Python bytecode, not I/O.
2. Sustained throughput requirement exceeds the measured single-process ceiling
   under the production data volume (millions of bars), not the 250-bar fixture.
3. Memory or determinism requirement cannot be met with the bounded Python design.
4. A safety-critical invariant needs a type system guarantee that Python cannot
   express and tests cannot enforce.

No trigger is met by any module today.

## 3. Matrix by crate boundary

Target crates follow the approved reconstruction architecture (qna-common,
qna-data, qna-market, qna-research, qna-strategy, qna-backtest, qna-validation,
qna-portfolio, qna-risk, qna-execution, qna-journal, qna-api, qna-cli).

| Crate (target) | Python owner today | Measured size | Decision | Rationale / trigger to reopen |
|---|---|---|---|---|
| qna-common | `quant_nanggroe/types`, `core`, `config`, `utils` | 52 f / 6 642 L | KEEP | Pure glue; port cost > benefit. |
| qna-data | `data/`, `database/`, `quant_nanggroe/engine/data` | 58 f / 13 325 L | KEEP | I/O-bound (SQLite, files). Trigger 1 only if a data kernel profiles compute-bound. |
| qna-market | `exchange/` (36 f / 18 392 L), MT5 adapter | 36 f / 18 392 L | KEEP | Windows-only proprietary MT5 integration; FFI boundary, not a port target. |
| qna-research | `engine/factors` (16 155 L), `causal`, `research/` | 40 f / 20 402 L | DEFER | `fama_french` eager import costs 4.2 s at startup — fix by lazy import first (REPLACE, §4). |
| qna-strategy | `engine/strategies` (181 f / 20 360 L), `strategies/` | 190 f / 20 866 L | KEEP (consolidate) | Signal-only classes; no hotspot. 181 files is duplication debt — consolidate families, do not port. |
| qna-backtest | `engine/backtest` (39 f / 13 733 L), `backtest/` | 43 f / 15 138 L | DEFER | Only plausible compute kernel; 250-bar fixture shows none. Needs a millions-of-bars benchmark before any decision. |
| qna-validation | walk-forward, OOS, DSR/PBO modules in `engine/backtest` + `engine/analytics` | included above | DEFER | Same trigger as backtest; correctness first, language second. |
| qna-portfolio | `engine/portfolio` (1 002 L), `kelly`, allocation | ~25 f / 2 000 L | KEEP | Small, correctness-critical; Python + tests adequate. |
| qna-risk | `engine/risk` (66 f / 18 568 L), `trading_permission`, `kill_switch` | 66 f / 18 568 L | DEFER | Safety-critical, deterministic — the *first* legitimate port candidate, but only after parity fixtures exist. O9 required. |
| qna-execution | `engine/execution` (29 f / 8 725 L), broker adapters | 29 f / 8 725 L | KEEP | Order path is I/O + broker SDK; the sanctioned gateway stays Python behind an unchanged contract. |
| qna-journal | journal_sync, `database/` | ~10 f / 1 800 L | KEEP | SQLite I/O; broker deal reconciliation authoritative. |
| qna-api | `api/` (46 f / 13 650 L) | 46 f / 13 650 L | KEEP | FastAPI surface; no measured latency problem. |
| qna-cli | `core/`, scripts | n/a | KEEP | Thin launcher; process boundary is the integration point if a kernel is ever ported. |

**Totals:** 0 PORT, 2 DEFER families (backtest/validation, risk), 1 REPLACE item
(`fama_french` eager import), 0 REMOVE.

## 4. Immediate Python-side actions (no O9 needed)

1. **REPLACE — lazy-load `fama_french`.** Its 4.2 s transitive scipy/statsmodels
   import runs on every `walk_forward` import for an 8.8 ms module. Fix inside
   Python: import inside the function that needs it, re-measure with
   `-X importtime`. Cheaper and safer than any port; prerequisite for judging
   whether a Rust factor kernel would even matter.
2. **Consolidate strategy families** per the product decision memory: extend
   family modules instead of adding 181 one-indicator files. This is Python
   maintenance, not a Rust task.
3. **Benchmark the real workload** (millions of bars, production data volume)
   before Q6.3/Q7 reconsideration. The 250-bar fixture cannot answer trigger 1.

## 5. Contract specification (required for any future port)

Every unit proposed for porting must ship, before Rust code exists:

1. **Behaviour record** — golden inputs/outputs captured from the current Python
   implementation, including error paths, generated by a committed script.
2. **Interface** — schema-versioned JSON (or Arrow) over a **process boundary**
   (stdlib/HTTP), not in-process FFI. Rationale: isolates crashes, avoids GIL and
   ABI coupling, keeps MT5/Windows code in Python, and allows A/B rollback.
3. **Invariants** — explicit list (e.g. deny-by-default permission evaluation,
   deterministic ordering, no floating-point NaN propagation into risk math).
4. **Error model** — stable codes and exit codes; unknown → deny.
5. **Tolerances** — exact match for decision outputs (risk verdicts, order
   authorization), documented numeric tolerance for analytics.
6. **Rollback** — Python remains the reference implementation and the default
   path until the parity suite is green on the same fixtures; the switch is
   configuration, not code deletion.

## 6. Replay fixtures

- Existing deterministic baseline: `scripts/r0_baseline.py --check`
  (`plan/reports/r0_baseline.json`, seed `0xC0FFEE`, 250 bars × 3 synthetic
  symbols, 9 sections, real engine entry points). It is the seed corpus; it is
  **not** production-scale evidence.
- New fixtures must be added per ported unit with: input hash, expected output
  hash, generator command, and the Python version used.
- Fixtures live under `plan/reports/q_gates/fixtures/<unit>/` and must be
  regenerable; a fixture that cannot be regenerated is invalid.
- Two known non-functional factors in the synthetic run
  (`academic_carhart_mom`, `academic_hml`, >95 % NaN) must be excluded or
  repaired before they anchor any parity claim.

## 7. Explicit non-authorizations

- This matrix does **not** authorize a Rust port, a workspace, or CI changes.
  O9 remains a founder decision.
- No Python module is deleted or archived on the strength of this document.
- Python remains the sole runtime for orders, risk verdicts, and journal writes.

## Gate evidence
- Gate: Q6
- Generated: 2026-11-29
- Commands: per-package LOC enumeration (this run); `python scripts/r0_baseline.py --check` (Q6.1, exit 0); `python -X importtime …`; `python -m cProfile -s tottime scripts/r0_baseline.py --check`
- Result: PASS
