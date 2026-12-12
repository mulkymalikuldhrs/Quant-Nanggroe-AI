# Audit 16 - scripts_a

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **108** (1,032,326 bytes, 95 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **19**; NotImplemented: **0**; mock references: **0**; TODO/FIXME: **6**; placeholders: **6**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `scripts/AUTO_RELEASE_SYSTEM.py` | 612 | unknown_signal_kwarg | `parser.add_argument("--skip-tests", action="store_true", help="Skip test execution")` |
| `scripts/AUTO_RELEASE_SYSTEM.py` | 613 | unknown_signal_kwarg | `parser.add_argument("--no-backup", action="store_true", help="Skip backup creation")` |
| `scripts/AUTO_RELEASE_SYSTEM.py` | 614 | unknown_signal_kwarg | `parser.add_argument("--no-increment", action="store_true", help="Skip version increment")` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 276 | unknown_signal_kwarg | `metadata = ContentMetadata(` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 449 | unknown_signal_kwarg | `metadata = await self._get_metadata(content_id)` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 505 | unknown_signal_kwarg | `metadata = dict(zip(columns, row))` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 515 | unknown_signal_kwarg | `metadata = await self._get_metadata(content_id)` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 721 | unknown_signal_kwarg | `metadata = dict(zip(columns, row))` |
| `scripts/ENHANCED_ECOSYSTEM_INTEGRATION.py` | 883 | unknown_signal_kwarg | `metadata = content_data['metadata']` |
| `scripts/alpha_destruction.py` | 487 | unknown_signal_kwarg | `parser.add_argument("--real", action="store_true",` |
| `scripts/alpha_destruction.py` | 491 | unknown_signal_kwarg | `parser.add_argument("--walk-forward", action="store_true",` |
| `scripts/anomaly_reporter.py` | 616 | unknown_signal_kwarg | `parser.add_argument("--status", action="store_true", help="Show last anomaly report without re-running")` |
| `scripts/anomaly_reporter.py` | 617 | unknown_signal_kwarg | `parser.add_argument("--clear", action="store_true", help="Remove all anomaly_alert files, reset alert_count")` |
| `scripts/anomaly_reporter.py` | 619 | unknown_signal_kwarg | `parser.add_argument("--quiet", action="store_true", help="Suppress stdout, only write files")` |
| `scripts/audit_ohlcv_authenticity.py` | 89 | unknown_signal_kwarg | `ap.add_argument('--json', action='store_true', help='emit JSON instead of a table')` |
| `scripts/audit_pipeline_visibility.py` | 1157 | unknown_signal_kwarg | `ap.add_argument("--no-sweep", action="store_true")` |
| `scripts/auto-review.sh` | 70 | todo | `echo "## 5. TODO/FIXME Audit"` |
| `scripts/auto-review.sh` | 72 | todo | `grep -rn "TODO\\|FIXME\\|XXX\\|HACK\\|WORKAROUND" "$REPO/quant_nanggroe/" --include="*.py" 2>/dev/null \| head -20 \| while IFS=: read -r f line rest; do` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
