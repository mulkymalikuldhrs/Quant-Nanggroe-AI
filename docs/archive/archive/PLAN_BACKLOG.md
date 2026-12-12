# PLAN_TODO.md — checklist eksekusi QNA

**Rencana sumber (satu-satunya):**
- Naratif: `D:\Obsidian\DhaherLabs\Quant-Nanggroe-AI\QNA-RENCANA-INDUK-2026-10-23.md`
- Mesin: [`plan/qna_plan.json`](plan/qna_plan.json) (75 task, 13 wave, 10 domain)
- Validator: [`plan/plan_lint.py`](plan/plan_lint.py) — **gate wajib** sebelum & sesudah tiap wave

**Aturan pakai:**
1. `python plan/plan_lint.py` harus `PASS` (0 error) sebelum wave dimulai.
2. Buka task by `id` di `plan/qna_plan.json`. Jangan baca ulang seluruh repo: pakai `context` (`path#anchor`, `graphify: <query>`, `report: ...`).
3. Jalankan `checklist` (command + expected). Task tidak boleh `done` tanpa command dijalankan.
4. Hanya menulis di `write_scope`. Setelah selesai: isi `done_evidence`, ubah `status`, jalankan lint lagi.
5. File dokumentasi yang **wajib** di-update saat wave berjalan ada di §Dokumen wajib update.

---

## A. Checklist per wave

### W0 — Baseline ✅
- [x] pytest penuh: 2053 passed / 2 skipped / 0 failed (`--basetemp` D:)
- [x] gate: quality PASS, phantom PASS, check_imports clean, verify_truth exit 0
- [x] commit baseline `e0157bee`

### W1 — Capital safety (`T1.1`–`T1.6`, gate G1) ✅
- [x] `T1.1` kosongkan `strategies`, 4 strategi deny
- [x] `T1.2` hapus self-write permission map dari 3 producer
- [x] `T1.3` evidence v2 + 8 cek gate (+ dedup hash)
- [x] `T1.4` satu penulis promosi (`scripts/promote_strategy.py`)
- [x] `T1.5` test reason-code
- [x] `T1.6` `TRUTH.md`/`AGENTS.md`/`CANONICAL.md` konsisten dengan gate tertutup
- [x] G1: `python plan/plan_lint.py` PASS + 4 deny
- **Wajib update:** `data/trading_permission.json`, `TRUTH.md`, `AGENTS.md`, `CANONICAL.md`, `README.md`, `CHANGELOG.md`, `STATUS_INDEX.md`

### W1b — Repo layout & entry point (`T1b.1`–`T1b.8`, gate G1b) ✅
- [x] `T1b.1` `docs/REPO_LAYOUT.md` + `archive/REPO_CLEANUP_MANIFEST.md`
- [x] `T1b.2`/`T1b.3` ignore generated + runtime
- [x] `T1b.4` 37 probe artifact → archive
- [x] `T1b.5` klasifikasi 28 dir non-pipeline
- [x] `T1b.6` triage 201 orphan (default arsip)
- [x] `T1b.7` DB kembar → archive
- [x] `T1b.8` entry point tunggal `qna.py` + invariant test
- [x] G1b: root == allowlist; lint PASS
- **Wajib update:** `AGENTS.md` (entry point/layout), `README.md` (quickstart), `.gitignore`, `docs/REPO_LAYOUT.md`, `CHANGELOG.md`

### W2A — Docs canonicalization (`T2.1`–`T2.6`, gate G2) ✅
- [x] `T2.1` manifest arsip
- [x] `T2.2` koreksi in-place (CANONICAL §2 + sitasi, SHIP_REVIEW, AUTHORITY, verify_truth)
- [x] `T2.3` `CANONICAL.md` 12 seksi
- [x] `T2.4` arsip batch (76 superseded, 92 docs, 6 mirror, 10 verdict, 16 session, 4 identity)
- [x] `T2.5` satu blok whitelist `.gitignore`
- [x] `T2.6` pindah 1.013 `USD_*`, `CLAUDE.md` → pointer
- [x] G2: `verify_truth --check` + 0 banner tracked
- **Wajib update:** `CANONICAL.md`, `README.md`, `AGENTS.md`, `docs/AUTHORITY.md`, `docs/SHIP_REVIEW.md`, `.gitignore`, `CLAUDE.md`, `CHANGELOG.md`, `TRUTH.md`

