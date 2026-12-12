ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# P1 RD-Agent Integration — Quant-Nanggroe-AI

Source repo audited: `E:\RD-Agent` (Microsoft RD-Agent, MIT License).
Working tree: `D:\repositories\Quant-Nanggroe-AI-worktree`
Plan owner: QNA RD-Agent P1 integration.

---

## 1. Top-level structure of E:\RD-Agent

- `rdagent/`
  - `core/` — framework abstractions: evolving agents/strategies, proposal/hypothesis, experiment/workspace, evaluation/feedback, scenario, knowledge base, exception taxonomy.
  - `app/` — entrypoint loops and scenario settings; quant-relevant `qlib_rd_loop/` contains `quant.py`, `factor.py`, `model.py`, `conf.py`, and `factor_from_report.py`.
  - `scenarios/` — scenario-specific pieces: `qlib/` proposals/experiments/developers/docker; `kaggle/`, `data_science/`, `rl/`, `finetune/`, `general_model/`.
  - `components/workflow/` — `RDLoop` orchestration, loop metadata, base prop settings.
  - `utils/`, `oai/`, `log/`, `components/` — prompts, env, runtime info, health check, logging.
- `web/` — Vue dashboard with Result/Playground pages, research component, charting, and router.
- `docs/`, `requirements/`, `test/`, `.github/`, `.devcontainer/`, `.streamlit/` — supporting docs/tests/CI.
- `pyproject.toml`, `Makefile`, `LICENSE=MIT`.

Confirmed license: MIT. No GPL/AGPL contamination observed in the repo metadata.

---

## 2. Most reusable components from RD-Agent

| Reusable concept | RD-Agent path | Why it maps to QNA |
|---|---|---|
| Research loop / step orchestration | `rdagent/components/workflow/rd_loop.py`, `rdagent/utils/workflow/loop.py` | QNA already has `engine/agentic/` and evolution/scheduler modules; loop abstraction fits without changing control flow. |
| Hypothesis / proposal abstraction | `rdagent/core/proposal.py`, `rdagent/scenarios/qlib/proposal/quant_proposal.py`, `factor_proposal.py`, `model_proposal.py` | QNA strategies/factors/models already need structured proposal objects; reuse dataclass/trace concepts, not Qlib specifics. |
| Experiment + workspace + feedback taxonomy | `rdagent/core/experiment.py`, `rdagent/scenarios/qlib/experiment/*` | QNA backtest/strategy experiments can adopt the same task/plan/feedback contract. |
| Scenario + settings portability | `rdagent/core/scenario.py`, `rdagent/components/workflow/conf.py`, `rdagent/app/qlib_rd_loop/conf.py` | Reuse the settings/hypothesis->experiment->runner->feedback wiring; replace Qlib-only defaults. |
| Knowledge + interactor layer | `rdagent/core/knowledge_base.py`, `rdagent/core/interactor.py`, `rdagent/core/evaluation.py` | QNA memory/knowledge/runtime fits a thin persistence/retrieval wrapper. |
| Monitoring UI patterns | `web/src/views/ResultPage.vue`, `web/src/views/PlaygroundPage.vue`, `web/src/components/research.vue`, `web/src/components/chartBox.vue` | QNA dashboard already has terminal/panels; reuse result table/trace/status rendering shape as a new `RDAgentPanel.tsx`. |

Do NOT blindly port: `rdagent/scenarios/qlib/developer/*`, `rdagent/scenarios/qlib/experiment/workspace.py`, and `rdagent/utils/qlib.py` are tightly bound to Qlib conventions and Docker-style environments.

---

## 3. Proposed adapter files in QNA

### 3.1 Backend adapter layer

`quant_nanggroe/engine/agentic/rdagent_loop.py`

