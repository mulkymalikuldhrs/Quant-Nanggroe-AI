# PR-1 tidy — duplicate surfaces and dead packages (2026-12-11)

Evidence report for the second PR-1 tidy pass. Every row below is a measured
count; nothing here is aspirational. Capital status, permissions, risk
constants, and kill-switch state were not touched.

## 1. Landed in this pass

### 1.1 Eight scorer re-export shims deleted

`quant_nanggroe/engine/{bond,economic,geo,macro,positioning,sentiment,technical,volatility}_scorer.py`
— 31 lines total, each a pure `from quant_nanggroe.core.scoring.<m> import *`
forward. Deleted; the canonical `quant_nanggroe/core/scoring/` package is now
the only scorer home.

| Check | Result |
|---|---|
| remaining importers of `engine.*_scorer` | 0 (`rg` over all live `.py`) |
| `python -c "import quant_nanggroe.engine"` | exit 0 |
| `python -c "import quant_nanggroe.engine.bond_scorer"` | `ModuleNotFoundError` (shim path really gone, not aliased) |
| `scripts/verify_scoring.py` | rewritten to the canonical path; imports + instantiates all **9** scorers (incl. `CryptoScorer`, which never had a shim), exit 0 |
| `scripts/check_imports.py` | exit 0 |
| `scripts/phantom_gate.py` | PASS — 0 new phantoms |
| `pytest tests -q` | 3619 passed, 13 skipped, 492.14 s |
| graph chain | build 991 modules / 2056 edges / 0 syntax errors; filter 34 986 nodes; gate 6/6; report==artifact |

Bytes, table, cutover notes, and restore command:
`archive/engine_scorer_shims_2026-12-11/MANIFEST.md`.

### 1.2 Tracked package backup removed

`quant_nanggroe/__init__.py.bak_phase5` (43 B, tracked since `b5ee7af4c`) held
only the package docstring; the live `__init__.py` has that docstring plus
`__version__ = "8.2.0"`. Removed; copy and rationale in
`archive/root_tidy_2026-12-11/MANIFEST.md`.

### 1.3 Stale layout row removed

`docs/REPO_LAYOUT.md` listed `quant_nanggroe/strategies/` as a "backward-compat
alias to `engine.strategies`". The directory does not exist and has no
importer; the row is gone. The strategy consolidation record stays in
`CHANGELOG.md` (2026-12-11 strategy-tree entry) and the manifest.

## 2. Duplicate basenames — classified, not merged

48 basenames occur in two or more `quant_nanggroe/` packages at ≥50 lines.
Most are legitimate layering (a FastAPI route and its engine module share a
name). The pairs below were read and classified.

| Pair | Verdict |
|---|---|
| `connectors/mt5_broker.py` (926) vs `exchange/mt5_broker.py` (1482) | **Distinct by policy.** AGENTS.md names `exchange/` a separate adapter and a candidate bypass surface. Not a merge candidate |
| `core/circuit_breaker.py` (253) vs `engine/core/circuit_breaker.py` (458) | Same pattern, different API (decorator + retry vs plain class). Candidate for one home; needs importer audit first |
| `engine/audit.py` (199) vs `security/audit.py` (499) | Same responsibility name, different storage contracts (layer trace vs append-only SQLite). Document, do not merge without a schema decision |
| `core/cache.py` (96) vs `data/cache.py` (295) | In-memory decorator vs SQLite persistent cache. Different layers, keep |
| `engine/persistence.py` (602) vs `engine/backtest/persistence.py` (114) | Redis/file JSON store vs backtest-results SQLite. Different contracts, keep |
| `engine/backtest/backtester.py` (101) vs `backtest/backtester.py` (485) | Thin adapter over `BacktestEngine` vs legacy pure-Python engine. Legacy tree has 4 external importers; not removed |
| `engine/trade_history.py` (232) vs `api/routes/trade_history.py` (314) | Route over engine store. Keep |
| `strategies/registry.py` vs `strategies/quantmuse/registry.py` | Confirmed distinct: live 116-name registry vs MIT vendor port over its own base class |
| `engine/strategy/` vs `engine/strategies/` | Confirmed distinct: walk-forward metadata registry vs strategy implementations |

No merge was executed. Each merge needs its own importer audit, contract
comparison, and negative control; doing them in one sweep would repeat the
two-registries mistake this pass avoided.

## 3. Zero-importer packages — classified, retained

Measured with `rg -l "quant_nanggroe\.<pkg>\b"` over all live `.py` outside the
package itself.

| Package | Size | Importers | Classification |
|---|---:|---:|---|
| `quant_nanggroe/db/` | 102 lines | 0 | Declares three SQLAlchemy models (`qna_trades`, `qna_backtest_results`, `qna_portfolio_snapshots`) that no code creates or queries. **Dead schema**, not dead code to delete silently — wiring it or deleting it is a founder-visible contract decision |
| `quant_nanggroe/daemons/` | 6 lines (`__init__` only) | 0 | Tombstone that documents the removed TradeBobby daemons and the `DataProviderManager` wiring point. Zero code |
| `quant_nanggroe/bridge/` | 3 lines (`__init__` only) | 0 | Tombstone for the archived `data_bridge`. Zero code |
| `quant_nanggroe/skills/` | 204 lines | 0 | Real registry/taxonomy code, never imported. Wiring gap, not tidy fodder |

Deleting the two tombstones is mechanically safe but removes the only note on
why those feeds are gone; the note is also captured here, so removal is now
possible without information loss. Not done in this pass to keep the change
set reviewable.

## 4. Still open under PR-1

- **Engine root flat modules: 63** after the shim removal (71 − 8). Regrouping
  by domain (`*_scorer` family is gone; remaining families are journal/state,
  llm/model, market/state, audit/registry) changes import paths for 5–36
  importers per module and needs its own graph-chain run per batch.
- **`quant_nanggroe/tests/` (15 files, 200 collected tests) vs `tests/` (325
  files).** Both are in `testpaths`; `test_evidence_v2.py` exists in both. A
  merge needs the duplicate basename resolved first.
- `quant_nanggroe/db/` and `quant_nanggroe/skills/` wiring decisions (above).

## 5. Not claimed

- No strategy admitted, no permission or capital state changed — **capital
  NO-GO**.
- Gate numbers remain measurements on a `CORRUPT`, `venue_provenance:
  UNVERIFIED` cache.
- Rust not compiled (disk 4.6 GB < 6.0 GB ADR-0009 gate); `OBLIGATIONS*.json`
  are source-inventory regenerations only.
