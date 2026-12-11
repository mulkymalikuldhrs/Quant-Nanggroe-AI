# Disk cleanup — 2026-12-08

Purpose: reach the ADR-009 6 GB free-space gate before resuming Rust compilation.

| Field | Value |
|---|---|
| Free before | 2.5 GB of 118 GB |
| Free after | 7.4 GB |
| Terminal | `terminal64.exe` confirmed not running before deletion |
| Terminal ID | `D0E8209F77C8CF37AD8BF550E51FF075` |

## Deleted

| Path | Size | Regeneration |
|---|---|---|
| `%APPDATA%\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075\bases\ValetaxIntl-Live2` | 2.9 GB | Broker history re-downloads on next terminal launch; accounts, configs, and `bases\Default` untouched |
| `rust/app/target` | 627 MB | `cargo build` |
| `rust/qna-atr-sl/target` | 213 MB | `cargo build` |
| `rust/qna-quick-veto/target` | 213 MB | `cargo build` |
| `rust/qna-risk-core/target` | 16 MB | `cargo build` |
| `rust/qna-trading-profile/target` | 212 MB | `cargo build` |
| `rust/qna-vix-gate/target` | 215 MB | `cargo build` |

No source, dataset, journal, credential, account file, or `bases\Default` history was
deleted. No broker server, account binding, or trading state was changed.
