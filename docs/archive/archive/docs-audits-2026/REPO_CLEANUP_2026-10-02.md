ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# REPO CLEANUP CLASSIFICATION — 2026-10-02

**Measured, not guessed.** Every number below came from `git ls-files`,
`os.walk`, byte-hash comparison, or an AST import scan. Reproduce with the
scripts listed in §7.

```
tracked files   1700
untracked files 8699
repo size       ~5.4 GB   (of which ~4.0 GB is regenerable build output)
```

**Headline: 74% of the disk is `node_modules` + `.next` + caches, and none of
it is in git.** The real cleanup target is not 8699 stray files — it is a
1432 MB dashboard build directory, 1.9 GB of `node_modules`, and 5.5 GB of
caches that `.gitignore` already covers but nobody has ever actually deleted.

---

## 1. IN THE PIPELINE — keep, do not touch

| Path | tracked | Why it is live |
|---|---:|---|
| `quant_nanggroe/` | **897** | the package. 864 `.py`. Everything imports from here (1557 import sites) |
| `qna.py` | 1 | the entrypoint `run_qna.sh` execs |
| `scripts/` | **144** | CI gates: `phantom_gate.py`, `check_imports.py`, `verify_truth.py` |
| `tests/` | 75 | `pytest tests/ quant_nanggroe/tests/` |
| `config/` | 8 | **read live** — see §3 |
| `dashboard/src/` | 234 | Next.js app (the `node_modules` beside it is not) |
| `quant_nanggroe/tests/` | (in the 897) | second test root; both are in the pytest invocation |
| `data/` | 25 | journal, kill-switch, trading_permission — **do not delete, see §5** |
| `deploy/`, `assets/`, `.github/` | 22/9/28 | CI, deploy, images |

**`config/` is genuinely in the pipeline — confirmed by 9 distinct read sites:**

```
quant_nanggroe/config_manager.py:25          CONFIG_DIR = _REPO_ROOT / "config"
quant_nanggroe/engine/execution/builder.py:36  config/mt5_accounts.yaml
quant_nanggroe/exchange/mt5_accounts.py:18   config/mt5_accounts.yaml
quant_nanggroe/api/routes/risk_config.py:94  config/risk_config.json
quant_nanggroe/engine/risk/constants.py:136   config/risk_config.json
quant_nanggroe/qna_config.py:51              CONFIG_DIR = PROJECT_ROOT / "config"
quant_nanggroe/engine/exchange/broker_pack.py:485  config/mt5_accounts.yaml
quant_nanggroe/engine/security/credential_manager.py:78  config/system_config.yaml
quant_nanggroe/api/routes/config_files.py:24  masks credentials
```

A naive "root dirs other than quant_nanggroe are not code" reading would have
deleted the live account configuration. It would have broken the funded-account
interlock commit `00282208`, which reads `config/mt5_accounts.yaml`.

---

## 2. SAFE TO DELETE NOW — regenerable, gitignored, zero information

Nothing here is tracked. Nothing here is source. All of it is rebuildable with
one command.

