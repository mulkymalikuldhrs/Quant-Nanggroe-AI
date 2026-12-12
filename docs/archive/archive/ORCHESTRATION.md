> **TIER 5 — read hearsay; measured state lives in [`TRUTH.md`](TRUTH.md).**

# ORCHESTRATION.md — two-agent split

Two autonomous agents are working this repo **concurrently**. Ownership is disjoint to
avoid edit collisions. Do not edit files owned by the other side.

## Ownership

| Area | Owner | Paths |
|---|---|---|
| Python backend | **opencode** (session `ses_000b3a5bcffeYz7YuCCvHVfOW3`) | `quant_nanggroe/`, `engine/`, `data/`, `scripts/`, `tests/`, `paper_state/`, repo-root `*.md` docs |
| Dashboard UI | **omp** (orchestrator) | `dashboard/src/**` only |

Exceptions:
- `dashboard/src/console.log(c))` — stray file created by a mistyped command, not real
  code. opencode may delete it. Nothing else under `dashboard/src` is opencode's.
- `hermes/autonomous_core.py` and `quant_nanggroe/data/account_ledger.json` were already
  dirty before this split. opencode owns them; omp leaves them alone.

## Rules for both sides

1. Never stage or commit the other side's files. `git add` explicit paths only — never
   `git add -A` / `git add .`.
2. Commit after each green phase, focused message. Never commit a red tree.
3. Do not rewrite the other's commits. No force push, no rebase across the other's work.
4. If a fix requires a file the other side owns, do not edit it — report it in the
   HANDOFF section below and keep going.

## HANDOFF

Append one line per cross-boundary item. Format:
`- <file> :: <what is needed> :: <why>`

<!-- opencode appends below this line -->

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