### W2B — Ledger truth (`T3.1`–`T3.6`, gate G3)
- [x] `T3.1` kolom `source`
- [x] `T3.2` unit PnL per source
- [x] `T3.3` 337 unresolved → NULL
- [x] `T3.4` magic per strategi
- [x] `T3.5` SSOT store + decoy removal
- [x] `T3.6` stats dipisah live/paper/backtest
- [x] G3: query bersih + test hijau
- **Wajib update:** `AGENTS.md` (data stores), `TRUTH.md`, `STATUS_INDEX.md`, `CHANGELOG.md`

### W2C — Validation factory (`T4.1`–`T4.5`, gate G4)
- [x] `T4.1` harness WF v2 (refit/purge/cost)
- [x] `T4.2` evidence v2 semua kandidat
- [x] `T4.3` perbaiki/hapus `walk_forward_validator.py`
- [x] `T4.4` perbaiki `momentum_sweep.py`
- [x] `T4.5` lifecycle state di registry
- [x] G4: 0 entry OOS tanpa split; hasil jujur
- **Wajib update:** `CANONICAL.md` (admission), `README.md` (status edge), `ENSEMBLE_WALK_FORWARD.md`, `CHANGELOG.md`, `TRUTH.md`

### W2b — Self-eval & evolution (`T2b.1`–`T2b.9`, gate G2b)
- [x] `T2b.1` kontrak evaluasi live-only
- [x] `T2b.2` closed-trade → evaluator
- [x] `T2b.3` demosi aktif
- [x] `T2b.4` evolver real-only
- [x] `T2b.5` cadence + decision log
- [x] `T2b.6` meta-eval negative control
- [x] `T2b.7` endpoint/panel self-eval
- [x] `T2b.8` propose-only rails
- [x] `T2b.9` test suite
- [x] G2b: negative control demoted; replay deterministic
- **Wajib update:** `CANONICAL.md` (self-eval policy), `AGENTS.md`, `README.md` (features), `CHANGELOG.md`, `dashboard/README.md`

### W3D — Platform wiring (`T5.1`–`T5.6`, gate G5)
- [x] `T5.1` import rusak hedge_fund
- [x] `T5.2` ImportError → WARNING + floor test
- [x] `T5.3` guard parity + pending boundary + ADR
- [x] `T5.4` phantom scanner + baseline
- [x] `T5.5` CWD store → SSOT
- [x] `T5.5b` putus import engine→api
- [x] `T5.6` graphify scope + report artifact
- [x] G5: import clean, orphan terklasifikasi
- **Wajib update:** `AGENTS.md` (arsitektur/anchor), `CANONICAL.md` (architecture), `CHANGELOG.md`

### W3E — UI completeness (`T6.0`–`T6.9`, gate G6)
- [x] `T6.0` kontrak 4-state
- [x] `T6.1` endpoint/proxy truth
- [x] `T6.2` trading truth
- [x] `T6.3` portfolio/risk
- [x] `T6.4` pipeline/strategies/backtest
- [x] `T6.5` market/terminal/screener
- [x] `T6.6` doctor/self-eval/retry-flatten
- [x] `T6.7` provenance/freshness
- [x] `T6.8` nav/auth/a11y
- [x] `T6.9` tsc + vitest + wire-contract
- [x] G6: 0 MISSING, 0 fake success
- **Wajib update:** `README.md` (UI), `dashboard/README.md`, `dashboard/AGENTS.md`, `CHANGELOG.md`

### W4 — Graphify + ops (`T7.1`–`T7.3`, gate G7)
- [x] `T7.1` rebuild deterministik; report==artifact; 0 leak
- [x] `T7.2` rewrite `repo_hygiene_gate` ke invarian
- [x] `T7.3` CI + runbook + security
- [x] G7: graph==HEAD; hygiene PASS
- **Wajib update:** `AGENTS.md` (dev commands/graphify), `README.md` (dev), `CHANGELOG.md`, `STATUS_INDEX.md`

### W5 / W9 / W10
- [x] `T8.1` full pytest ulang (single run) + semua gate
- [x] `T8.2` diff review + commit per wave
- [x] `T8.3` laporan jujur completed/partial/unverified
- [x] `T9.1` `scripts/readiness_score.py` (10 domain × 10)
- [x] `T9.2` panel readiness di dashboard
- [x] `T10.1`–`T10.7` cadence maintenance + council mingguan/bulanan
- **Wajib update:** `STATUS_INDEX.md`, `README.md` (status), `CHANGELOG.md`, `AGENTS.md` (maintenance)