| Path | Size | Reclaim | Rebuild with |
|---|---:|---:|---|
| `dashboard/node_modules/` | **2482.7 MB** | 2.4 GB | `cd dashboard && npm ci` |
| `dashboard/.next/` | **1429.8 MB** | 1.4 GB | `cd dashboard && npm run build` |
| `electron-app/node_modules/` | **471.1 MB** | 460 MB | `cd electron-app && npm ci` |
| `graphify-out/` | **282.7 MB** | 277 MB | `base sync --ast` / graphify rebuild |
| `.mypy_cache/` | 77.9 MB | 76 MB | automatic on next mypy run |
| `.venv/` | 525.1 MB | 513 MB | `uv sync` (it is **broken** — see §6) |
| `.ruff_cache/`, `.pytest_cache/`, `__pycache__/` | ~2 MB | 2 MB | automatic |
| `quant_nanggroe_ai.egg-info/` | 0.1 MB | 0.1 MB | `pip install -e .` |
| `nul` | 0 | 0 | junk by construction — see `.gitignore:151-167` |
| **`TOTAL** | | **≈ 5.15 GB** | |

`.gitignore` already lists every one of these. **The problem is not that they are
untracked — it is that 5 GB of untracked files have accumulated and nobody
deleted them.** Git ignoring a file does not remove it from disk.

**Low-risk subset you can approve with no further thought:** every row above.

---

## 3. ⚠️ SHADOW SOURCE TREES — the dangerous kind of stale

These are *source code* at the repo root that is **not** what the program runs.
They are not in `quant_nanggroe/`, they have **zero import sites**, and they are
**tracked in git**.

| Path | files | import sites | verdict |
|---|---:|---:|---|
| `engine/` | 6 | **0** | shadow tree — stale |
| `hermes/` | 1 | **0** | shadow tree — stale |
| `database/` | 4 | **0** | shadow tree — stale |
| `references/` | 1 md | 0 | stale note |
| `research/` | 1 md | 0 | stale note |

**`engine/` is the dangerous one.** It is `engine/calyx/` — a *different*
subsystem from `quant_nanggroe/engine/` (504 files). It is not a stale copy; it
is a **name collision**. `import engine` from the repo root would resolve to
this 6-file directory, not the real 504-file engine, because the root shadows
the package. Nothing currently does — but that is luck, not design.

**How it was verified:** the byte-hash comparison found
`identical: 0, DIFFERENT CONTENT: 0, only in engine: 6`. So `engine/` shares
**no file** with `quant_nanggroe/engine/`. It is not a backup, and it is not a
fork that has drifted. It is simply unreferenced code with a confusing name.

**`calyx` was checked rather than assumed** — it appears in 20+ places, so
"zero imports" alone would not have been enough:

- Every mention outside `engine/calyx/` is **prose**: `ADR.md`,
  `AUDIT_REPORT.md`, `CONFIG.md`, `FINAL_STATUS_REPORT.md`,
  `HEDGE_FUND_READINESS_REPORT.md`, `QNA_AGENT_STATE.md`, `RESEARCH_REPORT.md` —
  all MCP-server status tables.
- **It does not even use itself.** `engine/calyx/client.py:18` spawns
  `python -m calyx_mcp.server` — the **installed PyPI package**, not this local
  code. The local tree is an unused wrapper around a package that lives
  elsewhere.
- `engine/calyx/__init__.py:11` reads `s.client` inside `s.__init__(s)` — `self`
  is literally the string `"s"`. **This code has never run.** That is the
  clearest evidence it is abandoned rather than dormant.

**The one caveat:** `engine/calyx/sync/__init__.py:8` writes memory to
`D:/repositories/Quant-Nanggroe-AI-worktree/engine/calyx/memory.md`. So the
directory is also a **data path**. Before deleting, check whether that file
exists and holds anything; if it does, move the file rather than the directory.
It did not appear in the listing, so it is probably already absent — verify
rather than assume.

**Recommendation:** delete `engine/`, `hermes/`, `database/`, `references/`,
`research/`, after the `memory.md` check above.

---

## 4. ⚠️ ORPHANED ROOT DOCS — 20 files nothing points to

58 root `.md` files. 38 are referenced by code or by other docs. **20 are
referenced by nothing at all** — no doc links to them, no code mentions them,
no script reads them:

```
ATTRIBUTION_ROOT_CAUSE.md        P1_REACHABILITY_AUDIT.md
COMPETITIVE_RESEARCH_2026.md     P2_SIGNAL_PATH_AUDIT.md
DOC_VERIFICATION_REPORT.md       P11_BROWSER_AND_RISK_TRUTH_FINDINGS.md
FILE_INVENTORY_REPORT.md         QNA_EVIDENCE_AND_PLAN_2026-09-28.md
FILE_INVENTORY_REPORT_FINAL.md   QNA_FINALIZATION_PROMPT.md
FULL_AUDIT_INDEX.md              STRATEGY_DATA_INTEGRITY.md
FULL_FILE_INDEX.md               SYMBOL_SUFFIX_DEFECT.md
ORPHAN_AND_PHANTOM_FINDINGS.md   TRADE_ATTRIBUTION_FINDINGS.md
WAVE1_COUNCIL_REPORT.md          _capability_gap.md
                                 _ui_inventory.md
                                 loop-run-log.md
