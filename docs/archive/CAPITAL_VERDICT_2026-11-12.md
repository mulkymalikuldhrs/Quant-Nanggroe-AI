> **ARCHIVED 2026-12-02 — historical document; not current state.** Superseded because its figures are stale and its "single source of truth" claim conflicts with `TRUTH.md` precedence: it recorded 2 admitted strategies, a resolved tradable account, 904 journal rows, and `NO_STATE_FILE`; the current ledger and kill-switch schema differ. Current capital status is in `TRUTH.md` §Capital verdict and policy in `CANONICAL.md`. Retained as audit history only.

# Capital Verdict — 2026-11-12

**Dated verdict document. Historical record of the 2026-11-12 decision only.**
All measurements below are cited from `TRUTH.md` (generated 2026-11-11 19:04 UTC). This file adds no measurements of its own and is not a current source.

## Pointer policy

Every other document in this repository MUST point to this file (`docs/CAPITAL_VERDICT_2026-11-12.md`) for capital-deployment numbers instead of restating them. Restated numbers are hearsay. `TRUTH.md` remains the Tier-1 measured source; this file is the dated capital verdict derived from it.

## Gate state (from TRUTH.md §Capital verdict)

- Trading permission map: **2 strategy(ies) admitted** (`data/trading_permission.json`).
- Kill switch: **NO_STATE_FILE** (level `NO_STATE_FILE`, reason `NO_STATE_FILE`).
- MT5 account identity: **RESOLVED 2026-11-12** — tradable account `113901763` on `MetaQuotes-Demo` (set in `QNA_EXPECTED_ACCOUNT` / `QNA_TRADABLE_ACCOUNTS`). FundedElite `214157` remains hard-denied. `.env` login SET; live terminal now matches.
- `TRUTH.md` verdict line: "Admitted strategies exist, but live capital still requires account identity and v2 evidence; real capital remains NO-GO until those pass."

## Evidence bar (gate constants, not measurements)

Constants defined in `engine/risk/trading_permission.py`:

- `MIN_OOS_PROFIT_FACTOR` = 1.30
- `MIN_OOS_TRADES` = 200
- Accounting basis must be `net`.

## Out-of-sample profit factor, trade count, admitted strategies

- Admitted strategies: **2** (`TRUTH.md` §Capital verdict).
- Canonical journal profit factor (net basis, all rows): **1.201** over 904 rows (`TRUTH.md` §PnL). This is the canonical journal figure, not an out-of-sample figure.
- Canonical journal trade count: **904** rows (`TRUTH.md` §PnL).
- Out-of-sample profit factor: **not reported** in `TRUTH.md` (—).
- Out-of-sample trade count: **not reported** in `TRUTH.md` (—).

## Blocking reason

- MT5 account identity unresolved (`TRUTH.md` §Capital verdict).
- Best out-of-sample candidate below the 1.30 profit-factor / 200-trade bar (gate constants above).
- Kill switch in `NO_STATE_FILE` state (`TRUTH.md` §Capital verdict).
- 348 rows carry no exit evidence (`TRUTH.md` §PnL).

## Go/no-go decision

**NO-GO.** Real capital remains NO-GO until MT5 account identity is resolved and v2 out-of-sample evidence (profit factor ≥ 1.30, ≥ 200 trades, net basis) passes.
