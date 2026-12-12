---
title: Rust Migration Boundary and Parity Gates
adr: 0002
status: Accepted
date: 2026-12-10
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0002: Rust migration boundary and parity gates

## Context

The Rust workspace has 23 member crates in the 2026-12-12 working tree
(`qna-domain`, `qna-config`, `qna-indicators`, `qna-risk-engine`,
`qna-execution`, `qna-api`, …, with `qna-control-parity` and `qna-risk-policy`
uncommitted). Partial adoption exists: three PyO3 kernels are imported with
silent fallback, a drawdown C-ABI is opt-in behind `QNA_RISK_BACKEND=rust`, and
the axum front door serves two routes while proxying every other recorded path
to Python. `qna-execution` and `qna-order-gateway`
have no broker, persistence, or reconciliation and are not in the live order
path. `AGENTS.md` forbids a
blind Python-to-Rust rewrite and requires fixtures, benchmarks, parity, and
rollback before each unit ships.

## Decision

Port exactly one unit at a time, leaf-first. The comparison oracle is captured
fixtures and expected outputs, not the live Python module; ADR-0010 supersedes
Python-as-oracle while retaining the parity and rollback gates below.

For every unit:

1. Capture a Python baseline: deterministic input fixtures plus outputs,
   including at least one reject/refuse case.
2. Specify the Rust contract (types, errors, fail-closed behavior).
3. Implement the Rust unit behind a feature flag or unused module; do not
   change a live call site yet.
4. Run parity: identical fixtures, byte/epsilon comparison, plus the negative
   control. A guard that cannot reject an invalid case is not ported.
5. Benchmark the Python baseline and the Rust unit; record both.
6. Shadow the Rust unit on replay data before any substitution.
7. Substitute the call site only with a rollback flag and the Python path
   retained. Remove the Python path only after a full cycle with zero fallback.

Order: leaf crates (`qna-domain`, `qna-config`) → indicators/strategy contracts
→ risk engine → execution/order gateway → API → runtime/scheduler. MT5X stays a
separate service with a versioned contract; it is never merged or replaced by a
proxy forwarder.

## Non-goals

- No wholesale rewrite; no Rust port of LLM/agent orchestration or broker
  adapters without a measured need.
- No port may change risk policy, permissions, capital status, or kill-switch
  state.
- A crate existing with tests is not evidence that its Python counterpart is
  replaced.

## Consequences

Slow, auditable migration. Python remains the reference and the fallback.
`docs/FINAL_ARCHITECTURE.md` §6 and `C:/qna_rust/PORT_MAP.md` must match this gate;
a disagreement is resolved in favour of the gate, not the roadmap.
