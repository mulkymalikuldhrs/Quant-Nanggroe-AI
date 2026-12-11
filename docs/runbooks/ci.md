# CI runbook

Owner: engineering. Applies to `.github/workflows/ci.yml` and
`scripts/ci_local.sh`.

## Branches that gate a merge

`master` and `reconstruct_rust` are both push-triggered. `reconstruct_rust` is
the active reconstruction branch; a change that only runs on `master` does not
gate the branch people actually work on.

## What has to pass

| Job | Command | Why |
|---|---|---|
| Truth | `python scripts/verify_truth.py --check` | `TRUTH.md` is generated; a stale count is a false claim |
| Imports | `python scripts/check_imports.py` | an undefined name inside a package is a latent `ImportError` |
| Order path | `python scripts/order_send_gate.py` | only allowlisted adapters may call raw `order_send` |
| Ruff | `ruff check .` | lint |
| Mypy | `mypy quant_nanggroe/ --ignore-missing-imports` | types on the package |
| Secrets | `gitleaks` | no credential reaches history |
| Python tests | `pytest tests/ quant_nanggroe/tests/ --cov-fail-under=60 -x` | behaviour |
| Rust | **not built here** — the workspace moved to `C:/qna_rust`; run `cargo test --workspace` there when free disk ≥ 6.0 GB, then `python scripts/build_rust_risk.py` here | the Rust risk kernel is part of the safety boundary |
| Dashboard | `npm ci`, typecheck, vitest | the operator surface still compiles |
| Container smoke | `/health` must return **503** with `"trading_permitted": false` | capital is NO-GO — a `200` here is the failure |

The container check is a negative control, not a liveness probe. While capital
is NO-GO, a healthy process is expected to refuse trading. Do not "fix" the
smoke by making `/health` return 200; that would relabel a refusal as
readiness.

## Run the same gates locally

```bash
cd /c/qna_main
bash scripts/ci_local.sh
```

`ci_local.sh` pins `.venv/Scripts/python.exe` (or `.venv/bin/python`) instead
of whatever `python` is on `PATH`, and puts pytest's base temp outside the
worktree. The full suite must not run concurrently with another pytest
process.

Individual gates, when iterating:

```bash
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/verify_truth.py --check
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/check_imports.py
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/order_send_gate.py
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m ruff check .
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m mypy quant_nanggroe/ --ignore-missing-imports
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m pytest tests/ quant_nanggroe/tests/ -q -p no:cacheprovider
```

## Known CI/local differences

- CI installs with `pip install -e ".[dev,ml,data]"`; the repository standard is
  `uv sync`. This drift is intentional and recorded in the workflow comment.
- The `portfolio` extra (`PyPortfolioOpt`) is declared in `pyproject.toml` but
  is not installed by CI. The optimizer fails closed with an explicit
  `OptimizationError` when the package is absent; it is never silently assumed.
- The full `next build` stays local; CI runs typecheck and vitest only.

## When it goes red

1. Read the first failing gate, not the last.
2. Reproduce the single command above on the branch head.
3. If the failure is a deleted or renamed module, update the caller — do not
   restore dead code to make a test green.
4. If a safety gate refuses, do not weaken the gate. Add a negative control
   that proves the refusal and fix the input.
5. Record the command, exit code, and artifact path in the task ledger.

Never use live broker credentials, a funded account, or `QNA_LIVE_TRADING=1`
in CI or local gate runs.
