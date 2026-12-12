---
title: Initial Decisions
adr: 0001
status: Accepted
date: 2026-09-13
supersedes: root ADR.md
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0001: Initial Decisions

Migrated from root `docs/archive/ADR.md` (see strike note in root file).
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: [`docs/verdicts/TRADING_CAPITAL_VERDICT.md`](../verdicts/TRADING_CAPITAL_VERDICT.md). Journal verdict: [`docs/verdicts/P4_JOURNAL_VERDICT.md`](../verdicts/P4_JOURNAL_VERDICT.md).


## ADR-001: Single Entry Point
Status: Accepted
Date: 2026-09-13
Decision: All code accessible only through qna.py.

## ADR-002: Calyx MCP Integration
Status: Accepted
Date: 2026-09-13
Decision: Use Fly-LSH D=2048 memory architecture.

## ADR-003: Electron UI
Status: Accepted
Date: 2026-09-13
Decision: React + TypeScript + Electron for desktop app.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
