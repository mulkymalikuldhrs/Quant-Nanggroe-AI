# QNA Plan Consolidation Audit — 2026-11-26

**AUDIT — NOT A PLAN** — Evidence register, not an execution roadmap.  
Single active plan remains `plan/UNIFIED_MASTER_PLAN.md`; `plan/qna_plan.json` is the executable DAG.

---

## 1. Source inventory (all plan-like docs found)

| # | Path | Status | Lines | Primary scope | Absorbed in UNIFIED |
|---|------|--------|------|---------------|---------------------|
| 1 | `plan/UNIFIED_MASTER_PLAN.md` | **ACTIVE** | 1183 | Complete roadmap | — |
| 2 | `plan/qna_plan.json` | ACTIVE ledger | 148 tasks | Executable DAG | — |
| 3 | `docs/archive/archive/EXECUTION_PLAN.md` | Archived | 43 | Waves O0–O6 | §1, §3 |
| 4 | `docs/archive/archive/EXNESS_BROKER_INTEGRATION_PLAN.md` | Archived | 86 | Exness adapter | §27 |
| 5 | `docs/archive/archive/MASTER_PLAN.md` | Archived | 49 | AS-IS/TO-BE | §1, §2, §4 |
| 6 | `docs/archive/archive/MULTI_BROKER_MULTI_ACCOUNT_PLAN.md` | Archived | 67 | Multi-broker arch | §26 |
| 7 | `docs/archive/archive/NATIVE_GUI_PLAN.md` | Archived | 56 | PyQt6 GUI | §28 |
| 8 | `docs/archive/archive/QNA_AUTONOMOUS_HEDGE_FUND_ROADMAP.md` | Archived | 125 | 27 divisions, Phases 0–6 | §1, §7, §8 |
| 9 | `docs/archive/archive/SINGLE_MASTER_PLAN.md` | Archived | 223 | 23 sections | §1, §6.1 |
|10 | `docs/archive/archive/ORCHESTRATION_QNA_AUTONOMOUS.md` | Archived | 161 | Two-agent split | §29, §30 |
|11 | `docs/archive/archive/PLAN_TODO.md` | Archived | 485 | Waves W0–W10 + A–G | §1, ledger |
|12 | `docs/archive/archive/RENCANA_BARU.md` | Archived | 182 | Truth fixes | §1 |
|13 | `docs/archive/archive/CLEANUP_PLAN.md` | Archived | – | Tree classification | §1 Wave A |
|14 | `docs/archive/archive/SUPERSESSION_2026-11-24.md` | Archived | – | 38 docs retired | §34.7 |
|15 | `docs/archive/archive/ORCHESTRATION.md` | Archived | – | Two-agent split | §30 |
|16 | `docs/archive/archive/ARCHIVE_INDEX.md` | Archived | – | Index | §34 |
|17 | `docs/archive/archive/ARCHITECTURE.md` | **MISSING** | – | Claimed archived | §34.8.3 |
|18 | `plan/reports/GRAPHIFY_AUDIT.md` | Evidence | – | Graphify (d91046ea) | §34.2 |
|19 | `plan/reports/CONFLICT_REGISTER.md` | Evidence | – | 14 conflicts | §34.2 |
|20 | `plan/reports/STRATEGY_UI_RESEARCH.md` | Evidence | – | 175 families / 42 routes | §34.2 |
|21 | `plan/reports/SUBAGENT_BRIEFS.md` | Archived | – | Subagent briefs | §29, §30 |
|22 | `docs/INTEGRATION_EXECUTION_PLAN.md` | Archived 2026-11-26 | 59 | E: repo integrations P0–P5 | §34.4 |
|23 | `docs/KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md` | Archived 2026-11-26 | 189 | Per-account kill switch | §26 + T16.3 |
|24 | `dashboard/UI_ROADMAP.md` | Archived 2026-11-26 | 184 | Web UI features 15 groups | §6.1/§28 (backlog) |
|25 | `local/reconcile-q0-q9-plan.md` | Archived 2026-11-26 | 34 | Q0–Q9 reconciliation | §§37–38 + ledger |
|26 | `docs/plan_02/QNA Prompt-1.md` | Abandoned | 1714 | Rust reconstruction session | **NOT ABSORBED** |
|27 | `archive/orphaned_v6.2/WAR_PLAN.md` | Moved → `docs/archive/archive/orphaned_v6.2/` | 180 | War plan 2026-07 | §34.1 (partial) |

