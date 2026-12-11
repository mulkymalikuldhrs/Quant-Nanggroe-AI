<p align="center">
  <img src="assets/logo.png" width="880" alt="QNA Quant Nanggroe Algorithmics: top-level repository map">
</p>

<h1 align="center">QNA — Quant Nanggroe Algorithmics</h1>

<p align="center"><em>Quantitative research and algorithmic-systems platform in reconstruction. Measured state, not a readiness claim.</em></p>

<p align="center">
  <img alt="capital: NO-GO" src="https://img.shields.io/badge/capital-NO--GO-f87171">
  <img alt="python tests: 3646 passed" src="https://img.shields.io/badge/python%20tests-3646%20passed-22c55e">
  <img alt="rust tests: 162 last measured, 165 authored" src="https://img.shields.io/badge/rust%20tests-162%20last%20measured%20%2F%20165%20authored-d97706">
  <img alt="version 8.2.0" src="https://img.shields.io/badge/version-8.2.0-38bdf8">
</p>

> **Capital gate.** No validated edge exists. Live capital is **NO-GO**, enforced in code, until the evidence thresholds in `CANONICAL.md` pass and the founder explicitly authorizes an account and amount. `TRUTH.md` is the only generated measurement document; policy is `CANONICAL.md`; operating rules are `AGENTS.md`.

**Measured:** 2026-12-11 · **Branch:** `reconstruct_rust` · **HEAD:** `a372ad989` · **Version:** 8.2.0

---

## What this repository is

QNA is a quantitative research and algorithmic-systems workspace: a Python runtime for data intake, research, strategy signals, backtesting, risk, execution and reconciliation; a Next.js operator dashboard and Electron wrapper; and a selective Rust reconstruction of measured components.

Every strategy emits a `StrategySignal` only. Strategies never place orders, set risk limits, or promote themselves. Every order path passes the sanctioned execution gateway. Missing, stale, ambiguous, or unverified evidence means **DENY**.

## Measured state (2026-12-11)

| Item | Measurement | Evidence |
|---|---|---|
| Python test suite | **3,646 passed, 13 skipped, 0 failed** (`tests/`) | `logs/pytest_full_2026-12-11_r4.txt` |
| Rust workspace | **165 test functions authored across 20 crates; last measured workspace run 162 passed across 19 suites, 2026-12-10; not rerun at < 6.0 GB (ADR-009)** | `C:/qna_rust/Cargo.toml`, `STATUS_INDEX.md` |
| Live Python | **1,561 files, 0 parse failures** | `TRUTH.md` |
| Strategies | **116 registrations across 114 live files** | `TRUTH.md` |
| API | **211 paths / 222 operations** (`app.openapi()`) | `quant_nanggroe/api/app.py` |
| Dashboard | **46 pages, 47 API route files; 55 test files / 509 tests** | `TRUTH.md`, `npx tsc --noEmit`, `npx vitest run` |
| Knowledge graph | **gate 6/6 at the last chain run; Graphify counts in `graphify-out/GRAPH_REPORT.md`** | `scripts/graph_gate.py` |
| OOS admission | **0 of 3** strategies clear PF ≥ 1.30 and ≥ 200 trades | `data/oos_evidence/*.json` |
| Capital | **NO-GO** — `BLOCKED_ALL`, 0 strategies admitted | `data/trading_permission.json` |
| Journal | 146 rows in the canonical DB; **not** broker-reconciled (136 exits lack exit evidence) | `quant_nanggroe/data/qna_trade_journal.db` |

These are measurements at the stated commit and date, not a promise that later work preserves them. Regenerate with `scripts/verify_truth.py`.

