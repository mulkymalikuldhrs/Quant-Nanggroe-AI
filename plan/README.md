> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# PLAN SYSTEM — cara agent lain memakai rencana ini

**Sumber tunggal:** `qna_plan.json` (struktur, task, checklist, context pack).
**Validator:** `python plan_lint.py` — exit 1 bila rencana anomali/tidak lengkap.
**Dokumen naratif:** `UNIFIED_MASTER_PLAN.md` (satu-satunya rencana; rencana lain di `archive/`).

## Aturan untuk setiap agent yang mengambil task

1. `python plan_lint.py` harus PASS sebelum mulai.
2. Buka task by id di `qna_plan.json`. **Jangan baca ulang seluruh repo/dokumen** — pakai `context`:
   - `path#anchor` → baca file di anchor itu saja.
   - `graphify: <query>` → query graph di `graphify-out/graph.json` (node/community/source_file) untuk menemukan pemanggil/keluarga modul tanpa grep buta.
   - `report: <path>` → laporan audit yang sudah memuat `file:line`.
3. Kerjakan `checklist` berurutan; setiap item punya `command` + `expected`. Jangan tandai selesai tanpa menjalankan command-nya.
4. `acceptance` adalah syarat minimum task; `negative_control` membuktikan gate bisa menolak.
5. Hanya menulis di `write_scope`. Di luar itu → handoff, bukan edit.
6. Setelah selesai: ubah `status` task + isi `done_evidence` (path bukti nyata), lalu jalankan `plan_lint.py` lagi.

## Field task

| Field | Arti |
|---|---|
| `id`, `wave`, `pod` | identitas + pemilik |
| `title` | satu kalimat |
| `status` | pending / in_progress / blocked / done |
| `deps` | task yang harus selesai lebih dulu (DAG; lint menolak siklus) |
| `context` | file#anchor, graphify query, report path — **wajib** |
| `checklist` | **[teks, command, expected]** — minimal 2 untuk task non-done |
| `acceptance` | command yang membuktikan task selesai |
| `negative_control` | bukti gate bisa gagal |
| `write_scope` | path yang boleh diubah |
| `done_evidence` | path bukti (wajib saat status=done) |

## Anomali yang dideteksi lint

- task tanpa context/checklist/acceptance; checklist bukan `[text, command, expected]`
- dependency hilang / siklus
- wave tanpa gate; wave done tapi evidence kosong
- status done tanpa bukti; bukti path tidak ada
- task tidak terpetakan ke domain readiness (skor 100 tidak bisa dihitung)
- domain uang (risk/edge/execution/ledger/selfeval) tidak ada
- context path tidak ditemukan di repo
- plan meta stale vs git HEAD (commit graph bergeser)

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->


## OMP planning protocol — amendment 2026-11-25

The active strategic direction and required execution gates are defined in `UNIFIED_MASTER_PLAN.md` §§37–38. These sections supersede earlier contradictory priority/sequencing statements.

Before implementation, OMP must:
1. Reconcile the narrative roadmap (§37) with this machine ledger.
2. Create Q0–Q9 waves/tasks with explicit dependencies, owners, write scopes, context, checklist commands, acceptance, negative controls, and evidence paths.
3. Reconcile existing task statuses against current files and rerun acceptance where evidence is missing.
4. Preserve dirty worktree changes and all untracked files.
5. Run `python plan/plan_lint.py` and record the actual output.
6. Present the critical path, parallel work, blockers, and founder decisions before broad implementation.

Do not treat the 848-line pre-amendment plan, old task counts, or old PASS statements as a current baseline. The current baseline must be captured under Q0. Do not create a competing plan file. Do not start broad cleanup, Rust porting, external-repository adoption, or trading-state changes during the planning stage.


## Autonomous execution

- OMP execution contract: `AGENTS.md` §13 and `QNA_AUTONOMOUS_EXECUTION_CHARTER.md`.
- OMP is coordinator and sole final writer of shared files. Orca workers are authorized for independent non-overlapping slices under `AGENTS.md` §16 (max three concurrent); they may not edit another worker's files or commit/push. Historical OpenCode prompts live under `docs/archive/` and are not active contracts.
- Bounded autonomy and completion definition: `QNA_AUTONOMOUS_EXECUTION_CHARTER.md`

These instructions do not override `AGENTS.md`, `CANONICAL.md`, or founder-reserved decisions. OMP owns task assignment, DAG integration, implementation, and evidence.