---

## B. Dokumen wajib update — matriks

| File | Kapan | Apa yang harus berubah |
|---|---|---|
| `plan/qna_plan.json` | setiap task | `status`, `done_evidence`, checklist tercentang |
| `TRUTH.md` | setiap perubahan kode/data/docs | regenerate via `scripts/verify_truth.py`, jangan tangan |
| `CHANGELOG.md` | setiap wave/commit | entri tanggal + commit + apa yang landed |
| `STATUS_INDEX.md` | setiap pengukuran baru | angka + perintah + tanggal; hapus angka usang |
| `AGENTS.md` | W1, W1b, W2B, W3D, W4, W10 | konvensi, entry point, anchor arsitektur, maintenance |
| `README.md` | W1, W2A, W2C, W3E, W5 | status edge, quickstart, fitur, plan pointer |
| `CANONICAL.md` | W1, W2A, W2C, W2b, W3D | policy gate, admission, self-eval, arsitektur (tanpa angka) |
| `.gitignore` | W1b, W2A | generated/runtime ignore + whitelist docs |
| `docs/AUTHORITY.md` | W2A | tabel tier tunggal + `.gitignore:132` |
| `docs/SHIP_REVIEW.md` | W2A | strike §1.1 + CORRECTION |
| `docs/GAPS.md` | setiap penutupan gap | status `FIXED-VERIFIED` + bukti perintah |
| `dashboard/README.md` | W3E | kontrak endpoint/state UI |
| `CLAUDE.md` | W2A | pointer ≤10 baris ke `CANONICAL.md` |

---

## C. Gate sebelum mulai wave

```powershell
cd D:\repositories\Quant-Nanggroe-AI-worktree
$env:PYTHONPATH=''
.\.venv\Scripts\python.exe plan\plan_lint.py     # harus PASS
```

Bila lint `FAIL`, wave diblokir: perbaiki rencana dulu, bukan kode.

---

## D. Multi-pair live trading audit (2026-10-30)

### Skenario: Audit semua pair live MT5
**Objective:** Verify momentum_breakout_strategy trades live on MT5 for 7 pairs.

**Already verified:**
- ✅ EURUSD: SELL @ 0.21, filled, ticket=11180681626

**To verify:**
- ⏳ GBPUSD
- ⏳ XAUUSD (precious metals)
- ⏳ USDJPY (JPY pairs may have different suffix)
- ⏳ USDCAD
- ⏳ AUDUSD
- ⏳ NZDUSD

**Steps per pair:**
1. Run auto_trade_test.py with `-p <PAIR>` or modify script for each pair
2. Confirm signal (buy/sell) with confidence > 0.05
3. Confirm execution = filled with ticket
4. Check journal sync
5. Document MT5 symbol suffix per pair

### Deliverable:
- Per-pair verification report (signal, confidence, fill_price, ticket)
- MT5 symbol suffix documentation
- Journal entries for each trade
- Final verdict: which pairs trade, which need work

---

## E. Operations (existing)

---

## F. Re-planning Baru (4 Wave Evidence-Based) — *supersedes completed plan/qna_plan.json*

### WAVE 0 — Gate Truth Check (P0, blocker)
Tujuan: Pastikan plan valid sebelum split tim (sudah dilakukan):

| Deliverable | Acceptance | done_evidence |
|---|---|---|
| `python plan/plan_lint.py` | Exit code **0**, output `PASS` | Exit code + full lint output (simpan di STATE.md) |
| Snapshot keadaan | Bandingkan `TRUTH.md` vs `data/trading_permission.json` & daftar strategi terdaftar | `file:line` + isi ringkas |
| Mapping permission path | Baca penuh `engine/risk/trading_permission.py` + `engine/risk/constants.py` | `file:line` alasan deny/allow yang dipakai saat ini |

**Status:** PASS (lint exit 0, capital NO-GO confirmed, gate verified).

### WAVE 1 — Tune Strategi dengan Data Nyata (P1)
Fokus: **Hanya** strategi yang punya bukti nyata di journal/OOS.

