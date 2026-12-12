# QNA Final Architecture

Status: target architecture with explicit implementation status. This document
defines the destination; it is not evidence that the destination exists.
Authority order remains `TRUTH.md` > `CANONICAL.md` > `AGENTS.md` > this design.
Capital remains **NO-GO**.

## 1. Principles

1. **Rust-native production path.** Production order authorization, sizing,
   stop/target calculation, risk, execution, portfolio, market-data processing,
   and API business logic run in Rust. Python is a parity reference and a
   research tool, not a hidden production dependency.
2. **One risk authority.** Every order passes one `qna-risk-engine` decision.
   Strategies, API handlers, dashboards, and broker adapters request; they do
   not authorize.
3. **Fail closed.** Unknown mode, missing evidence, stale state, malformed
   config, or an unverified broker is a denial. No default mode is inferred.
4. **Explicit state separation.** Paper, demo, shadow, and live are distinct
   values. A partial fill is not a fill; an unknown outcome is not success.
5. **One workspace.** The Rust workspace is a separate project at
   `C:/qna_rust` (bound by `QNA_RUST_ROOT` or the sibling checkout); its
   `Cargo.toml` is the only Rust workspace root. Direct Rust
   calls are preferred over FFI; PyO3 crates are transition bridges only.
6. **Evidence gates release.** A gate moves only on a reproducible command,
   artifact path, commit, and reviewer. A language port closes no capital gate.

## 2. Crate map

All crates below live in the separate `qna_rust` project (moved out of this
tree on 2026-12-11). Python reaches them through `quant_nanggroe/rust_runtime.py`.

| Crate | Responsibility | State (2026-12-12 working tree) |
|---|---|---|
| `qna-domain` | Mode, symbol, quantity, price, side, order type, order state, risk decision | implemented, 10 tests |
| `qna-config` | Asset classes, pair alignment, symbol classification | implemented, 4 tests |
| `qna-risk-core` | Drawdown and risk primitives behind a C ABI | implemented, 13 cargo tests |
| `qna-atr-sl`, `qna-vix-gate`, `qna-quick-veto`, `qna-trading-profile` | Risk/sizing unit bridges | parity, not lifted; `qna-quick-veto` deliberately not enabled (baked Tier-1 constants) |
| `qna-pair-config` | PyO3 parity bridge for `pair_config.py` | parity, not enabled |
| `qna-control-parity` | Parity models for kill switch, exit manager, permission evidence | uncommitted in the working tree; not compiled since it was added |
| `qna-risk-policy` | Trading-permission and constants source port | uncommitted workspace member; not compiled since it was added |
| `qna-reduction-py` | Reduction PyO3 bridge | parity, not enabled |
| `app` | axum front door | serves `GET /api/rust-health` and the paper-only `POST /api/paper/trade`; every other recorded path proxies to Python (6/6 replay cases) |
| `qna-market-data` | Feed normalization, quality, replay | implemented, 13 tests; in-memory tick tape, SQLite persistence not ported |
| `qna-indicators` | SMA, EMA, ATR, RSI, Bollinger over `f64` slices | implemented, 7 tests, Python-checked 2026-12-09 |
| `qna-kelly` | Full and fractional Kelly sizing over `f64` parameters | implemented, 10 tests, Python-checked 2026-12-09; native, not a PyO3 export |
| `qna-strategy` | Strategy contracts and signal emission | implemented, 10 tests; signal/parameters/enums only, no order authority |
| `qna-backtest` | Deterministic simulation sharing the order model | implemented, 14 tests; paper-only bar replay through the `qna-execution` ledger, costs applied |
| `qna-portfolio` | Covariance, risk parity, and target-volatility sizing | implemented, 16 tests, Python-checked 2026-12-09; no account or broker state; non-square/asymmetric covariance refused |
| `qna-risk-engine` | Account, portfolio, kill-switch, and order authorization | fail-closed library, 9 tests; not wired to Python |
| `qna-order-gateway` | Sanctioned composition of risk authorization and the order ledger | library, 11 tests; not wired to Python |
| `qna-execution` | Order lifecycle, idempotency, partial fills, reconciliation | ledger/state machine, 11 tests; no broker and no risk-token enforcement |
| `qna-broker` | MT5X and broker adapter contracts | not started (not a workspace member) |
| `qna-evm`, `qna-solana` | Chain execution engines | not started (not workspace members) |
| `qna-api` | Rust HTTP API with the same contracts as FastAPI | payload DTOs implemented, 6 tests against captured `qna_rust/app-cases/http/*.body`; no server, FastAPI still serves |
| `qna-runtime` | Sanctioned in-process signal → risk → gateway → broker composition | implemented with `SimulatedBroker`; independent kill-switch source; not wired to the Python order path |

