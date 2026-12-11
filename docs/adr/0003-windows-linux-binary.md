---
title: Windows and Linux Binary Packaging
adr: 0003
status: Proposed
date: 2026-12-10
---

> **TIER 3 — conventions/decisions; no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > this file.**

# ADR-0003: Windows and Linux binary packaging

## Context

The owner asked for a Windows executable (and a Linux equivalent) that runs
QNA without a Python checkout. Today the entry point is `.venv/Scripts/python.exe
qna.py`; there is no shipped binary. Free disk is 5.9 GB (96 % used), below
ADR-009's 6 GB compile gate.

## Decision

- **Binary target:** one `qna` executable built from a thin Rust launcher that
  supervises the existing Python runtime. The launcher is not a rewrite: it
  starts/stops the API, dashboard, and scheduler and surfaces exit codes.
  A pure-Rust runtime binary is deferred until ADR-0002's units are all wired.
- **Windows:** PyInstaller or an equivalent one-file build of the Python
  runtime, plus the Rust launcher, packaged with NSIS (per-user install, no
  admin, no service registration by default).
- **Linux:** the same launcher with a self-contained Python (python-build-
  standalone) in an AppImage.
- **No bundling of:** `.env`, broker credentials, `data/`, journals, logs, or
  model weights. First run must refuse to start live trading and must say so.
- **Fail-closed:** missing config, unreadable kill-switch state, or unknown
  broker mode aborts startup; the launcher exits non-zero.
- **Signing:** unsigned builds are development artifacts only; a release is
  dated and hashed, never claimed as signed without a certificate.

## Gate

Do not start packaging until free disk ≥ 6 GB and the Python suite is green on
the release commit. A build is accepted only after a clean-machine install,
start, `/health` **reachable with its documented status**, shutdown, and
uninstall with no leftover service.

`/health` returns HTTP 503 while capital is NO-GO (`AGENTS.md` records this).
The gate is therefore "endpoint reachable and status matches the documented
NO-GO contract", never "HTTP 200"; a package that only passes when trading is
authorized must not ship.

## Consequences

The first shippable artifact is a wrapper, not a native rewrite. This keeps the
safety and evidence gates in Python while removing the developer-environment
requirement for the operator.

## Execution sequence (recorded 2026-12-11, not started)

No PyInstaller spec, NSIS script, AppImage recipe, or launcher crate exists in
the tree today; `rg -i 'pyinstaller|appimage|nsis'` outside `archive/` returns
only this ADR. The steps below are the complete path, in order.

| Step | Work | Prerequisite | Acceptance |
|---|---|---|---|
| PKG-1 | Declare the runtime dependency closure: `qna.py` launch modes, required env (`QNAI_JWT_SECRET`), optional extras, and data paths that must live outside the bundle | none | Written manifest; a clean venv install reproduces it |
| PKG-2 | Freeze the Python runtime (`pyinstaller --onedir`, not `--onefile`: faster start, inspectable DLLs) and record the artifact hash | `df` ≥ 6.0 GB, suite green on the commit | Frozen tree starts `qna.py --help` and `api` mode on a clean machine |
| PKG-3 | Add `qna-launcher` Rust crate: start/stop API + scheduler, forward child exit codes, refuse unknown `--mode`, write logs to `%LOCALAPPDATA%`/`$XDG_STATE_HOME` | PKG-2 | Launcher exits non-zero when the API fails; no orphan child on exit |
| PKG-4 | Windows installer (NSIS, per-user, no admin, no service) | PKG-3 | Install → start → `/health` documented status → shutdown → uninstall leaves no service, task, or registry residue |
| PKG-5 | Linux AppImage with python-build-standalone | PKG-3 | Same end-to-end check on a clean Linux VM |
| PKG-6 | First-run refusal: no `.env`, no bundle of credentials/journal/data, live mode off | PKG-4/5 | First launch refuses live trading and names the missing config; `data/`, journals, logs never enter the artifact |
| PKG-7 | Hash, date, and document each build; unsigned builds labelled development-only | PKG-6 | Release note carries commit, artifact sha256, and unsigned status |

Explicit non-goals: bundling `.env`, broker credentials, `data/`, journals,
logs, or model weights; auto-starting a service; claiming a signed release
without a certificate.

