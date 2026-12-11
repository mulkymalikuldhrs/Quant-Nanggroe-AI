# Wiring Blockers — 2026-12-10

> Evidence register, not a plan of record. Each item names the missing
> contract, not a workaround.

## 1. Research search endpoint — blocked on a genome contract

`quant_nanggroe/research/evolutionary_search.py` implements deterministic
numeric-genome search and returns every trial, but it takes a caller-supplied
`fitness_fn`. No route exists because there is no contract that maps a genome
to a strategy's parameters:

- `BacktestRequest` (`quant_nanggroe/api/schemas.py:210-221`) carries `symbol`,
  `strategy`, dates, capital, commission, slippage, and engine. It has no
  parameter map.
- `BacktestEngine.run` takes prices and signals; the signal generator is what
  would consume parameters, and no registered strategy declares a numeric
  parameter schema.

Exposing the search with a built-in analytic objective would produce numbers
that look like research but are not connected to any strategy or data —
fabrication. **Disposition: blocked.** Required first: a declared parameter
schema per strategy and a backtest path that accepts it. Then the route can
score a real signal series, and the trial table is evidence.

## 2. RD-Agent step endpoint — dependency absent

`quant_nanggroe/engine/agentic/rdagent_loop.py` is a QNA-owned loop whose public
steps call `require_rdagent()`. `importlib.util.find_spec("rdagent")` returns
`None` in the pinned venv, so every step returns `ok=False` with
`"rdagent package unavailable"`, and `run()` raises `RDAgentLoopError`.

An HTTP endpoint today would only translate that into a 503. That is honest but
adds no capability. **Disposition: blocked** until the `rdagent` extra is
installed and pinned; the loop itself must still be gated by
`QNA_RDAGENT_ENABLED=1` and must not execute generated code.

## 3. `FailoverDataProvider` — not a gap in the autonomous path

`quant_nanggroe/engine/agentic/autonomous.py:840-869` builds a
`DataProviderManager` and registers every importable provider; `_fetch_data`
(`:2657-2684`) uses it, logs a failure, and falls through to the MT5 broker
adapter. `quant_nanggroe/data/failover_provider.py` wraps providers with its own
circuit breaker, but the manager already owns provider selection and the MT5
fallback is the sanctioned primary for live symbols. Inserting a second
failover layer would duplicate the select/failover/cooldown policy.

**Disposition: no change.** If `DataProviderManager` is later shown to lack
per-provider cooldown, move the breaker into it rather than stacking wrappers.

## 4. `qna.py export` — already present

`qna.py` exposes categorized log export (`qna.py:1637-1685`) and the HTTP export
router is mounted (`quant_nanggroe/api/routes/export.py`). No gap found; do not
add a second export entry point.
