ARCHIVED 2026-11-24 — superseded by docs/SHIP_REVIEW.md

# Shipping readiness — measured 2026-10-01

Every number below was executed, not inferred. Where a naive reading would
produce a confident wrong answer, the correction is recorded too.

## Entry point: exactly one, and it agrees with itself

**`qna.py` is the single entry point.** Four independent launchers all invoke
it and none disagrees:

| Launcher | Target |
|---|---|
| `run_qna.sh` | `qna.py` |
| `launch.sh` | `qna.py` |
| `launch.bat` | `qna.py` |
| `Dockerfile` | `CMD ["python", "qna.py", "api"]` |
| `pyproject.toml:117` | `qna = "qna:main"` |

`python qna.py --help` runs and dispatches every documented mode
(`unified`, `api`, `daemon`, `hedge`, `status`, `live`, `backup`, `cli`).
`setup.py`/`setup.cfg` are absent; `pyproject.toml` is the only packaging
manifest. **This closes the structural half of G-02** — there is one production
entrypoint, and the container, the shell launchers, and the Python packaging
all point at it.

## File tree

Raw `rglob('*.py')` returns **15,018** files. That number is worthless on its
own — it counts `.venv` (12,825) and `docs` (508), neither of which is source.

| Scope | Count |
|---|---:|
| `.venv` (not source) | 12,825 |
| `docs/` (not source; 508 `.py`, all scratch generators) | 508 |
| **Real project `.py`** | **1,683** |
| — of which under `archive/` | 698 |
| — of which non-test | 1,277 |
| **Tracked by git** | **1,086** |

The gap between 1,683 present and 1,086 tracked is `.gitignore:128` (`/archive/`)
plus the `docs/*` rule. Tracked types: 1,086 `.py`, 152 `.md`, 119 `.ts`,
87 `.tsx`, 55 `.json`, 29 `.yml`, 21 `.sh`.

**No Python source is stored under a non-`.py` extension** — checked, none.

## The archive correction — a confident wrong answer, caught

A first reading found `quant_nanggroe/engine/strategies/archive/` containing 58
modules, plus `importlib` calls in `engine/registry.py`, and the obvious
conclusion was "58 of the 85 registry strategies are auto-registered from
archive."

**That was wrong.** `engine/strategies/__init__.py:42`:

```python
# Archive subpackage is NOT auto-imported (P3-SIGNAL-QUALITY: registry =
# live strategies only; archive copies are research artifacts). Opt-in for
# offline research only: QNA_ALLOW_ARCHIVE=1.
if _os.environ.get("QNA_ALLOW_ARCHIVE") == "1":
```

Verified by execution rather than by reading the comment:

```
REGISTERED STRATEGIES: 85
  provenance: {'first-party': 85, 'ARCHIVE': 0}
```

`QNA_ALLOW_ARCHIVE` is set nowhere in code, shell, Docker, or `.env`. So the
live registry is **85 first-party strategies, zero archive-derived**, and the
58 archive files are inert research artifacts. `COPILOT.md:49` and
`STATUS_INDEX.md:54` both document exactly this. Docs match reality.

This is the third time in this audit that a plausible reading of the import
graph produced a confident false positive, and the second time only execution
settled it.

## Strategy registry composition

**85 live strategies. Seven appear in the journal. 78 have never traded.**

| Provenance | Count |
|---|---:|
| Registered (live, first-party) | 85 |
| Archive modules (opt-in only) | 58 files, 0 registered |
| Appear in trade journal | 7 |
| **Registered but never traded** | **78** |

`ensemble` is not itself a registered strategy name in the 85 — it is a
composite label, which is a large part of why 167 rows are `unknown`.

## Repository hygiene

- **No decoy-path contamination.** No tracked file references `D:/D/repositories/`.
  The near-empty decoy worktree has not leaked into the code.
- **One stray artifact removed.** A file literally named `0` (132 bytes) sat
  untracked at the repo root, containing output from an earlier shell redirect
  mistake. Deleted; `git ls-files --others --exclude-standard` is now empty.
- **`.gitignore` does not swallow production source.** Every ignored entry
  outside caches is either `.env`, `graphify-out/`, or under `archive/`.

## Still open in this phase

The known-dirty files (`hermes/autonomous_core.py`,
`quant_nanggroe/data/account_ledger.json`) are pre-existing and deliberately
never committed. A live level-3 kill switch is engaged and
`data/kill_switch_state.json` is not to be cleared.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