| Deliverable | Acceptance | done_evidence |
|---|---|---|
| *Data-rich inventory* | List strategi dengan `> 0` baris journal. Pisahkan: *admitted* (1) vs *candidate*. | Query/path ke sumber data + count terukur |
| *Walk-forward* untuk top <= 2 kandidat | Split OOS/IS. Net-basis. Mendekati `MIN_OOS_PROFIT_FACTOR >= 1.28` & `MIN_OOS_TRADES >= 30`. | Walk-forward report (file path) + angka OOS PF/trades (net) |
| *Tuning minimal* | Hanya ubah param yang bisa dijustifikasi. Tolak *curve-fit*. Guard/tightening, bukan "naikin lot". | Diff + alasan per perubahan + hasil walk-forward ulang |

**Rationale:** 90/95 strategi punya 0 journal rows = terlalu mahal difilter.

### WAVE 2 — Research Strategi Baru dengan Pintu Ketat (P2)
Hanya jalan **jika** WAVE 0 PASS & WAVE 1 PASS:

| Deliverable | Acceptance | done_evidence |
|---|---|---|
| *Hypothesis sheet* per ide | 1 ide = 1 hipotesis. Definisi *edge*, kondisi market, *invalidating condition*. Ditolak kalo nggak bisa diuji. | File di workspace (path jelas) berisi hipotesis + kriteria gagal |
| *Micro-backtest terisolasi* | Data terpisah. Fokus *robustness*, bukan best-single-run. Catat *drawdown* + net-basis. | Log/run output + metrik terukur |
| *Walk-forward* | Wajib lulus bar admission. Target kearah *evidence v2*: **PF >= 1.30, >= 200 trades, net basis**. | Walk-forward report + per-hitungan |
| *Hanya lanjut ke promote* | **Hanya** lewat `scripts/promote_strategy.py`. Ship bareng *walk-forward validation* + update docs. | `promote_strategy.py` dry-run/log + files changed + docs updated |

**Rationale:** Entry point promosi udah jelas. Jangan bikin jalur bypass.

### WAVE 3 — Validasi Independent (P3)
Validasi independen dari strategi yang di-tune:

| Deliverable | Acceptance | done_evidence |
|---|---|---|
| *Independent validation* | Validasi terukur dari setiap strategy yang di-tune (walk-forward, robustness, edge). | Validation report per strategy |
| *Laporan veriktat* | Hasil spesifik validasi independen. | File hasil validasi |

**Rationale:** Gate G3 harus PASS sebelum melanjutkan.

---

## G. Rencana implementasi re-planning

**Tujuan utama:** Mengubah pendekatan dari "tune semua 107 strategi" ke "focus pada yang punya jejak nyata" dengan **evidence-based**, **gated**, dan **terukur**.

**Key outcomes:**
- ✅ Independent validation strategi dengan real data
- ✅ Evidence-based research untuk strategi baru
- ✅ Validasi independen memastikan kualitas strategi yang di-tune
- ✅ CI + security implementation
- ✅ UI + dashboard completion
- ✅ Graphify + ops implementation

**Result:** Rencana yang **fokus pada evidence**, **gated**, dan **terukur** yang **memberikan hasil nyata** dan **masuk pasar** dengan **yang benar-benar siap**.

---

## H. Overlay orkestrasi Autonomous Quant Hedge Fund

Bagian ini adalah cara menjalankan wave yang sudah ada, bukan jalur promosi, eksekusi,
atau perubahan risiko yang baru. `PLAN_TODO.md` dan `plan/qna_plan.json` tetap satu-satunya
sumber status task. Tidak ada worker yang boleh membuat SSOT kedua, menyatakan modal siap,
atau mengubah bukti menjadi izin trading.

### H1. Tujuan operasi

QNA bergerak menuju loop tertutup yang dapat diaudit:

```text
market/data observation -> hypothesis/research -> proposal -> independent validation
-> trading_permission + risk veto -> broker execution -> canonical journal
-> outcome evaluation -> demote/propose improvement -> next hypothesis
```

Setiap panah yang tidak terukur harus berhenti sebagai `MISSING`, `FAIL`, `STALE`, atau
`not reported`. Tidak ada fallback paper, angka sintetis, atau UI hijau yang menggantikan
bukti broker, jurnal, dan OOS.

### H2. Otoritas dan pemisahan peran