- Implement a QNA-owned `RDLoop` adapter that imports only `rdagent.core` abstractions.
- Use explicit class imports; never import `rdagent.scenarios.qlib.*` or `rdagent.utils.qlib.*` by default.
- Provide fail-closed optional deps: if optional RD-Agent extras are missing, raise `ImportError` at module/class init with a clear message; do not silently fall back to no-op behavior.
- Responsibilities:
  - Build `Scenario`, `Trace`, `HypothesisGen`, `Hypothesis2Experiment`, `Developer` coder/runner, `Experiment2Feedback` from config/DI.
  - Expose `run_factor_loop(...)`, `run_model_loop(...)`, `run_quant_loop(...)` that delegate to RD-Agent loop steps but route experiments through QNA backtest/data APIs.
  - Persist loop state via QNA persistence/runtime info rather than RD-Agent default paths.

`quant_nanggroe/engine/factors/rdagent_factor_adapter.py`

- Wrap RD-Agent factor proposal/experiment into QNA factor registry/pipeline format.
- Reuse `Hypothesis`, `ExperimentFeedback`, `ExperimentPlan` data shapes.
- Translate RD-Agent `Workspace` outputs into QNA factor artifacts: `FactorSignal`/metric rows and persisted factor metadata.
- Fail-closed if `rdagent` package or required extra is unavailable; surface exact missing package.

Optional future adapter stub (not required in P1 unless UI work is approved):

`dashboard/src/components/terminal/panels/RDAgentPanel.tsx`

- Mirror RD-Agent result/trace UX using existing QNA terminal layout primitives:
  - status chips, trace table, download/log actions, metric chart card.
- Consume QNA backend events via existing event stream/WebSocket path; do not embed RD-Agent frontend build artifacts.

### 3.2 Config/schema adapters

- Introduce a QNA-side settings dataclass in `quant_nanggroe/engine/agentic/rdagent_conf.py` mapping to RD-Agent `BasePropSetting` fields with QNA defaults:
  - `scen`, `hypothesis_gen`, `hypothesis2experiment`, `coder`, `runner`, `summarizer`, `evolving_n`, date ranges if used.
- Register these behind a feature flag/env gate: `QNA_RDAGENT_ENABLED=1`.

---

## 4. What to port vs. what to ignore

### Port

- Core interfaces/data contracts only: `core/proposal.py`, `core/experiment.py`, `core/scenario.py`, `core/evaluation.py`, `core/knowledge_base.py`.
- Loop orchestration shape from `components/workflow/rd_loop.py`, rewritten to call QNA services.
- Prompt scaffolding pattern from `scenarios/qlib/experiment/prompts.yaml` and `app/qlib_rd_loop/conf.py` as reference for QNA prompt config.
- UI layout ideas from `web/src/views/ResultPage.vue` and `web/src/components/research.vue`.

### Do not port

- Any `qlib` scenario/developer/runner code that imports `qlib`, `docker`, or Linux-only shells.
- `rdagent/utils/qlib.py`, `rdagent/scenarios/qlib/docker/**`, `rdagent/scenarios/qlib/developer/**`.
- The whole `web/` build; QNA already owns the dashboard.

---

## 5. Adapter pattern to use

Follow QNA's existing adapter convention: thin wrapper translating RD-Agent contracts to QNA contracts.

- Fail-closed import guard at module top:
  - `try: from rdagent.core... except Exception as exc: raise ImportError("rdagent core missing: ...") from exc`
- Schema mapping layer: RD-Agent `Hypothesis` -> QNA `StrategyProposal` / `FactorProposal`; RD-Agent `ExperimentFeedback` -> QNA `BacktestResult` + `Feedback`.
- Runner mapping:
  - RD-Agent `Developer.develop(exp)` -> QNA `backtest/engine.py` or factor pipeline execution.
- Knowledge mapping:
  - RD-Agent `KnowledgeBase` -> QNA persistence layer (`persistence.py` / memory or DB), with serialization format defined in adapter.

This keeps RD-Agent as an optional research brain, not a substrate dependency.

---

## 6. Acceptance criteria

