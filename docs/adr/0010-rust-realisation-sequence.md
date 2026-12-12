---
title: Rust Realisation Sequence
adr: 0010
status: Proposed
date: 2026-12-12
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0010: Rust realisation sequence

## Context

`C:/qna_rust` is a separate 23-member workspace (`app` + 22 `qna-*`) in the
working tree on 2026-12-12. `qna-control-parity` and `qna-risk-policy` are
uncommitted, and the tree has a second active writer. The axum front door serves
two routes, `GET /api/rust-health` and the paper-only `POST /api/paper/trade`,
and proxies every other recorded path to Python. `qna-runtime` composes
signal → risk engine → order gateway → `SimulatedBroker` in-process; it is not
wired to the Python order path. No settled `cargo test --workspace` run exists,
and free space on `C:` measured 1.9 GB on 2026-12-12, below ADR-0009's 6.0 GB
compile gate.

ADR-0002 established per-unit parity gates and treated Python as the parity
oracle. That premise is retired: Rust is the implementation target, and Python
modules are ported rather than maintained as a permanent parallel codebase.
Captured behavioural fixtures, not the live Python implementation, are the
comparison oracle.

## Decision

Complete the Rust execution path before expanding the port surface. Sequence:

1. **Unblock and baseline.** Settle the second writer, reclaim or provision
   disk to at least 6.0 GB, then record `cargo fmt --check`, `cargo clippy
   --workspace --all-targets -- -D warnings`, and `cargo test --workspace`
   exit codes on the committed tree.
2. **Execution core.** Finish `qna-risk-engine` → `qna-order-gateway` →
   `qna-execution` with persistence, broker-state reconciliation, and an
   independent kill-switch source. No in-memory-only ledger may back a live
   order.
3. **Broker boundary.** Add a `BrokerAdapter` contract implemented by MT5X
   over its versioned interface. Never port MT5 terminal bindings, credentials,
   or account discovery into Rust; MT5X remains a separate service.
4. **Python bridge.** Substitute the Rust execution path behind an explicit
   environment flag with the Python call site retained for rollback. The
   bridge may not widen permissions, change risk policy, or clear halts.
5. **API.** Move one recorded route at a time from proxy to native Rust only
   after its contract test, auth check, and negative control pass. The paper
   route remains paper-only; live trading routes stay Python-served until the
   execution core is independently reviewed.
6. **Compute.** Port strategy/backtest/market-data units in descending measured
   benefit, each with captured fixtures, epsilon/byte comparison, a reject
   case, and a benchmark against the captured baseline.
7. **Agentic orchestration last.** Port only if a measured need exists; it has
   no execution authority and may remain Python.

## Packaging and UI

- **Binary:** ADR-0003's thin Rust launcher plus a frozen Python `onedir`
  payload for Windows and Linux. A pure-Rust runtime binary is admissible only
  after steps 2–5 pass and the Python payload is no longer needed.
- **UI:** ADR-0004's Tauri shell around the exported Next.js dashboard. Native
  Rust pages come only after their backing routes are Rust-native.

## Non-goals

- No blind rewrite, no module deletion justified only by an import scan.
- No port may change capital status, permissions, risk constants, broker
  binding, or kill-switch state.
- A crate with passing tests is not evidence that its Python counterpart is
  replaced; only a substituted, rolled-back-on-failure call site is.

## Consequences

Rust becomes the authority in measured steps rather than one cutover. Python
remains present as a fallback until each substitution survives replay and a
negative control. Compilation is blocked until the disk gate is satisfied; the
port cannot advance on this host while free space stays below 6.0 GB.