| Peran | Tanggung jawab | Batas keras |
|---|---|---|
| Jcode coordinator | pilih task plan, susun brief, jaga dependency, verifikasi hasil, update evidence | tidak menerima self-report sebagai bukti |
| Orca | satu-satunya dispatcher worker Claude Code dan OpenCode untuk pekerjaan ini | worker tidak boleh dijalankan melalui jalur pengganti bila Orca tidak tersedia |
| Claude Code worker | implementasi terbatas untuk safety path, backend, wiring, test perilaku | hanya `write_scope` pada brief, tidak commit/push, tidak menyentuh secret atau broker credential |
| OpenCode worker | audit read-only, inventory, dokumentasi berdasar bukti, atau perubahan kecil yang scope-nya terisolasi | gunakan konfigurasi worker minimal, tidak `git add -A`, tidak full pytest, tidak mengklaim selesai tanpa output |
| RiskManager dan trading_permission | veto final atas order dan admission strategi | tidak dapat dilonggarkan oleh agent, dashboard, API writable, atau worker |
| Operator | approval untuk tindakan irreversible, modal, credential, broker, dan perubahan deployment | tidak digantikan oleh konsensus worker |

### H3. Disiplin resource dan concurrency

1. Sebelum dispatch, coordinator memeriksa proses aktif dan kapasitas host. Proses yang
   kepemilikannya tidak jelas tidak boleh dihentikan otomatis.
2. Mulai dengan paling banyak dua worker aktif. Worker ketiga hanya setelah task sebelumnya
   tidak menjalankan test/backtest/build berat dan penggunaan host dapat diterima.
3. Hanya satu pekerjaan berat dalam satu waktu: pytest, walk-forward/backtest, dashboard
   build/typecheck, truth generator, atau scanner seluruh repo.
4. Tidak pernah menjalankan dua sesi pytest bersamaan. Worker tidak menjalankan full suite
   kecuali brief secara eksplisit meminta dan coordinator telah mengunci jalur tersebut.
5. Semua worker menerima root eksplisit `D:\repositories\Quant-Nanggroe-AI-worktree` dan
   peringatan bahwa path decoy dapat ada di bawah `D:\D\repositories`.

### H4. Brief worker wajib

Setiap dispatch Orca harus memiliki brief yang berisi:

- `task_id`, objective satu kalimat, wave dan dependency plan;
- `read_scope` dan `write_scope` tertutup, termasuk daftar file yang dilarang;
- acceptance command spesifik dan hasil yang diharapkan;
- larangan: commit, push, `git add -A`, perubahan `.env`/credential, bypass kill switch,
  bypass permission, perubahan lot/risiko, atau order broker;
- format laporan: status, diff, command output verbatim, `file:line`, dan `UNVERIFIED` untuk
  semua yang belum dibuktikan.

Worker yang melewati scope atau tidak membawa bukti ditolak. Kegagalan dua kali pada task
yang sama menghasilkan ganti worker/model atau pecah task, bukan pengulangan tanpa batas.

### H5. Urutan wave dan lane delegasi

| Urutan | Gate | Lane yang boleh paralel | Bukti keluar |
|---|---|---|---|
| O0 | plan lint + truth/permission read | coordinator saja | task yang benar-benar eligible dan brief tertutup |
| O1 | inventory journal dan evidence | audit strategi, audit wiring, audit docs secara read-only | daftar measured vs unmeasured, tanpa tuning |
| O2 | strategy candidate memiliki data nyata | satu worker walk-forward, satu worker independent validation | laporan net-basis dan hasil reproducible |
| O3 | permission tetap deny-by-default | safety/wiring implementation dan test perilaku | reason code, veto path, dan acceptance nyata |
| O4 | API contract stabil | backend route dan dashboard lane dengan kontrak bersama | UI empat-state memakai data nyata atau fail-closed |
| O5 | code/data change sudah diverifikasi | documentation lane dan vault-sync | dokumen authority selaras, vault mirror selesai |
| O6 | semua evidence terhimpun | coordinator saja | plan lint, scoped tests, truth regeneration/check, diff review, verdict jujur |

O2 tidak boleh berjalan sebelum O1 membuktikan kandidat berdata. O3 tidak boleh mengubah
bar permission atau menulis `data/trading_permission.json` selain melalui jalur promosi yang
diizinkan. O4 tidak boleh menyembunyikan failure dengan default `0`, string kosong, atau
status sukses palsu.

### H6. Documentation, truth, dan vault

1. Setelah wave yang mengubah kode, data, atau dokumentasi, jalankan generator `TRUTH.md`.
   Jangan hand-edit generated truth.
