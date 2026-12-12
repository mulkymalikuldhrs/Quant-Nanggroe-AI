# PLAN_F0-F11 — eksekusi berurutan, tiap fase ada verify gate
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


F0 Env 0.5h: uv sync, .env (JWT+ADMIN+MT5), PYTHONPATH="", MT5 login. Verify `python qna.py status`.
F1 Static 1h: ruff 0, mypy 0, gitleaks 0.
F2 Tests 2-3h: G1 gated ✓, G2 fixture MT5 tunggal, G3 per-file. Verify pytest cov≥60, 0 fail.
F3 Risk 3h: feeders trace, committee wajib-vs-advisory, tol join satu, override audit. Verify proof per veto.
F4 Strategy 4h: disable satu sumber, `_load()` panggil, sentinel hubung, 78 karantina-vs-validasi (owner), ticket-pending, WF threshold>0. Verify disable end-to-end temp DB.
F5 Backtest 3h: WF costs, MT5 loader, auto_adjust sama, PSR/MC wiring, null stats. Verify registry baru jujur.
F6 Data 2h: COT satu owner, calendar unknown=veto, cabut DXY/VIX. Verify kill-satu-sumber → unavailable.
F7 API 2h: A1-A5. Verify anon401/viewer403/WS4001.
F8 UI 2h: U1-U4 + next build + halaman backend-mati → —.
F9 Ops 2h: O1-O5. Verify kill-daemon→restart, backup tar ada.
F10 Live bertahap: baca-saja → micro 0.01 1 simbol → 20 trade → scale. Dilarang order sebelum F1-F6 hijau + reset kill manual.
F11 Rilis: CANONICAL sinkron, CHANGELOG, bump, pre-commit, push, CI hijau.

Urutan F0→F11. F3 paralel F2. F10 terakhir non-negotiable.
Keputusan owner: (1) 78 karantina vs validasi? (2) committee wajib vs advisory? (3) coverage 60 vs 70?

<!-- Updated 2026-10-30 02:07:01 -->

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
