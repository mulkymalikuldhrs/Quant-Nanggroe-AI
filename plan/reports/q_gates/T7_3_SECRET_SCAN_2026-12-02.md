# T7.3 — secret scan: current tree clean, git history compromised (2026-12-02)

Status: **T7.3 BLOCKED — founder action required (credential rotation + history decision).**

Scanner: gitleaks 8.28.0 (downloaded to `%TEMP%\gitleaks-bin`, not committed).
Branch `reconstruct_rust`, base HEAD `faa0fd9c`.

## Results

| Scan | Command | Findings |
|---|---|---|
| Working tree | `gitleaks detect --no-git --source .` | 173, **all under `.venv/`** (vendored ccxt/numpy fixtures). Zero in project files. |
| Git history | `gitleaks detect --source .` | 949 across 1,497 commits |

History distribution (top): `audit/gitleaks_report.json` 784 (a prior scan artifact
committed into the tree, deleted since), `.audit_all_remaining.txt` 31,
`.hermes/desktop-attachments/credentials.md.txt` 28, `session.md` 16,
`plan/reports/q_gates/Q8_WAVE_GATE_2026-11-26.md` 8, k8s manifests 6+6+3,
`.env.example` 3, `.env` 2.

## Classification

### Critical — real credentials committed, must be rotated

| Commit | Path | Evidence |
|---|---|---|
| `3dbb5235` | `.env` lines 9,12 | High-entropy 44- and 48-char values (`QNAI_ENCRYPTION_KEY` and an API key). Not placeholders. |
| `3dbb5235` | `dashboard/.env.local` line 1 | Same 48-char value as `.env`. |
| `576c403e` | `.hermes/desktop-attachments/credentials.md.txt` | 28 findings: provider-prefixed GitHub PATs (`ghp_`, `github_pat_`), HuggingFace (`hf_`), Groq (`gsk_`), OpenAI-style (`sk-`), Stripe-style (`sk_l`), Notion (`ntn_`), plus a 717-char JWT. Not placeholders. |
| `1a47cdb6`, `af17ff45` | `config/freqtrade.json` line 24 | `jwt_secret_key`, 22 chars, not a placeholder. |
| working tree | `scripts/qna-watchdog.py` line 85 | Alpha Vantage API key hardcoded as an environment fallback (16 chars). **Removed in this change**: the script now requires `QNAI_ALPHA_VANTAGE_API_KEY` and returns `False` when absent. Key must still be rotated because it was in the tree. |
| `20fc7ade` | `CANONICAL.md` lines 526–527, `session.md` lines 10848–11428 | The same 44- and 48-char `.env` values copied into policy documentation and a session log. |
| `267976c7` | `session.md` lines 7316–7317 | Two GitHub fine-grained PATs. |
| `4abb282e` | `session.md` lines 5024–5544 | 64-char key plus `qna-e8…` API keys. |
| `5c25dd96`, `a0b2d8b1` | `plan/EXNESS_BROKER_INTEGRATION_PLAN.md` line 16 | 70-char `exnsk-…` broker API key. |
| `540c746d`, `576c403e` | `quant_nanggroe/providers/data_manager.py` line 62 | 32-char provider API key. |

The values are deliberately not reproduced here. Any rotation invalidates the
history copy; until rotation, the history copy is live if the repository or any
fork/bundle was exposed.

### False positives — safe to allowlist

- `k8s-deployment.yaml` and `packages/agentic-legacy/k8s-deployment.yaml`:
  base64 `data:` values decode to `change-me-secret` and `your-secret-key`.
- `.env.example`, `packages/hermes-quant/config/.env.example`: variable names
  without secret values.
- `tests/*`: fabricated constants (`API_KEY = "..."`, `MOCK_PRIVATE_KEY`,
  `FAKE_TOKEN`) used by negative-control tests.
- `audit/gitleaks_report.json`, `.audit_*`, `session.md`, plan/report quotes:
  scanner output and audit notes quoting findings, not live application config.
- `.venv/`: vendored dependency test fixtures (ccxt/numpy); never committed
  source.

## Required founder actions (not executable by the agent)

1. **Rotate** every credential referenced by `.env`, `dashboard/.env.local`,
   `.hermes/desktop-attachments/credentials.md.txt`, and
   `config/freqtrade.json` at the commits above: GitHub PATs, HuggingFace,
   Groq, OpenAI-style, Stripe-style, Notion, JWT signing secret, and any other
   provider key in that file.
2. Decide whether to scrub history. `git filter-repo --path .env --path
   .hermes/... --invert-paths` plus a force-push is destructive, rewrites every
   clone, and is prohibited without explicit founder approval.
3. Confirm whether this repository (or a push/fork of it) was ever public.

## CI mirror state

`bash scripts/ci_local.sh` exits 1 at the Mypy step: `mypy quant_nanggroe/` reports
**5,704 errors in 700 files** under `[tool.mypy] strict = true`. This is
pre-existing typing debt, not introduced by this change; `ruff check .` passes.
The script also runs `gitleaks detect` (history), which cannot pass until the
critical history rows above are rotated/scrubbed. CI cannot be green before the
founder decides on (a) credential rotation and (b) either a typing remediation
program or an explicit legacy-exclusion policy.

## Follow-up (after rotation)

- Add `.gitleaks.toml` allowlisting only the false-positive classes above; never
  `.env` or `.hermes/`. **Created in this change** (vendored deps, generated
  scan output, fabricated test fixtures, k8s/`.env.example` placeholders,
  report quotes). It deliberately does not cover any critical row above.
- Re-run `gitleaks detect`; target 0 findings outside the allowlist.
- Only then can T7.3's "0 critical" checklist item be marked passed.

## Post-config scanner state

With `.gitleaks.toml`:

- Working tree (`--no-git`): **0 findings**.
- History: **78 findings**, down from 949. Remaining findings are the critical
  rows above (`.env` 2, credentials file 28, freqtrade 2, CANONICAL/session
  copies, broker/provider keys in docs) plus audit-report quotes. Rotation and
  the history decision are still required.

## Commands run

```text
gitleaks detect --no-git --no-banner --source . --report-format json
  -> 173 findings, all .venv/
gitleaks detect --no-banner --source . --report-format json
  -> 949 findings, 1497 commits
```
