# Deterministic Coverage Revalidation — 2026-12-07

Status: **coverage closed, semantic review open, capital NO-GO**.
Repository: `C:/qna_main`, branch `reconstruct_rust`, HEAD `3a9b5db9`.
Supersedes nothing; it extends `docs/audit/FULL_FILE_AUDIT_2026-12-07.md` with a
fresh all-file pass after the audit tree grew.

## Why this pass exists

The earlier pass covered 2,801 tracked plus 110 untracked paths. The worktree now
contains 2,976 paths (`git ls-files --cached --others --exclude-standard`), so a
new deterministic pass was run rather than claiming the old counts still hold.
The 24-slice subagent audit was attempted and failed identically
(`503 no provider is available`); no subagent finding is claimed.

## Method

Command (from the repository root, live trading disabled):

```bash
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe .tmp/audit/scan.py
```

The scanner read every manifest path exactly once, recorded byte size and
SHA-256, decoded text, counted lines, and parsed every Python file with `ast`.
Structured files were separately parsed: 217 JSON/TOML/YAML candidates.

Manifest (retained as the machine record):
`plan/reports/QNA_FILE_AUDIT_2026-12-07/files_2026-12-07.jsonl`
SHA-256: `e3ee03883ab7379c84fd57b638dac7f2838eba23d72cd287fa831111c606874d`

## Result

| Measure | Result |
|---|---:|
| Manifest paths | 2,976 |
| Text | 2,949 |
| Binary | 27 |
| Missing / unreadable | 0 |
| Python AST parse errors | 0 |
| Structured files parsed | 217 |
| Structured parse defects found | 2 |
| Duplicate-content groups | 36 groups / 46 extra files |

Top-level distribution:

| Prefix | Files |
|---|---:|
| `quant_nanggroe/` | 1,100 |
| `plan/` | 538 |
| `tests/` | 295 |
| `docs/` | 249 |
| `dashboard/` | 227 |
| `scripts/` | 209 |
| `archive/` | 79 |
| `scratchpad/` | 51 |
| repository root | 42 |
| `rust/` | 39 |
| `.github/` | 28 |
| `data/` | 25 |
| `electron-app/` | 22 |
| `deploy/` | 21 |
| `gui/` | 14 |
| `assets/` | 12 |
| `config/` | 8 |
| `audit/` | 7 |
| `fedwatch/` | 7 |
| `temp_audit/` | 2 |

## Defects found and repaired

1. `deploy/platform/netlify.toml` declared `[functions]` and `[[functions]]` on
   the same key (invalid TOML) and targeted a removed `web_interface/` tree and
   a missing `build_static.py`. The file was retired and preserved verbatim
   under `docs/archive/deploy_legacy_agentic_ai_2026-12-07/`; it is not an
   active config, so the archived bytes still do not parse and are not used.
2. `.github/workflows/cto-watch.yml` embedded a multi-line commit message inside
   a YAML block scalar at column 0, making the workflow unparseable. Converted to
   repeated `-m` arguments; `yaml.safe_load` now parses it.
3. `plan/reports/QNA_FILE_AUDIT_2026-12-07/npm_audit_prod.json` was UTF-16 LE
   with a BOM. Transcoded to UTF-8 and parsed as JSON.
4. Ruff `I001` findings in `quant_nanggroe/api/routes/brokers.py`,
   `quant_nanggroe/engine/guardian/checks.py`, `scripts/fetch_forex_ohlcv.py`,
   and `tests/test_autonomous_wiring_fixes.py`. `ruff check --select I001`
   now passes for `quant_nanggroe`, `scripts`, and `tests`.

## What this does not prove

Every path was opened, hashed, decoded, and parsed. That is a mechanical
coverage proof, not line-by-line semantic review of ~842k text lines. The
semantic review concentrated on the money path, and its open items are recorded
in `plan/reports/QNA_FULL_AUDIT_2026-12-07/11_REMAINING_WORK.md`.

The 595 flag-bearing records are pattern candidates, not confirmed defects;
each class was adjudicated in the earlier report. In particular, the 29
`secret_assignment` files are environment placeholders or mapping indirection,
and `rust/app/src/original.rs` contains four deliberate startup `panic!` calls
for a failed fallback process, not `unimplemented!`/`todo!` placeholders.

Capital remains **NO-GO**. This pass changes no permission, risk limit, or
execution gate.