1. `quant_nanggroe/engine/agentic/rdagent_loop.py` imports cleanly when `rdagent` is installed; raises a clear `ImportError` when missing.
2. `FactorRDLoop`-style execution produces QNA factor artifacts with traceable hypothesis/feedback records.
3. No transitive dependency on `qlib`, `docker`, or Linux-only shells from QNA imports.
4. Existing QNA test matrix remains green after adapter addition.
5. If enabled, `dashboard/src/components/terminal/panels/RDAgentPanel.tsx` renders within existing terminal layout and shows trace status, metrics, and actions without breaking other panels.

---

## 7. Test strategy

### Unit tests
- Adapter import guard test: uninstall `rdagent` in a venv subset or mock missing extras; assert clear failure mode.
- Proposal/feedback mapping tests: construct RD-Agent-style inputs and assert QNA output schema/structure.
- Loop step test: monkeypatch `coder`/`runner` to no-ops; verify `RDLoop` sequencing yields expected trace records.

### Integration tests
- End-to-end factor loop over a tiny synthetic dataset using QNA backtest adapter; assert loop completes and emits at least one hypothesis/feedback pair.
- Model loop smoke test with a stub model class.

### Contract tests
- Schema diff test between RD-Agent core contracts and adapter output to catch upstream shape changes.
- Version gate: require RD-Agent version range compatible with audited core shapes; fail outside range.

### UI tests
- Snapshot/visual test for `RDAgentPanel.tsx` inside existing terminal layout.

---

## 8. Coupling risks and mitigation

| Risk | Source | Mitigation |
|---|---|---|
| Qlib dependency creep | RD-Agent quant scenario imports `rdagent.utils.qlib`, Qlib types, Qlib datasets | Adapter must import only `rdagent.core` and optional extras; add static dependency scanning in CI to fail on `qlib` import from QNA. |
| Docker/Linux assumptions | README/docs and `scenarios/qlib/docker` path | Do not use any docker path; detect OS and disable unsupported loop modes on Windows with explicit error. |
| Prompt/config drift | `conf.py` and large `prompts.yaml` files are scenario-specific | Maintain QNA-owned prompt configs; treat RD-Agent prompts as reference only. |
| License contamination | MIT upstream is safe, but sub-dependencies may vary | Keep MIT-only copied snippets; do not vendor non-MIT code. Record dependency licenses in `requirements/rdagent.txt` review. |
| Loop semantics mismatch | RD-Agent assumes certain workspace/experiment lifecycle | Write adapter contract tests that pin expected QNA lifecycle; reject upstream changes that break mapping. |
| UI coupling | RD-Agent Vue app is standalone | Do not embed RD-Agent web assets; reimplement panel using QNA design system and event model. |

---

## 9. Execution order

1. Add `requirements/rdagent.txt` with pinned optional extra.
2. Implement `quant_nanggroe/engine/agentic/rdagent_conf.py`.
3. Implement `quant_nanggroe/engine/agentic/rdagent_loop.py` with import guards and QNA runner mapping.
4. Implement `quant_nanggroe/engine/factors/rdagent_factor_adapter.py`.
5. Add unit + contract tests under `quant_nanggroe/engine/agentic/tests/`.
6. Optional: add `dashboard/src/components/terminal/panels/RDAgentPanel.tsx` once backend emits structured events.
7. Add CI gate to ensure no Qlib/docker imports leak from QNA.

---

## 10. Evidence summary

- Top-level structure: E:\RD-Agent contains `rdagent/`, `web/`, `docs/`, `requirements/`, `test/`, and MIT `LICENSE`.
- Reusable components:
  - `rdagent/components/workflow/rd_loop.py`
  - `rdagent/core/proposal.py`
  - `rdagent/core/experiment.py`
  - `rdagent/core/scenario.py`
  - `rdagent/core/knowledge_base.py`
  - `web/src/views/ResultPage.vue`
  - `web/src/components/research.vue`
- Adapter locations in QNA:
  - `quant_nanggroe/engine/agentic/rdagent_loop.py`
  - `quant_nanggroe/engine/factors/rdagent_factor_adapter.py`
  - optional: `dashboard/src/components/terminal/panels/RDAgentPanel.tsx`