External sources (D: drive, temp JSON) **unavailable** — recorded in §34.8 of UNIFIED.

---

## 2. Disposition of live non-archived plan docs

| Doc | Action | Rationale |
|-----|--------|-----------|
| `local/reconcile-q0-q9-plan.md` | **MOVED** → `docs/archive/archive/consolidated-2026-11-26/` + banner | Superseded by UNIFIED §§37–38 & ledger |
| `docs/plan_02/QNA Prompt-1.md` | **MOVED** → archive + banner | Abandoned session input; never active |
| `docs/INTEGRATION_EXECUTION_PLAN.md` | **MOVED** → archive + banner | P0 done; P1 external integrations (QuantDinger, QuantMuse, QLib, RD-Agent, FinancePy) absorbed as “future adoption items” |
| `docs/KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md` | **MOVED** → archive + absorbed into §26 + ledger T16.3 | Per-account kill switch not implemented; safety-critical for multi-account |
| `dashboard/UI_ROADMAP.md` | **MOVED** → archive + banner | Feature backlog for web UI; not a master plan. Summary in §28 (GUI)/§6.1 |
| `archive/orphaned_v6.2/WAR_PLAN.md` | **MOVED** → `docs/archive/archive/orphaned_v6.2/` | Historical; outside `docs/` tree was the last stray |

**All moves** must be performed with manifest, backup, and reference updates (AGENTS, STATUS_INDEX, QNA_INTEGRATION_MASTER_PROMPT, UNIFIED §34).

---

## 3. Ledger coverage gaps (narrative in UNIFIED, no executable tasks)

| UNIFIED section | Narrative present | Ledger tasks | Gap |
|-----------------|-------------------|--------------|-----|
| §26 Broker Integrations — Multi-Broker / Multi-Account | Full | **Only Q2.3** (boundary checks) | 7 phases P0–P5 missing: auto-detect, broker factory, account ledger API, toggle, multi-account execution, autonomous evaluation |
| §27 Exness Broker Adapter | Full | **None** | 7 phases P0–P6: signing, host discovery, account discovery, trading endpoints, factory integration, UI toggle, tests |
| §28 Native GUI (PyQt6/PySide6) | Full | **None** | Scaffold, API client, 6 screens, honesty contract, tests |
| §30 Per-account kill switch (from `KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md`) | Not in UNIFIED | **None** | State v2, per-account map, three safety rules, tests |
| §34.8 External extraction reports (Wave D/E/F) | Missing | **None** | 4 files lost with D: drive |
| Graphify audit (d91046ea) | Stale vs HEAD 9ecd84b | **None** | Rebuild required |

---

## 4. New task proposals (to close gaps)

Wave **W16 — Multi-broker, multi-account, native GUI** (blocked, 9 tasks):

