ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# Research adoption log — 2026-10-04

> **Tier 5 — a claim, not a measurement.** Per
> [`docs/AUTHORITY.md`](AUTHORITY.md) every doc outside Tier 1 is an assertion
> until a command reproduces it. Every "adopted" row below carries the command
> that proves it ran. Read [`TRUTH.md`](../TRUTH.md) for measured state.

What was taken from three sources — the `E:` drive, the
`QuantScience_Archive` research notes, and the arXiv/Crossref literature — and,
more usefully, what was **rejected** and why.

---

## The headline

Three scout agents were dispatched to the sources and **all three failed to
serialize their reports** (504 upstream idle timeout at yield). Their findings
survived only in transcripts. Every claim below was therefore re-verified by
hand against the file or API before anything was adopted. Two claims from the
first scout were **false** and were withdrawn when checked:

- It reported "genuine Bailey/López de Prado implementations" of Deflated
  Sharpe and Combinatorial Purged CV. The files it cited contain neither; the
  DSR is in a different file it had read but not attributed.
- It listed Fincept's risk parity as a top adoption candidate. QNA already has
  HRP and ERC code, so adopting it would have been a duplicate.

Recording this because it is the reason the surviving items are trustworthy.

---

## Adopted

| # | What | From | Proof |
|---|---|---|---|
| 1 | **Real ERC solver** — equal risk contribution via SLSQP on the covariance matrix | `E:/Financial-Orchestrator/.../optimize_portfolio_weights.py:147-157` | QNA's function was named `erc_weights` but computed inverse-volatility. On 3 correlated assets: ERC risk-contribution spread **4.6e-07**, inverse-vol **1.6e-02**. |
| 2 | **`purge_bars` / `embargo_bars` in walk-forward** | `E:/.../advanced_cv.py:137-153` (purged K-fold), generalised | Verified: with `purge_bars=15` on daily bars, every train→test gap measured **16 days** (15 purged + 1 boundary). |
| 3 | **Fail-open → fail-visible on risk init** | Found by reading, not taken from a source | Captured log stream asserts WARNING on all three failure paths. |

Item 1 is the only true port. Items 2 and 3 came out of reading and are
recorded as originating here.

---

## Rejected, with the reason

| Candidate | Why not |
|---|---|
| Fincept risk parity | QNA already has HRP (`risk_parity_native.py:23`) and a covariance ERC solver. A duplicate. |
| `fiorch_engine` risk models | Self-labelled stubs. `algorithm.py:3187-3316` — mean-variance, Black-Litterman, VWAP execution and sector-exposure risk are all docstring-plus-`return 1/len(x)`. |
| `Analytics/portfolioManagement/*.py` | 12 files of pure docstring headers, zero code. |
| Fincept `agents/tools/*` | Fabricated output. `execution_tools.py:88-92` returns hardcoded dicts with `"impact_models_used": ["almarin_chriss","obizhaeva_wang","kyle"]` as **literal strings**, no model implemented. |
| FinRL GPM | Deep-learning architecture; torch is not installed and is only an optional extra in `pyproject.toml`. |
| EA31337-Libre | Does not compile. `classes/` and `strategies/` are uninitialised git submodules; `includes.h:26-49` includes ~10 headers that do not exist. Its own README says "not suitable for the real trading". |
| Ledoit-Wolf covariance shrinkage | Not present in FinRL (verified: zero matches for `ledoit`/`shrink`/`LedoitWolf`). Worth adding on its own merits; not adopted here. |
| Second Deflated Sharpe in `vbt_metrics.py:794` | Not the Bailey-López de Prado probability — it omits the expected-maximum term and the CDF, so it is not a probability at all. Two conflicting DSRs in one repo; only the `vbt_returns.py` version is the real one. |

---

## What QNA already has that the archive claimed it did not

The `QuantScience_Archive` §4.0 status matrix lists ~10 rows as **DONE**. At
least three are false on disk, and the two its *own* verification section marked
"✗ FALSE" were the two repeated as DONE:

- **Credentials quarantined** — `.qna-secrets/` does not exist; `.env` is still
  in the tree.
- **torch installed** — not installed; only an optional extra.
- **Dead code removed** — not removed; `archive/` is still on disk.

Meanwhile `TRUTH.md` reports permission `BLOCKED_ALL` with **0 strategies
adopted** and kill switch active at level 3. Not one §4.0 row reflects that.

Correctly rejected by the archive itself, and confirmed sound: consolidating the
three strategy registries would collapse walk-forward OOS history into a name
lookup, destroying the evidence `trading_permission.py` requires; and reviving
the deleted `RiskLimits` veto would recreate the split-brain its deletion fixed.

One live safety caveat found here that the archive does not mention:
`docs/TRACE_RISK.md` records the committee `RiskOfficer` as bypassable via
direct `execute_order`, and VaR/CVaR as needing feed. Those remain open.

---

## Literature consulted

- **Cederburg, O'Doherty, Wang & Yan (2020)**, *On the performance of
  volatility-managed portfolios*, **Journal of Financial Economics** 138(1):95-117.
  DOI `10.1016/j.jfineco.2020.04.015`. Peer-reviewed, 160 citations. This is the
  paper that **contested** the volatility-managed-portfolio result: scaling
  exposure to inverse variance does not reliably beat constant exposure once
  turnover and the resulting transaction costs are priced honestly. Relevant
  here because vol-targeting appeared as an adoption candidate from the `E:`
  scan — the honest read is that it is not free, and any adoption must charge
  the turnover.

SSRN's own site blocks automated fetch; DOI lookups resolve through Crossref
(`10.2139/ssrn.*`), which is how the above was confirmed.

**Not claimed:** no claim is made here about papers the scouts read but did not
verify, and none is presented as evidence.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
