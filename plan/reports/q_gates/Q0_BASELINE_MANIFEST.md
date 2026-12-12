# Q0 Baseline Manifest

Generated: 2026-11-25T12:50:48Z (2026-11-25T19:50:48+0700)
Repository: `C:\qna_main`

## Identity

| Item | Value |
|---|---|
| Branch | `reconstruct_rust` |
| HEAD | `9ecd84bd6d819b77ecbcf584f00d3c6269db093d` |
| Upstream | `origin/reconstruct_rust` |
| Divergence (`origin/reconstruct_rust...HEAD`) | `0 0` — local and remote heads identical |
| Remotes | `origin` = `https://mulkymalikuldhr@gitlab.com/mulkymalikuldhr/Quant-Nanggroe-AI.git`; `codeberg` = `https://mulkymalikuldhr@codeberg.org/mulkymalikuldhr/Quant-Nanggroe-AI.git` |

Remote heads observed with `git ls-remote --heads origin` (exit 0):

| Branch | SHA |
|---|---|
| `reconstruct_rust` | `9ecd84bd6d819b77ecbcf584f00d3c6269db093d` |
| `main` | `dbf795d78995244e8da062d9b3bcc5152c9608f4` |
| `master` | `8651ef5a296790c452a79fc332d1585e2eac4b19` |
| `worktree-agent-a7102a5f425145c8c` | `3e4b0f4b64ee4aea932f80d73d8efad982e29483` |

Full remote list is captured in `plan/reports/q_gates/raw/Q0_identity.txt` if refreshed. The concurrent writer's raw capture may predate this manifest; this table is the current measurement.

## Working tree at freeze

- 17 modified tracked files, 25 untracked files (10 collapsed status entries), 113 ignored paths (140 total `git status --ignored --short` lines).
- `git diff --stat`: 17 files changed, 1052 insertions(+), 159 deletions(-).
- Full inventory: `plan/reports/q_gates/Q0_WORKTREE_INVENTORY.md`.
- All pre-existing changes and untracked files are preserved. No `git reset --hard`, `git clean`, mass move, deletion, or formatter has been run.

## Toolchain

| Tool | Version / state |
|---|---|
| `.venv/Scripts/python.exe` | Python 3.11.15 |
| Node | v26.4.0 |
| npm | 11.17.0 |
| rustc | absent (`command not found`) |
| cargo | absent (`command not found`) |
| uv | absent |
| git | present; remote `origin` reachable |
| MT5 terminal | `C:\Program Files\MetaTrader 5\terminal64.exe`, 122,877,008 bytes, 2026-11-24 23:40 |

## Safety and data state

| Item | State |
|---|---|
| `.env` | absent |
| `data/trading_permission.json` | present; `strategies` array length **0** |
| `data/kill_switch_state.json` | absent |
| Canonical journal | `quant_nanggroe/data/qna_trade_journal.db`, 81,920 bytes |
| Journal rows | 72 trades; 2 `outcome='unresolved'` |
| `data/agentic.db` | 11 tables; 9 agents, 5 knowledge entries, 3 workflows |
| `data/strategy_eval.db` | 70 `signal_outcomes` rows |
| Live/funded credentials | none accessed; no broker connection opened |

## Backup set

Path: `plan/reports/backups/q_plan_reconcile_2026-11-25/`

Files: `AGENTS.md`, `OMP_MASTER_PROMPT.md`, `OPENCODE_IMPLEMENTER_PROMPT.md`, `QNA_AUTONOMOUS_EXECUTION_CHARTER.md`, `README.md`, `UNIFIED_MASTER_PLAN.md`, `plan_lint.py`, `qna_plan.json`, `trading_permission.json`, `SHA256SUMS.txt`.

`sha256sum -c SHA256SUMS.txt` → all 9 files `OK`. Details: `Q0_BACKUP_VERIFY.md`.

## Gate evidence
- Gate: Q0
- Generated: 2026-11-25T12:50:48Z
- Commands: `git rev-parse HEAD`, `git ls-remote --heads origin`, `git rev-list --left-right --count origin/reconstruct_rust...HEAD`, `git status --short --branch`, `git diff --stat`, `sha256sum -c`; all exit 0 except the captured absence checks for `rustc`/`cargo`.
- Result: PASS