2. `CANONICAL.md` hanya policy dan anchor, bukan angka pengukuran. `STATUS_INDEX.md` mencatat
   defect/verdict dengan command dan tanggal. Dokumen superseded tidak boleh dipakai sebagai
   dasar keputusan tanpa verifikasi code/TRUTH.
3. Setiap perubahan dokumentasi mengikuti whitelist `.gitignore`; cek `git check-ignore -v`
   untuk dokumen baru sebelum menulisnya.
4. Setelah satu wave selesai dan evidence sudah diverifikasi, jalankan `/skill:vault-sync`.
   Sinkronisasi adalah mirror pengetahuan, bukan bukti bahwa perubahan berhasil.

### H7. Definition of done per wave

Sebuah wave hanya selesai bila semua kondisi berikut terpenuhi:

1. coordinator membaca diff dan memverifikasi bahwa setiap file berada dalam write scope;
2. acceptance command yang relevan dijalankan setelah perubahan, dengan output baru;
3. test perilaku menjalankan jalur nyata yang berubah, bukan hanya assertion sumber;
4. `plan/plan_lint.py` exit 0 sebelum dan sesudah wave;
5. `plan/qna_plan.json` memiliki `done_evidence`, dokumen wajib diperbarui, dan verdict
   menyatakan batas yang masih `UNVERIFIED`;
6. tidak ada claim live-ready atau perubahan permission/risk tanpa bukti gate yang berlaku.

### H8. Doc sync wave (2026-11-12)
1. README.md, CHANGELOG.md, PLAN_TODO.md, plan/opencode/ORCHESTRATION_QNA_AUTONOMOUS.md synced to AGENTS.md orchestration section.
2. Obsidian vault D:\Obsidian\DhaherLabs\Quant-Nanggroe-AI\repo-docs refreshed: AGENTS.md, TRUTH.md, STATUS_INDEX.md, PLAN_TODO.md (front-matter).
3. Verification gates re-run; results in task report.

### H9. RISET integration + kill-switch fix (2026-11-12)
1. RISET bundle (21 files) synthesized into plan: C:\Users\Hi\.opencode\plan\RISET_QNA_INTEGRATION_PLAN.md.
2. Kill-switch gap fixed: LEVEL_2/LEVEL_3 now cancels resting orders via _cancel_pending_at_boundary (136 tests pass).
3. MT5 account identity resolved: tradable account 113901763 (MetaQuotes-Demo); FundedElite 214157 hard-denied.
4. Capital verdict doc updated: MT5 identity RESOLVED; capital still NO-GO (OOS evidence gate shut).
5. Superseded docs archived: 71 total moved to docs/archive/ (INDEX.md maintained).
6. Vault sync script + tests added (scripts/sync_obsidian_vault.py, tests/test_obsidian_vault_sync.py) — 3/3 pass.
7. All gates green: quality 1214 files, phantom 0 new, truth up-to-date, targeted pytest 198+189+136 pass.

### H10. Architecture reconstruction plan (2026-11-12)
1. External analysis confirms two agent architectures (engine/agentic vs agents/), scheduler duplication risk, self-improvement call graph unverified.
2. Proposed target: Agents propose -> Consensus evaluates -> Risk authorizes -> Execution executes -> Verified outcomes teach. Supervisor separated from trading cycle.
3. Next audit (P0): trace every agent from registration -> invocation -> consensus -> risk -> execution -> broker. Produce conflict register with file:line. Read-only, no commits, no Rust rewrite, no destructive cleanup.
4. Plan doc updated: plan/opencode/ORCHESTRATION_QNA_AUTONOMOUS.md (Architecture reconstruction section).