| ID | Title | Write scope (key files) | Blocked reason |
|----|-------|--------------------------|----------------|
| T16.1 | Broker abstraction + account discovery/ledger (MT5 + factory) | `exchange/base.py`, `exchange/mt5_broker.py`, `exchange/factory.py`, `engine/execution/account_discovery.py`, `engine/execution/account_ledger.py`, `tests/test_broker_accounts.py` | Not started |
| T16.2 | Account toggle API + dashboard account page | `api/routes/accounts.py`, `dashboard/src/app/accounts/page.tsx`, `dashboard/src/lib/api.ts`, `tests/test_account_toggle_api.py` | Not started |
| T16.3 | Per-account kill switch (state v2, scoped rules) | `engine/risk/kill_switch.py`, `engine/risk/account_policy.py`, `tests/test_kill_switch_account_scope.py` | Partially implemented (equity keys done); scope rules missing |
| T16.4 | Multi-account execution routing + per-account risk + journal tagging | `engine/execution/manager.py`, `engine/execution/builder.py`, `engine/risk/manager.py`, `engine/journal_sync.py`, `tests/test_multi_account_execution.py` | Not started |
| T16.5 | Exness signing helper + host discovery (read-only, mocked) | `exchange/exness_broker.py`, `exchange/base.py`, `tests/test_exness_broker.py` | No credentials in CI; mocked tests only |
| T16.6 | Exness account discovery + ledger population (read-only) | `exchange/exness_broker.py`, `engine/execution/account_ledger.py`, `tests/test_exness_discovery.py` | Env-gated; no live calls |
| T16.7 | Exness order endpoints behind permission gate (negative control) | `exchange/exness_broker.py`, `engine/risk/trading_permission.py`, `tests/test_exness_orders_negative.py` | Capital NO-GO; must reject when not authorized |
| T16.8 | Native GUI scaffold + httpx API client | `gui/main.py`, `gui/client.py`, `gui/theme.qss`, `tests/test_gui_scaffold.py` | Not started |
| T16.9 | Native GUI six screens + honesty contract + pytest-qt | `gui/screens/*.py`, `tests/test_gui_screens.py` | Not started |

Wave **W17 — UI roadmap absorption** (optional, 2 tasks):

| ID | Title | Write scope |
|----|-------|--------------|
| T17.1 | Absorb `dashboard/UI_ROADMAP.md` feature groups into §6.1/§28 backlog | `plan/UNIFIED_MASTER_PLAN.md` §6.1, `docs/archive/archive/consolidated-2026-11-26/UI_ROADMAP.md` |
| T17.2 | Decompose top-5 UI groups into engineering tasks (if any) | `plan/qna_plan.json` new W17 tasks |

---

## 5. Founder decision recorded

> **Personal-use deployment**: Legal entity, licensing, investor relations, and external-capital gates (Q9.1–Q9.3) are **not applicable** for this deployment. They must not block research/engineering. **Capital safety and quantitative evidence gates remain**: live personal capital is NO-GO until CANONICAL.md admission gates pass and owner explicitly authorizes account and amount.

(Added to `AGENTS.md` §8.2)

---

## 6. Next actions (sequenced)

1. **Archive live plan docs** per §2 with manifest and reference updates (AGENTS line 15, STATUS_INDEX 669, QNA_INTEGRATION_MASTER_PROMPT 79, UNIFIED §34 table).
2. **Add W16 (9 tasks) + optional W17 (2 tasks)** to `plan/qna_plan.json` — backup first, then edit JSON with stable IDs, dependencies, blocked_reason, acceptance commands, negative controls, write scopes. Run `plan_lint.py` → must stay PASS.
3. **Rebuild Graphify** against HEAD (or record blocker if graphify unavailable).
4. **Q8.3 legitimate re-run** — decide limiter exemption vs reduced profile; regenerate `q8_load_report.json`.
5. **Execute W5, W9–W15** in dependency order; only stop for genuine safety/authority blockers.
6. **Re-generate TRUTH.md** (owner approval A1) and update readiness score.

---

## 7. Verification checklist for this audit

- [ ] All source docs enumerated and status assigned.
- [ ] No competing master plan remains outside `plan/UNIFIED_MASTER_PLAN.md`.
- [ ] Gaps mapped to concrete task proposals with write scopes.
- [ ] Founder personal-use decision captured and reflected in governance.
- [ ] Backups created before any edits (already done for AGENTS/UNIFIED/ledger).
- [ ] `plan_lint.py` PASS after ledger edits.

---

*Generated by QNA autonomous executor — 2026-11-26. Evidence only; not a plan.*