## Quick start (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
$env:QNA_LIVE_TRADING = "0"
.venv\Scripts\python.exe qna.py --help
.venv\Scripts\python.exe -m pytest tests\ -q -p no:cacheprovider
```

Dashboard:

```powershell
cd dashboard
npm ci
npm run dev
```

Rust:

```powershell
cd rust
cargo test --workspace
```

`QNA_LIVE_TRADING=0` is mandatory for research and tests. Never use live broker credentials or a funded account for a test.

## Repository map

```
quant_nanggroe/    Python runtime: data, research, strategies, risk, execution, API, LLM
dashboard/         Next.js operator UI
electron-app/      Electron desktop wrapper
../qna_rust/       20-crate Rust workspace, a separate project (not part of this tree)
scripts/           Gates, audits, generators, operational helpers
tests/             Pytest suite, including safety negative controls
config/            Runtime configuration and environment templates
plan/              Single plan of record + executable ledger
docs/              Active registers, runbooks, ADRs, generated graphs, archive
data/              Runtime state and evidence (not source)
```

## Safety model

- **Authority is outside the agent and outside the strategy.** Agents may propose; they cannot change permissions, risk constants, kill-switch state, broker/account binding, or capital status.
- **Fail closed.** Unreadable safety state, malformed config, unknown broker mode, or missing evidence is a refusal, not a default.
- **Modes are explicit.** Paper, demo, shadow and live never fall back into one another.
- **No fabricated evidence.** Unknown is not zero. Unresolved fills stay unresolved.
- **A resumed halt still allows risk reduction** (close, reduce, cancel, tighten), never new or increasing risk.

## Documentation

| Read | For |
|---|---|
| `TRUTH.md` | Generated repository measurements (never hand-edited) |
| `CANONICAL.md` | Constitutional safety, risk and capital policy |
| `AGENTS.md` | Engineering and agent operating rules |
| `STATUS_INDEX.md` | Dated status and correction ledger |
| `docs/ACTIVE_DOCUMENTS.md` | Which docs are active and what they may be cited for |
| `docs/MASTER_DOCUMENT_INDEX.md` | Repository-wide index of Markdown documents (active, evidence, subsystem, and archive) |
| `docs/REPO_TIDY_UP_2026-12-10.md` | Current first-pass Graphify, inventory, and wiring audit with remaining work |
| `docs/PIPELINE_AND_EXTENSION_CATALOGUE_2026-12-10.md` | CI workflows, build manifests, extensions, and pipeline-script inventory |
| `plan/reports/DOCS_DRIFT_TIDY_2026-12-10.md` | Dated register of unallowlisted documentation path/line drift |
| `graphify-out/GRAPH_REPORT.md` | Refreshed code graph and community report |
| `plan/UNIFIED_MASTER_PLAN.md` | Single plan of record; not evidence |
| `plan/qna_plan.json` | Executable task ledger (`plan/plan_lint.py`) |
| `docs/GAPS.md` | Open defects |
| `docs/runbooks/` | CI, deploy, kill switch, journal recovery, maintenance |

## Current blockers (honest)

- **Data:** `data/cached_ohlcv/BTC-USD_1h.tradeable.csv` fails interval structure (7 holes in a 24/7 series) and its provenance is `UNVERIFIED`; it is not admissible for promotion. A venue-verified, gap-free feed is required.
- **Strategy evidence:** 0/3 OOS candidates meet the admission thresholds. A fresh walk-forward on 2026-12-11 covered 116/116 strategies × 4 windows; 29/116 had a positive test Sharpe, best 0.4083 — a screen, not an edge. PBO has a producer (`scripts/build_oos_evidence_v2.py:pbo_across_strategies`) but no stored measurement.
- **Quality gates:** `ruff check .` reports 38 findings; `mypy quant_nanggroe/` reports 5,969 errors in 725 files (measured 2026-12-11). Recorded, not waived.
- **Rust front door:** Rust crates are libraries/tests; `C:/qna_rust/qna-api` has typed payloads only. No Rust server replaces the FastAPI runtime.
- **Autonomy:** the archived self-loop orchestrator returns HTTP 501; promotion of self-improvement output to a strategy remains human-gated.

## Direction

The target is a continuously running personal research-and-execution system: research → hypothesis → backtest → walk-forward/OOS → independent review → human admission → risk allocation → execution → reconciliation → journal → evaluation. Each transition needs a versioned contract, reproducible evidence, a named authority, and a rollback path. See `plan/UNIFIED_MASTER_PLAN.md`.

## Licence and credit

See [`LICENSE`](LICENSE).

© 2026 Mulky Malikul Dhaher · [mulkymalikuldh@mail.com](mailto:mulkymalikuldh@mail.com)