### H11. Full plan — wiring, UI, strategy, docs, tidy, archive, orphan, verification, vault sync (2026-11-13)
1. Wiring (backend): one authoritative scheduler with process lock; all order_send through ExecutionManager; exit_manager advisory-only (documented). Kill-switch gap fixed; phantom imports fixed; DXY composite removed; regime classes deleted.
2. UI (dashboard/src, omp-owned): 5 primary screens + Today screen; honesty sweep (null→—, loading→skeleton, empty→cause+action). Plan: docs/UI_PLAN_v8.0.21.md + dashboard/UI_ROADMAP.md.
3. Strategy: weekly dossiers (T1); clear OOS PF≥1.30 net over ≥200 trades + walk-forward split review; admission signed CEO+CRO → permission map. Dossier template created.
4. Docs: retire 86 superseded docs (71 archived); create docs/adr/; fix 11 contradictions; consolidate RISET+architecture into CANONICAL.md.
5. Tidy/archive: 71 .md moved to docs/archive/ with INDEX.md; .gitignore whitelist added.
6. Orphan handling: DXY composite removed; regime classes deleted; pipeline/ absent (G-03 resolved); live_engine.py status unknown (audit pending); reconcile two agent architectures; trace self-improvement call graph.
7. Verification: each wave: plan_lint PASS, scoped tests, truth regen, diff review. Kill-switch drill in test env. Broker reconciliation daily.
8. Vault sync: scripts/sync_obsidian_vault.py (one-directional, schema, idempotent) + test (3/3 pass). Sync after every wave.
9. Plan documents: PLAN_TODO.md, plan/qna_plan.json, plan/plan_lint.py (single source). All plan docs in plan/ and plan/reports/.
10. Autonomous criteria: self-improving (AutoRegistry+StrategyEvolver+SelfFineTuner, call graph unverified), self-learning (TradeLifecycleManager, unverified), self-trading (ExecutionManager→broker, needs single scheduler+no bypass), self-evaluating (OOS gate+walk-forward+kill-switch drill, needs human sign-off).
11. Execution order (do not reverse): I2 commit fix set → scheduler process lock → execution bypass → signal contract → Today screen + honesty sweep → kill-switch drill → weekly dossiers → strategy admission (human-gated).
12. Must NOT: open capital gate before OOS evidence; add strategies before walk-forward harness real; wire DXY without consumer; allow SMA fallback (fixed).
13. Status: Phase 0-1 mature. Phase 2-6 depend on Phase 1. Critical blockers: 340 unresolved exits + scheduler duplication.

### H11. CEO assessment — autonomous quant hedge fund readiness (2026-11-13)
**What is mature:** Safety rails (fail-closed gates, kill switch, account policy), documentation authority ladder, verification mechanics (quality/phantom/truth gates), Obsidian vault sync.

**What is NOT mature (blocks autonomy):**
1. No measurable edge. Best OOS candidate PF 0.999/131 trades vs 1.30/200 bar. 904 journal rows: 340 unresolved, 122 unknown attribution, 328 collapsed to "ensemble".
2. Execution bypass: raw mt5.order_send in orders.py, multipair.py, main.py, cot_position_guard.py, pending_orders.py, scripts/ — gates present but no journal/audit.
3. Scheduler duplication: 3 schedulers can run concurrently with no process lock.
4. Regime classifier blind to DXY (dead code removed; regime classes deleted).
5. Signal contract inconsistent: backtest SMA fallback fixed (fail-loud); walk-forward fit() per fold unverified; trading_permission.json lacks evidence hash/approval freshness.
6. No "Today" screen in UI (42 pages, no single operator view).

**CEO priority order (do not reverse):**
1. Resolve 340 unresolved exits (data-integrity defect, not P&L correction).
2. Commit fix set (I2): fresh clone must import cleanly.
3. Scheduler process lock (most dangerous if daemon + API run together).
4. Execution bypass: all order_send through ExecutionManager.
5. Signal contract: real refit per fold, evidence hash in permission map.
6. Today screen + honesty sweep (omp-owned).

**Must NOT do:** open capital gate before OOS evidence; add strategies before walk-forward harness real; wire DXY to dead regime classes (already deleted); allow SMA fallback in backtest (fixed).

**Verdict:** Phase 0-1 (truth + integrity) mature. Phase 2-6 depend on Phase 1. Critical blockers: 340 unresolved exits + scheduler duplication.

### H12. Strategy + UI research (2026-11-13)
Full report: plan/reports/STRATEGY_UI_RESEARCH.md.

**Strategies (~175 families):**
- 1 admitted live: momentum (PF 1.530, 453 OOS trades, v2 evidence).
- 4 journal-traded, unvalidated: mean_reversion (32), smc (21), momentum_breakout (25), aroon (7) — need validation-first.
- 57 archived (not live).
- ~22 planned LIVE-CANDIDATE (cointegration, volatility models, carry, HRP, meta-labelling) — no dedicated UI yet.

**UI (42 routes):**
- Only ~18/41 fully honesty-compliant (4-state contract).
- Missing: Today screen, Evidence page, Attention queue, Decision log.
- 23 routes partially compliant (hardcoded values, ?? operators on nullable metrics).

