---
title: Rust Compile Free-Disk Gate
adr: 0009
status: Accepted
date: 2026-12-11
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0009: Rust compile free-disk gate

## Context

Compiling the 20-member Rust workspace (`app` + 19 `qna-*` crates) needs
several GB of transient
`target/` space. This host runs at a 96 %-full system volume, and a failed
mid-link build can leave a partially written artifact while consuming the
remaining headroom. Earlier recovery work had to clear `target/`, browser
caches, and `~/.cargo/registry` to finish a single crate. AGENTS.md and
ADR-0003 already cite a "6 GB compile gate (ADR-009)", but no ADR-009 record
existed, so the threshold had no written authority or measurement procedure.

## Decision

Measure free space on the volume that hosts the workspace before every
compile, with the same command the report quotes:

```
df -h /c
```

The `Avail` column, not `Size - Used` computed by hand, is the input.

| Free space on C: | Permitted work |
|---|---|
| `< 6.0 GB` | **No Rust compile.** Inspection, `cargo metadata`, Python and dashboard work only. |
| `6.0 – 7.0 GB` | One crate at a time (`cargo test -p <crate>`), then re-measure. |
| `> 7.0 GB` | Multi-crate and workspace builds allowed. |

Rules:

- Measure before **and** after a compile; a compile that ends below the floor
  stops all further compilation until space is reclaimed.
- `cargo clean` reclaims roughly 650–770 MiB and is destructive to build
  artifacts: run it only with authorization or a reviewed manifest.
- Never reclaim space by deleting `.venv`, `node_modules`, `data/`, journals,
  evidence, or `logs/`.
- A disk-gate refusal is a **BLOCKED** status in reports, not a failed test and
  not a reason to relax the threshold.

## Consequences

- Rust work cannot be parallelized with large downloads or node installs on
  this host.
- A green Python suite is not evidence that a Rust change compiles; the gate
  must be satisfied and the build actually run before any compile claim.
- The threshold is a safety margin, not a guarantee that a build fits; the
  post-compile measurement is mandatory.
