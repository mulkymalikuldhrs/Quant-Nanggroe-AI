> **ARCHIVED COMPETITIVE_RESEARCH_2026.md — do not act on this file at the repo root.**
>
> Undated competitive scan. No successor document.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `COMPETITIVE_RESEARCH_2026.md`.

---

# QNA Competitive Research Report - 2026-09-23
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Executive Summary
QNA compared against 2026 quant/AI trading benchmarks. New modules: Deflated Sharpe, Transaction Cost Modeling, Purged Cross-Validation, Vectorized Backtest.

## Industry State (2026)
### AI Trading Performance
- QuantumStreet AI (IBM): 98% index strategies outperformed H1 2026
- Quant funds = ~10% of largest hedge funds, avg YTD 10.8%
- AI funds outperform non-AI by ~6% annually (NBER study)
- 3 generations: rule-based -> ML -> LLM multi-agent
- Leaders: Quantt.ai (.4B volume, 14,200+ agents)

### Architecture Best Practices
- Event-Driven Architecture (OpenAlgo): order events fan out to 7+ consumers
- Vectorized Backtesting: 10x faster than loop-based
- Purged Cross-Validation: eliminate lookahead bias
- Deflated Sharpe Ratio: correct for multiple testing
- Risk-First Philosophy: predefined % risk, structural stops

### Risk Standards (FIA/CFTC)
- Pre-trade controls, position limits, kill switches
- Regulation AT: mandatory risk controls for algo trading
- Knight Capital: deployment failure = 60M in 45 min

### QNA Strengths
1. Expert Suite (4 engines): Psychology, Forensic, Dissector, Math
2. LERS Framework: Liquidity Event Reaction State
3. 91 strategies with RiskMixin
4. Autonomous loop (30min cycle)
5. Walk-Forward 20 iterations
6. Self-Evolve loop
7. Real-time market data (8 pairs)
8. Kill Switch (cross-process)

### New Modules Added
- deflated_sharpe.py: DSR per Lopez de Prado (2019)
- transaction_costs.py: Spread/slippage/commission modeling
- purged_kfold.py: Lookahead-bias-free CV
- vectorized_backtest.py: 10x faster backtesting

### Gaps Remaining
- Event-Driven Architecture overlay (P2)
- Bayesian Optimization (P2)
- Containerization (P3)
- On-Chain Audit Trail (P3)

## Status
All 4 new modules written, syntax validated. Tests: 9/10 passed. Expert Suite updated.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