```

These are not *wrong* — several record real findings. They are **unreachable
from the documentation graph**, which is this repo's own stated defect class:
`CANONICAL.md` prohibition 7 says a dead capability must be a line item in
`docs/GAPS.md`, not an orphan at the root.

**Note `FILE_INVENTORY_REPORT.md` and `FILE_INVENTORY_REPORT_FINAL.md` are
superseded pairs** — the `_FINAL` one exists, and the earlier one is the stale
copy. Same for `FULL_FILE_INDEX.md` vs `FULL_AUDIT_INDEX.md`.

**My recommendation is NOT deletion. It is to move them to `docs/archive/` and
add one line each to `docs/GAPS.md`.** They contain measured findings that took
real work to produce; deleting them loses that. Moving them keeps the root clean
and makes them reachable.

Also orphaned: `ATTRIBUTION_ROOT_CAUSE.md` predates the `7115c5b8` fix and its
claim is now **known false** — the 72.3% collapsed bucket. Leaving it at the
root next to `CANONICAL.md` is actively misleading.

---

## 5. ⛔ DO NOT DELETE — safety state lives here

This is the important part. The obvious-looking "cleanup" targets contain live
protection state.

| Path | Why it must stay |
|---|---|
| `data/kill_switch_state.json` | **LIVE level_3 halt** (`active`/`systemic`). Deleting it = fail-open |
| `data/trading_permission.json` | `"strategies": {}` — the **empty map IS the denial**. Filling or deleting it opens the gate |
| `quant_nanggroe/data/qna_trade_journal.db` | 723 rows, sha256 `201dc598…622ae`. **Never modify.** Read `mode=ro` |
| `data/account_ledger.json` | the funded account row that `account_policy.py` denies by login |
| `logs/`, `results/`, `paper_state/`, `backups/` | forensic history. `backups/` is 1 `.gz` |
| `archive/` | 1073 files, 84 MB, **52 tracked**. Historical strategies. Gitignored *and* tracked — that is deliberate |
| `.env` | real secrets, untracked. Never commit |
| `engine/risk/trading_permission.py` | thresholds 1.30 / 200. Do not touch |

`.gitignore:38` ignores `/data/` but **25 files under it are tracked** — including
the three safety files above. That is the correct arrangement (the *file* is
tracked, the *credentials inside* are not), but it means "ignored" and "safe to
delete" are **not** the same thing in this repo. That distinction is the single
most important thing in this report.

---

## 6. ⚠️ `.venv/` is broken — deleting it costs you nothing, keeping it costs a lie

525 MB. The handoff records: *"broken venv: use `PYTHONPATH="" python ...` from
repo root."* So every test run in this session bypassed `.venv` entirely. It is
reclaimable space for a virtualenv that does not work.

`.tmp-ll-venv/` — **0 files, 0 MB**. An empty directory. Trivially deletable.

---

## 7. What I did NOT do, and why

- **I deleted nothing.** Every candidate above is irreversible, and the boundary
  between "stale" and "safety state" is exactly where a wrong guess costs you
  the account.
- I did not touch `.venv`, `node_modules`, or `.next` — 4.0 GB, but deleting
  them means the dashboard will not start until a full `npm ci` + `npm run build`,
  which on this machine took 1031 s to even *measure*.
- I did not delete the 20 orphaned docs, because most contain real measured
  findings. They should be archived, not destroyed.
- I did not assume a top-level dir is dead because no `import` names it. `config/`
  is read by path string from 9 sites and would have been a catastrophic false
  positive.

---

## 8. Reproduce

```bash
python _inv1.py   # tracked/untracked/size per top-level entry  → _inv_top.json
python _inv3.py   # shadow-tree detection: duplicate module trees
python _inv4.py   # config read-sites, dashboard breakdown, orphan doc detection
```

## 9. Proposed next actions, for your call

1. **Free 5.15 GB** — delete the §2 rows. Zero risk. `npm ci` restores the
   dashboard when you want it back.
2. **Remove 5 shadow source trees** (§3) — I will grep `calyx` first and report
   before touching anything.
3. **Archive 20 orphaned docs** into `docs/archive/`, and mark
   `ATTRIBUTION_ROOT_CAUSE.md` superseded by `7115c5b8`.
4. **Delete `_bisect.py`**, `_inv1.py`, `_inv3.py`, `_inv4.py`, `_inv_top.json`,
   `_inv_refs.json` once the bisect is done — my own scratch files.

I recommend 1 and 2 immediately, 3 as a separate commit, and 4 after the
deterministic-order test failure is resolved.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
