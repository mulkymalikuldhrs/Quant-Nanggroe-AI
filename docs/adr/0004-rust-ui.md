---
title: Rust UI Boundary
adr: 0004
status: Proposed
date: 2026-12-10
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0004: Rust UI boundary

## Context

The operator surface is Next.js/TypeScript under `dashboard/` (46 pages) with
an Electron wrapper under `electron-app/`. The owner asked for a Rust UI. A
second frontend convention risks two sources of truth and doubles the auth and
API-contract surface.

## Decision

- **Keep the Next.js dashboard as the only UI implementation** until the Rust
  API reaches contract parity for the routes that page consumes.
- **Rust shell first:** replace only the desktop shell with Tauri (Rust) hosting
  the exported static dashboard (`output: 'export'`), embedded with
  `rust-embed`. This removes the Electron/Node runtime from the installed
  package without rewriting a page.
- **Native Rust views second:** port a page only when its API route has a Rust
  implementation with contract tests and the page has an automated visual/flow
  check. One page at a time, old page retained until parity.
- **Never** let the UI hold broker credentials, permission state, or risk
  authority; every privileged action stays server-authorized.
- **No new frontend framework** in the same change as a shell swap.

## Gate

Tauri shell ships only after: `next build` with static export, every page loads
against the Rust-served API, auth/session behavior matches, and the installer
passes ADR-0003's clean-machine check.

## Consequences

The visible product does not change while the runtime is swapped underneath.
A native Rust page is a later, measured decision, not a rewrite mandate.

## Execution sequence (recorded 2026-12-11, not started)

Status remains **Proposed**. Nothing below may start while free disk is under
6.0 GB (ADR-0009) or while the FastAPI surface it depends on is unverified.

| Step | Work | Prerequisite | Acceptance |
|---|---|---|---|
| UI-1 | Audit static-export blockers: `dashboard/src/proxy.ts` rewrites, local `route.ts` handlers (`/api/qna-status`, …), Next.js image component use, dynamic routes | none (read-only) | Written blocker list; every blocker classified move/rewrite/keep |
| UI-2 | Move local probe handlers to the FastAPI surface or a Tauri command, delete the rewrite dependency | UI-1 | `next build` with `output: 'export'` succeeds; `npx tsc --noEmit` and `vitest run` stay green |
| UI-3 | Add `qna-shell` crate (Tauri v2 + `rust-embed`) that serves the exported assets and supervises the Python API | UI-2, ≥6.0 GB free | Shell launches, opens the exported UI, starts/stops the API, exits non-zero on API failure |
| UI-4 | Auth/session parity: loopback token, `QNAI_JWT_SECRET` handling, no credentials in the webview | UI-3 | Same login/session behaviour as the browser build; secret never enters `localStorage` |
| UI-5 | Page-by-page native port, only for pages whose routes exist in Rust with contract tests | Rust route parity per page | Old page retained until visual + flow check passes on the new one |

Non-goals: no second frontend framework, no rewriting pages while the shell is
being swapped, no privileged state in the webview. A pure-Rust UI remains a
measured later decision; the current deliverable is the shell plus export.