Test counts in this table are per-crate snapshots from the dates named; they are
not a fresh workspace run. The working tree has 23 members and a second active
writer, and compilation was gated on disk headroom.

Only crates with a state row are implemented. The remaining names define
boundaries; creating an empty crate is not progress and is not done.

## 3. Runtime data flow

```text
market feed / broker feed
  -> qna-market-data (quality, provenance, normalization)
  -> qna-indicators
  -> qna-strategy (StrategySignal only)
  -> qna-risk-engine (authoritative decision + sizing)
  -> qna-order-gateway (risk decision then ledger admission)
  -> qna-execution (idempotent order lifecycle)
  -> qna-broker / qna-evm / qna-solana
  -> reconciliation (broker truth)
  -> journal + qna-observability
```

Rules:

- A strategy never receives a broker handle.
- `qna-order-gateway` is the library-level sanctioned path: it derives risk
  reduction from the signed position, calls `qna-risk-engine`, and admits the
  order to `qna-execution` only after `RiskDecision::Allow`. It is not wired to
  the Python runtime, and `qna-execution` itself still accepts direct calls.
- `qna-execution` is a ledger, not a gateway; it has no broker client.
- `qna-risk-engine` reads account identity and kill-switch state from an
  independent source; it is not constructed by the strategy process.
- Reconciliation overwrites journal-derived PnL; the journal is not authority.

## 4. Contracts

### 4.1 Internal Rust

- Domain types are the `qna-domain` types, not ad hoc tuples.
- `serde` JSON is the wire format for API, journal, and cross-process events.
- Every persisted or networked struct carries a schema version.
- Errors are typed (`DomainError`, deny codes); string matching is not a
  contract.

### 4.2 C ABI

- The existing `qna-risk-core` ABI stays versioned at v3 until a replacement
  is proven.
- ABI changes require a new version, updated Python reference, parity tests,
  and a rollback path.
- No new FFI boundary is added when the consumer can link the crate directly.

### 4.3 Python

- PyO3 crates expose only functions whose return types the generated boundary
  can represent exactly. Dataclass identity is not silently flattened.
- Python remains the parity oracle until the Rust path replaces the call site
  and replay passes with zero fallback.

## 5. Security boundaries

- Strategy process: no broker credentials, no permission writes, no kill-switch
  reset.
- API process: authenticates and authorizes before calling execution; never
  forwards a raw client request to the broker.
- Execution process: holds broker credentials, enforces idempotency, reconciles.
- Risk process: independent state, denies on missing or stale evidence.
- Dashboard: reads API state; privileged controls require server-side
  authorization and are never trusted from the client.

## 6. Migration sequence

1. Native leaf crates (`qna-domain`, `qna-config`) — done as the foundation.
2. Native indicators and strategy contracts.
3. Native risk engine with the full order-path negative controls.
4. Native execution and broker adapter behind a kill switch.
5. Native API replacing FastAPI route by route with contract tests.
6. Native runtime and scheduler; Python reduced to research tooling.
7. Lift every Python fallback only after replay shows zero fallback.

Each step keeps the Python reference, records parity, gates, wires behind a
kill switch, and replays. Steps 2-5 exist as isolated crates with unit tests
(`qna-indicators`, `qna-risk-engine`, `qna-execution`, `qna-api`), but no crate
is wired into the Python runtime; steps 6-7 are not started. See
`docs/adr/` for the per-unit parity gate.

## 7. Open decisions

- Whether the Python research stack is rewritten or remains an explicitly
  documented research tool.
- Whether `qna-api` replaces FastAPI in-process or runs as a separate service.
- The journal schema migration path from SQLite/Python to a Rust store.
- Chain execution scope and acceptance criteria for EVM and Solana.

These are recorded so implementation does not silently choose them.
