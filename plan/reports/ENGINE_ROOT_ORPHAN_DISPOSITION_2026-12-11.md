> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Engine-root unreferenced modules — disposition, 2026-12-11

Scope: `quant_nanggroe/engine/*.py` (71 modules besides `__init__.py`).
Question: which root modules have no runtime reference, and may any be archived?

**Verdict: none is archived.** Four are operator entry points, five have real
code references a dotted-path scan misses, and the remaining nine are named
export obligations in `rust/OBLIGATIONS.json`. Archiving any of them would
either remove a supported operator command or create dangling Rust-port
obligations, and no consumer exists to wire the rest into without adding dead
surface to the live path.

## Method

1. Dotted-path scan over all 1573 live `.py` files for `engine.<name>` /
   `engine/<name>.py`: 18 modules returned zero importers.
2. Identifier scan (bare module name in code, tests, configs, launchers,
   JSON evidence) over the same tree.
3. Dynamic-loader audit: `quant_nanggroe/engine/registry.py` `SCAN_DIRS` is an
   explicit list of subpackages (`strategies`, `regime`, `backtest`, `risk`,
   `execution`, `memory`, `pipeline`, `agentic`, `self_aware`). Engine root is
   **not** walked, so no module here is auto-registered as a strategy. None of
   the 18 defines a `Strategy` subclass.
4. No `.yaml`/`.yml`/`.ini`/`.toml`/`.bat`/`.ps1` reference to any of them;
   the single `launch.sh` hit is the words "trading loop" in a comment.

## A. Five have real references a dotted scan cannot see — do not touch

|Module|LOC|Evidence|
|---|---:|---|
|`correction.py`|298|22 identifier hits, incl. `engine_production_bridge.py`, `api/app.py`, `api/routes/lessons.py`|
|`microstructure.py`|163|10 hits, incl. `market_dissector.py`, `factors/gtja191_part1.py`|
|`grid_executor.py`|281|3 hits: `grid_executor_pkg/__init__.py`, `scripts/forensic_phantom_imports.py`|
|`regime_detector.py`|27|2 hits: `autoswitch.py` + self|
|`qa_server.py`|87|`tests/test_qa_server_simulation.py` imports `from quant_nanggroe.engine import qa_server` and serves `qa_server.QNA_Handler`|

`grid_executor_pkg/` is a three-name re-export shim (`GridExecutor`,
`GridExecutionPlan`, `GridLevel`) documented in `docs/REPO_LAYOUT.md`. It has no
importer in-tree; the shim and its implementation are retained together.

## B. Four are module entry points — retain, documented as operator commands

|Module|LOC|Guard|
|---|---:|---|
|`browser_tester.py`|144|`if __name__ == "__main__"`|
|`qna_final_integration.py`|101|`if __name__ == "__main__"`|
|`strategy_audit_runner.py`|333|`if __name__ == "__main__"`|
|`uacc_automation.py`|118|`if __name__ == "__main__"`|

An import scan cannot prove an operator does not run `python -m
quant_nanggroe.engine.<name>`. `docs/audit/ORPHAN_CLASSIFICATION_2026-12-05.md`
already classifies these as "Entry points (invoked as modules, not imported)".

## C. Nine have no in-repo consumer but are Rust export obligations — retain

`council_integration` (274), `cross_matrix` (87), `edge_automation` (23),
`expert_suite` (169), `grounding` (657), `mcp_bridge` (67),
`qna_autonomous_loop` (84), `qna_hedge_expansion` (56), `qna_walkforward` (172).

Measured: `rg -c` of these module paths yields **203** lines in
`rust/OBLIGATIONS.evidence.json` and **406** in `rust/OBLIGATIONS.json`. Every
one is an `export:quant_nanggroe/engine/<module>.py#<symbol>` obligation. That
inventory is the Python-to-Rust port register; archiving the source would make
those obligations unresolvable. `docs/audit/ORPHAN_CLASSIFICATION_2026-12-05.md`
labels the class `unreferenced_candidate` and states it is "not a deletion
verdict".

## What would change this verdict

- A wiring task that registers one of the nine on a live path with an
  integration test (then it is no longer unreferenced).
- A reviewed decision to drop the corresponding Rust obligation rows, which
  must happen in the obligation register first, not by moving Python files.

Until one of those exists, retention with this record is the only
evidence-backed disposition. No file was moved, deleted, or edited by this
triage.