**Cross-reference gaps:**
- Strategy families (cointegration, vol models, carry, HRP, meta-labelling) have no dedicated UI screen.
- Infra screens (vector, memory, scheduler, channels) have no strategy counterpart (expected).

**Recommendation:** Don't add new strategy families until existing 4 journal-traded strategies are validated. Don't add UI screens until Today + Evidence + Attention queue are live.
- No code/safety-gate edits; no commit.

### H13. Multi-broker multi-account plan (2026-11-14)
Full plan: plan/MULTI_BROKER_MULTI_ACCOUNT_PLAN.md.

### H14. Execution + verification wave (2026-11-14)
1. Walk-forward per-fold fit() added (rolling + CPCV branches). Stateless strategies unaffected.
2. Evidence freshness check added (MAX_EVIDENCE_AGE_DAYS=90, EVIDENCE_STALE/TIMESTAMP_REQUIRED/MALFORMED).
3. Scheduler cross-process lock added (candle_scheduler + scheduler + app.py lifespan).
4. Dead DXY composite removed (market_context.py). Regime classes deleted (macro_regime.py, ensemble.py).
5. Phantom imports fixed (config_source → risk_config; removed non-existent system from __init__/app.py).
6. Backtest SMA silent fallback → fail-loud (re-raise).
7. Kill-switch pending cancel fixed (LEVEL_2/3 cancels resting orders).
8. 71 superseded .md archived (docs/archive/ + INDEX.md).
9. GAPS.md updated (G-90–G-95).
10. All gates green: quality 1213/0, phantom 0 new, truth up-to-date, targeted pytest 523 pass, vault sync 1 updated/5 skipped.

**Scope:**
1. Auto-detect broker & account: MT5 auto-detect via account_info/terminal_info; other brokers via discover_accounts() API. Unified account_ledger.json registry.
2. Broker abstraction: discover_accounts()/discover_symbols() in broker ABC; MT5/Alpaca/IBKR/OANDA adapters.
3. UI toggle: GET /api/accounts/ledger, POST /api/accounts/{login}/toggle, POST /api/accounts/discover. Dashboard + native GUI account management page.
4. Multi-account simultaneous trading: ExecutionManager per-account routing + fan-out; per-account risk limits; per-account journal tagging; global kill switch.
5. Autonomous evaluation: per-account metrics (win rate, PF, drawdown, Sharpe); per-account strategy admission; reallocation suggestions (human approval for capital moves).

**Safety:** FundedElite 214157 hard-denied. No auto-enable of newly discovered accounts. Per-account risk enforced independently. Global kill affects all accounts.

**Phases:** P0 auto-detect → P1 broker abstraction → P2 UI toggle → P3 multi-account execution → P4 autonomous evaluation → P5 native GUI.

**Status:** Planning phase. Not started. Requires build agent. Human-gated: new broker credentials, simultaneous trading approval per account.

### H14. Exness broker integration plan (2026-11-14)
Full plan: plan/EXNESS_BROKER_INTEGRATION_PLAN.md.

**Scope:**
1. RSA signing helper (EXN-SIGN-VERSION 1) per Exness spec. Test with read-only account config.
2. Host discovery on api.exness.com → account Access Point. Cache per account.
3. Account discovery → populate account_ledger.json (account #26000014437).
4. Trading endpoints: place_order, close_position, modify_position, get_positions, get_history.
5. Broker factory integration: add ExnessBroker alongside MT5/Alpaca/IBKR/OANDA.
6. UI toggle: reuse existing account management endpoints.
7. Behavioral tests (signing, discovery, order placement mocked, fail-closed on auth failure).

**Safety:** API secret from env (EXNESS_API_SECRET) or key file, never hardcoded. gitleaks in CI. Rate limiting on 429/503. Fail-closed: 401 → unavailable, 404 → remove from ledger. No auto-enable. FundedElite 214157 hard-denied (not affected).

**Credentials:** C:\Users\Hi\Desktop\exnesss api.txt (account #26000014437, API key exnsk-..., DNS api.exness.com / api.exness-api.com). Do not commit.

**Status:** Planning phase. Not started. Requires build agent. Human-gated: API secret storage, simultaneous trading approval per account. Cross-reference: plan/MULTI_BROKER_MULTI_ACCOUNT_PLAN.md.
