# Audit 08 - tests_b

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **292** (2,560,689 bytes, 292 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **33**; NotImplemented: **0**; mock references: **1789**; TODO/FIXME: **0**; placeholders: **5**; secret-pattern hits: **9**
- Byte-identical groups inside this slice: **0**

## Findings

### Secret-pattern hits (values never printed)

- `tests/test_weekly_secret_scan.py` — 9 hit(s); classify fixture vs live before acting.

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `tests/test_account_connections.py` | 15 | mock | `def store(tmp_path, monkeypatch):` |
| `tests/test_account_connections.py` | 19 | mock | `monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))` |
| `tests/test_account_connections.py` | 20 | mock | `monkeypatch.setattr(credentials, "_restrict_windows_acl", lambda _path: None)` |
| `tests/test_account_connections.py` | 21 | mock | `monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)` |
| `tests/test_account_connections.py` | 209 | mock | `def test_patch_invalid_payload_keeps_registration(store, monkeypatch):` |
| `tests/test_account_connections.py` | 235 | mock | `monkeypatch.setattr(connections, "build_broker", lambda rec: object())` |
| `tests/test_account_connections.py` | 242 | mock | `monkeypatch.setattr(connections, "update_connection", boom)` |
| `tests/test_account_connections.py` | 253 | mock | `def test_mt5_discovery_never_grants_execution_and_public_gates_type(monkeypatch):` |
| `tests/test_account_connections.py` | 262 | mock | `monkeypatch.setattr(account_discovery, "discover_accounts", lambda *a, **k: [account])` |
| `tests/test_account_connections.py` | 263 | mock | `monkeypatch.setattr(connections, "_verdict", lambda *a, **k: {"may_trade": True})` |
| `tests/test_account_connections.py` | 276 | mock | `def test_mt5x_connect_refuses_identity_mismatch(monkeypatch):` |
| `tests/test_account_connections.py` | 281 | mock | `monkeypatch.setattr(broker, "_call", lambda *a, **k: {"healthy": True})` |
| `tests/test_account_connections.py` | 282 | mock | `monkeypatch.setattr(` |
| `tests/test_account_connections.py` | 294 | mock | `def test_mt5x_connect_refuses_non_numeric_snapshot_login(monkeypatch):` |
| `tests/test_account_connections.py` | 299 | mock | `monkeypatch.setattr(broker, "_call", lambda *a, **k: {"healthy": True})` |
| `tests/test_account_connections.py` | 300 | mock | `monkeypatch.setattr(` |
| `tests/test_account_connections.py` | 312 | mock | `def test_mt5_monitor_never_touches_exchange_manager(monkeypatch):` |
| `tests/test_account_connections.py` | 317 | mock | `monkeypatch.setattr(account_discovery, "discover_accounts", lambda *a, **k: [])` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
