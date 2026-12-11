# Q0 Backup Verification

Created: 2026-11-25T12:50:48Z
Backup: `plan/reports/backups/q_plan_reconcile_2026-11-25/`

## Files and SHA-256

| File | SHA-256 |
|---|---|
| `AGENTS.md` | `5c0f3ee88e14b11cfe58015170ee427b68dafa73afe38bbe5a614fddd66b283c` |
| `OMP_MASTER_PROMPT.md` | `ea5b0fc6b841cb199fbc3bcbbcf27fa67807ab019d516f313426bca276085e2f` |
| `OPENCODE_IMPLEMENTER_PROMPT.md` | `260e3b601b4a73d8bc390b88c048e5e204456c6f2c79edabf0906c9b12c782b7` |
| `QNA_AUTONOMOUS_EXECUTION_CHARTER.md` | `8a7cfc33331da2c3c7b3b1088b8a86167cec39055b6803759efe20bdabc02a54` |
| `README.md` | `96b775f77031d17888e72eec9205b2c70e290e20e0b7dd54d3e6382576fc4f22` |
| `UNIFIED_MASTER_PLAN.md` | `8b2713fb4bbb4f0b06ac3444ce82109cc57d075f4673594fcdae06713df4846b` |
| `plan_lint.py` | `8e988915c13805151b15bc9175c9262188e65628ed763b4eee500a8c1c7a836f` |
| `qna_plan.json` | `98753e493710bce25f23db9225233d8e916a49ba4a850f92d876d37865a802f9` |
| `trading_permission.json` | `c9262be6e8a8c11a03419b268bb78ee2769502cd87b49149b33998822817938c` |

`SHA256SUMS.txt` intentionally excludes itself. The first manifest attempt included its own prior hash; it was regenerated before verification. This is recorded so the verification is reproducible, not silently corrected.

## Verification

```
cd plan/reports/backups/q_plan_reconcile_2026-11-25
sha256sum -c SHA256SUMS.txt
```

Observed output (exit 0):

```
AGENTS.md: OK
OMP_MASTER_PROMPT.md: OK
OPENCODE_IMPLEMENTER_PROMPT.md: OK
QNA_AUTONOMOUS_EXECUTION_CHARTER.md: OK
README.md: OK
UNIFIED_MASTER_PLAN.md: OK
plan_lint.py: OK
qna_plan.json: OK
trading_permission.json: OK
```

Run from the backup directory because the manifest uses basenames. Running it from the repository root fails with `FAILED open or read` for every entry; that is a path error, not a checksum mismatch.

## Prior backup sets

- `plan/reports/backups/q0_2026-11-25/manifest.sha256` — verifies 7/7 from the repository root, exit 0. Contains `qna_plan_pre_q_reconcile_2026-11-25.json` (`179f6895…`).
- `plan/reports/backups/qgate_2026-11-25/SHA256SUMS.txt` — verifies 8/10 from its directory, exit 1: `agent_prompts/OMP_MASTER_PROMPT.md` and `agent_prompts/OPENCODE_IMPLEMENTER_PROMPT.md` are listed but absent. The new backup includes both, closing that gap. The pre-existing incompleteness is preserved and disclosed; no file was fabricated to make the old manifest pass.

## Scope

Contains only text/config files and the permission snapshot. It does not contain credentials, `.env`, journals, market data, or databases. Restore is copy-back from this directory; no database restore is claimed.

## Gate evidence
- Gate: Q0
- Generated: 2026-11-25T12:50:48Z
- Commands: `sha256sum`, `sha256sum -c SHA256SUMS.txt` (new backup, exit 0); prior `q0` manifest (exit 0); prior `qgate` manifest (exit 1, two missing listed files)
- Result: PASS
