# Q8.3 operations evidence — backup/DR, deployment, soak, UI truth — 2026-12-12

**Scope:** `/c/qna_main` (Python runtime) and `/c/qna_rust` (Rust runtime).
**Status:** **PARTIAL.** The quick DR leg is verified; the full soak, docker/Linux deployment, and a clean-worktree hygiene gate are not. Capital remains **NO-GO**.

## 1. Disaster-recovery quick drill — PASS (measured)

Command:

```
.venv/Scripts/python.exe scripts/disaster_recovery_drill.py --quick \
  --backup-dir /c/Users/Hi/.hermes/cache/scratch/q8_drill_w1212
```

Observed (exit 0, 65.4s):

- Phase 1 destruction verified — all drill paths gone.
- Phase 2 backup completed (quick mode skips the long backup leg).
- Phase 3 recovery: `data/cached_ohlcv/` recreated; `compliance.db` absent (first-start scenario, nothing to recover); KillSwitch smoke `can_trade=True`; strategy smoke `dxy_momentum` OK.
- Phase 4 verification: cached_ohlcv exists, KillSwitch can_trade True, strategy importable; **0 failures, 0 critical**.
- Phase 5 restore complete — all files returned.

Data integrity after the drill (sha256, unchanged from the pre-drill audit):

```
9a2191f4b46655553560580fe33bb5b0defe39b66efd373e430dfff5a611bdbe  data/cached_ohlcv/BTC-USD_1h.tradeable.csv
999d7b2bfb6a7e7acd43f53fdf26d11d21995d706b0057fd69d1154ef3206d00  data/cached_ohlcv/BTC-USD_1d.tradeable.csv
bc0ae406c1760b9d18b2cd7fcdb770ac63e2e0c4253a40edf263b6a704b8b065  data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv
```

This proves the quick drill restores and the observed BTC cache is not altered by it. It does **not** prove a full backup/restore of the journal, database, paper state, or a multi-hour soak.

## 2. Repository hygiene gate — exit 1 (not a code failure)

Command:

```
.venv/Scripts/python.exe scripts/repo_hygiene_gate.py
```

Observed at 21:16 UTC: **48/50 checks passed**, exit 1. The two failures were:

1. `gate did not mutate the worktree: CHANGED [' M quant_nanggroe/engine/agentic/autonomous.py']` — this was a concurrent coordinator repair to that file during the gate run, not a gate write. The file was frozen afterwards and targeted tests passed (91 passed, 1 skipped; plus 19 passed on a second batch).
2. `only known scratch untracked` — the gate's allowlist did not include the 2026-12-12 audit reports under `plan/reports/`, which are intentional evidence artifacts, not stray scratch.

The gate also passed the substantive checks: no removed-tree imports, no removed-dir path strings, no stub masquerading as a graph, a real 2,061-edge import map, valid mermaid headers, and graphify scan agrees with the pinned scope (992/992 `.py` under `quant_nanggroe/`).

**Disposition:** Q8.3 is not closed. The hygiene gate needs either a clean-worktree/documented-exception policy or an allowlist update for intentional reports; neither is a founder-approved change yet. The quick DR pass is one leg, not the whole gate.

## 3. Not verified / blocked

- **Full multi-hour soak:** withdrawn 2026-11-26; not rerun. Requires a founder-approved soak window.
- **Docker build and soak:** UNVERIFIED.
- **Linux runtime/soak:** UNVERIFIED (see the packaging report for the build check).
- **UI truth:** the existing dashboard is a Next.js operator UI; the 2026-12-07 blueprint and the new `docs/uiux_redesign_2026-12-12/` prototype are design/prototype artifacts, not a verified production redesign. No page-contract regression run was completed for a redesign.
- **Backup/restore of journal + paper state + databases:** the quick drill covered an empty/first-start recovery only. A full restore drill is still required.

## 4. What would close Q8.3

1. Founder approves a soak window and a clean-worktree or documented-exception policy for the hygiene gate (or an allowlist for intentional evidence reports).
2. Run the full DR drill (not `--quick`) with journal/paper-state/database backups, and a multi-hour soak on the paper runtime.
3. Build/run the docker image and a Linux runtime smoke, and record results.
4. Re-run `verify_q_gate.py Q8 --task Q8.3` only after the artifact and the gate both pass; until then the plan item stays BLOCKED with this evidence.

## 5. Safety

No live order, capital movement, broker credential, permission change, risk-limit change, or commit/push. The drill operated on a disposable backup directory and restored the observed data byte-for-byte.