- Coupling risks:
  - strong Qlib/Docker/Linux coupling in RD-Agent quant scenario,
  - large prompt/config files,
  - different lifecycle assumptions.
- Mitigation: adapter-only reuse, core-only imports, fail-closed missing deps, no docker/qlib imports, QNA-owned configs and UI.

---

## 11. Implementation Notes — Status: COMPLETED

**Delivered files:**

- `quant_nanggroe/engine/agentic/rdagent_loop.py` — QNA-owned research-development
  loop skeleton. Owns its own prompt/config (via `RDAgentConfig`, QNA-owned, not
  RD-Agent's) and operates on QNA-native data structures only.
- `quant_nanggroe/engine/factors/rdagent_factor_adapter.py` — adapter translating
  a QNA factor candidate (name, expression/formula string, parameters) into the
  RD-Agent proposal/experiment shape and back. Adapter-only.
- `quant_nanggroe/engine/agentic/tests/__init__.py` — test package marker.
- `quant_nanggroe/engine/agentic/tests/test_rdagent_loop.py` — loop tests.
- `quant_nanggroe/engine/factors/tests/__init__.py` — test package marker.
- `quant_nanggroe/engine/factors/tests/test_rdagent_factor_adapter.py` — factor
  adapter tests.

**Adapter shape:**

- `RDAgentLoop` exposes `propose()`, `experiment()`, `learn()` operating on
  QNA-native `FactorCandidate` / `LoopStepResult` / `LoopState` dataclasses.
  `run(iterations)` sequences propose -> experiment -> learn and raises
  `RDAgentLoopError` on any step failure (fail-closed; no silent continuation).
- `RDAgentFactorAdapter` exposes `to_proposal()`, `to_experiment_input()`,
  `from_proposal()`, `from_experiment_output()`, `translate_batch()`, and a
  rdagent-gated `submit_to_rdagent()` hook.
- `RDAgentConfig` (pre-existing `rdagent_conf.py`) carries QNA-owned settings
  behind the `QNA_RDAGENT_ENABLED=1` env gate.

**Fail-closed behavior:**

- No `rdagent` import at module load in either adapter. The `rdagent` package is
  imported lazily inside `require_rdagent()` (one per module), called by the
  loop steps and the submit hook.
- `require_rdagent()` raises a typed error (`RDAgentLoopError` /
  `RDAgentFactorAdapterError`) naming the missing package.
- Every loop step returns a `LoopStepResult` sentinel with `ok=False` plus a
  `reasoning` string on failure — never a silent fallback. Empty candidate lists
  and empty experiment results are rejected before the rdagent gate.
- The factor adapter raises `RDAgentFactorAdapterError` on empty/invalid factor
  definitions (empty name/expression, non-dict experiment output, missing
  factor keys, empty batch).

**Test results (Python 3.14.6, pytest 9.1.1; `rdagent` NOT installed):**

- `python -m py_compile` both modules: OK.
- `pytest quant_nanggroe/engine/agentic/tests/ quant_nanggroe/engine/factors/tests/ -q`
  -> **41 passed** (14 pre-existing adapter-contract tests in
  `test_rdagent_adapters.py`, 13 in `test_rdagent_loop.py`, 14 in
  `test_rdagent_factor_adapter.py`).
- Covered: `require_rdagent` raises when unavailable; propose/experiment/learn
  fail-closed behavior (rdagent-unavailable, empty input, invalid candidate);
  loop step sequencing (propose -> experiment -> learn, `run()` raises on
  failure and completes a full cycle); valid factor translation (to proposal,
  to experiment input, round-trips); invalid/empty factor fail-closed; missing
  rdagent fail-closed.

**Coupling compliance:** adapter-only reuse; no RD-Agent code drops; no
`rdagent.scenarios.qlib.*` or `rdagent.utils.qlib.*` imports; no `qlib`,
`docker`, or Linux-only shell dependencies introduced.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
