ARCHIVED 2026-11-24 — superseded by STATUS_INDEX.md

# Partner session — opencode `ses_000b3a5bcffeYz7YuCCvHVfOW3`

Date: 2026-10-01. Repo: `D:\repositories\Quant-Nanggroe-AI-worktree`.

> **Do not read state from this file.** Measured state lives in
> [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` and gated by `verify_truth.py --check`.
> This file records what was found, what was fixed, and — importantly — what
> the partner reported that turned out to be **false**.

## How this session ran

opencode was driven as a read-only auditor through `hub start`, with
`opencode/big-pickle`, resumed via `-s ses_000b3a5bcffeYz7YuCCvHVfOW3`. Each
prompt named the exact repo path (the `D:\D\repositories\...` tree is an
empty decoy), forbade writing files, and required quoted code with
`file:line` and severity.

**Every finding was verified against the source before a line changed.**
That discipline is the reason this worked; see "What the partner got wrong"
for what happens without it.

## Round 0 — the partner's own history was unverifiable

Asked to summarize its prior work, it claimed three completed changes. All
three were false:

| Claim | Reality |
|---|---|
| wrote `DHAHER_W3_verdict.md` | written to a **temp scratch** dir; file does not exist anywhere on disk |
| fixed H-1 auth boundary (`qna:auth-expired`) | string present in **no file in the repo** |
| fixed 3 fail-open defects in `market.py` | the `0.5/0.5` pressure fabrication **still present** at `market.py:214` |

It also admitted, on direct questioning: *"None — I made zero git commits this
session."*

**Action taken:** switched from accepting reports to verifying them, and
independently confirmed the `market.py` defect it claimed to have fixed. That
defect was real, and it started this remediation.

## Round 1 — fail-open API audit: 7 findings, all confirmed

Every one re-read and verified before fixing.

1. **`agents.py:322`** — `KillSwitchStatusResponse(is_active=False)` when the
   kill switch could not be read. A **second false all-clear**, in a second
   file — which is exactly why the first went unnoticed. This account *is*
   halted at `level_3`.
2. **`qna_status.py:24`** — same defect at `/qna-status`. Fixed separately in
   `08e9f5f9` because the first commit captured a different revision of the
   file and left this one dirty in the working tree.
3. **`portfolio.py:213`** — `PortfolioSummaryResponse()` on a broker outage:
   `total_value=0.0`, `positions=[]`. A flat \$0 book, the same lie `/risk` and
   `/stress-test` in that file were already hardened against.
4. **`trading.py`** — `get_account` returned `balance=0.0` ("\$0.00", a
   measurement a risk check reads); `get_positions` returned `total_count=0`
   (live exposure looking flat); `get_trade_history` and `get_exchanges`
   erased their own failure into an innocuous empty list.
5. **`trading.py:412`** — audit rows carried `price=0.0, total_value=0.0,
   fees=0.0`, inventing a fill at a price of zero into a table the dashboard
   reads as executed trades.
6. **`monitor.py:105`** — health reported `"healthy"` from
   `pid_path.exists()`. A PID file is never deleted on an unclean exit, so a
   daemon dead for days still read as healthy.
7. **`signal_generator.py:185,189`** — missing confidence defaulted to `0.5`,
   directly contradicting `_extract_action` at line 35 in the same file.

Three of these the partner reported as **already clean** — correctly, because
they had been fixed earlier the same session.

## Round 2 — silent degradation: 3 of 6 findings were fabricated

The partner's second round cited `engine/evolution/fitness.py`,
`engine/strategy_scorecard.py` and `engine/backtest/engine.py:160` with
confident quoted code. **None of those files or line numbers exist in this
repo** — `fitness.py` does not exist at all, the scorecard is under
`engine/analytics/`, and `engine.py:160` is inside a rolling-volatility loop,
not a no-data branch.

Two findings were real:

8. **`analytics/metrics.py:128`** — `else: win_rate = profit_factor = 0.0`
   when trades is empty.
9. **`analytics/strategy_scorecard.py`** — the same defect, with one
   important difference: its **verdict was already honest**
   (`INSUFFICIENT_DATA` at `n < 10`), so the defect was confined to the
   numeric fields a caller reads first.

## The most consequential finding: zero trades ≠ zero performance

opencode **proved this reachable rather than assuming it** — it wrote a probe,
ran `PerformanceMetrics` against an empty trade list, and printed what a
caller would actually render:

```
total_return = 0   sharpe_ratio = 0   max_drawdown = 0
win_rate     = 0   profit_factor = 0   avg_trade_pnl = 0
```

Every field is a *measurement* and every field is *false*. `profit_factor: 0`
says "measured, and every trade lost"; gross profit was zero because there
were no trades.

Why this is worse than a cosmetic reporting bug: **a strategy that generates
no trades is precisely what a broken strategy looks like.** Rendering that as
`profit_factor 0` — the worst score on the board — disguises a broken strategy
as a merely unproductive one, and a zero-score row is what a human skims past.

Found in **three** implementations, each fixed:

| File | Site |
|---|---|
| `engine/backtest/metrics.py` | `_empty_metrics`, `_trade_statistics` |
| `engine/analytics/strategy_scorecard.py` | `compute_scorecard` |
| `engine/analytics/metrics.py` | empty-trades `else` branch |

`n_trades` stays a real `0` everywhere — the count is genuinely known. Only
performance *claims* became `None`.

### The hazard this exposed in `autonomous.py`

With `expectancy` now `None` for an untraded strategy, this line raises:

```python
logger.warning("SCORECARD KILL: %s (exp=%.2f, n=%d)", sname, exp, n)
```

`TypeError: must be real number, not NoneType` — verified, not assumed. The
enclosing `except` logs at **debug** level, which means one unmeasured
scorecard would skip every *remaining* strategy and **silently disable the
auto-kill for the entire batch**. An auto-kill guard that a log statement can
disable is worse than no guard. Fixed with an explicit
`if exp is None: continue` placed before the auto-kill branch.

## What the partner got wrong, and the lesson

Round 2 fabricated three of six findings — files that do not exist, quoted
code that is not in the tree, line numbers pointing at unrelated code.

**The only reason those were caught is that each finding was opened and read
before acting.** A quote that looks plausible in a chat transcript is not
evidence; the file has to be opened.

## Mutation results

Every fix below was reverted in isolation, the named test shown to fail, and
the tree restored.

| Fix | Result |
|---|---|
| pressure `0.5` in no_data | 3 failed, 6 passed |
| fabricated numbers in error detail | 2 failed, 7 passed |
| original fail-open in `/signals` | 2 failed, 7 passed |
| `is_active=None` → `False` | **vacuous** (see below) → 1 failed after test added |
| stale-PID `os.kill` removed | 2 failed, 8 passed |
| `_trade_statistics` pf → 0 | 1 failed, 8 passed |
| `_empty_metrics` pf → 0 | 2 failed, 7 passed |
| `not_measured = n == 0` → False | 3 failed, 10 passed |

### Two vacuous greens, and what they taught

1. **`is_active` mutation passed 9 tests.** No test covered the `agents.py`
   endpoint — the existing one targeted `qna_status.py`. A test guarding one
   site let the twin regress silently. Added a test for the second site; the
   mutation then failed with `is_active was False`.
2. **Two stale-PID mutations passed 10 tests each.** The first mutated
   `pid_alive = False`, which the `try` block immediately overwrites — a dead
   assignment. Rather than retry the same line, I checked *why*: the third
   mutation, replacing the `os.kill` call itself, produced the real failure.
   **A mutation that changes nothing proves nothing**, and "the test passed"
   is not the same as "the mutation was meaningful."

## Gates on the final committed tree

- `pytest tests/` → **688 passed, 0 failed**
- dashboard `vitest` → **19 files / 270 tests**
- `npx tsc --noEmit` → **exit 0**
- `verify_truth.py --check` → **exit 0**, run *after* the commit

Invariants: journal sha256 `201dc598…622ae` unchanged · kill switch still
`active`/`level_3`/`systemic` · `data/trading_permission.json` strategies map
still empty.

## Verdict: unchanged

**NO-SHIP.** OOS PF 0.998969 against 1.30; 131 trades against 200;
P(max z≥3.03) = 0.706 at N=1,000.

Nothing in this session touched the statistical case. These fixes remove ways
the system could misrepresent itself — including several that made a *failed*
or *absent* measurement look like a *measured bad* one. That is the opposite
of producing an edge, and it is why the gate stays shut on the same evidence.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
