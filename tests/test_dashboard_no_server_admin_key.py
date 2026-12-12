"""Regression: the dashboard server must never own a backend credential.

A prior implementation read ``QNAI_API_KEY``/``QNA_ADMIN_API_KEY`` in every
Next.js route handler and injected it into backend calls, which granted ADMIN
to any anonymous browser that could reach the dashboard. Those names must not
appear anywhere under ``dashboard/src`` again.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_SRC = ROOT / "dashboard" / "src"
FORBIDDEN = ("QNAI_API_KEY", "QNA_ADMIN_API_KEY")


def _sources() -> list[Path]:
    return sorted(
        p
        for p in DASHBOARD_SRC.rglob("*")
        if p.is_file() and p.suffix in {".ts", ".tsx", ".js", ".mjs"}
    )


def test_dashboard_sources_exist() -> None:
    assert DASHBOARD_SRC.is_dir()
    assert _sources(), "no dashboard TypeScript sources found"


def test_no_server_admin_key_reads() -> None:
    hits: list[str] = []
    for path in _sources():
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for token in FORBIDDEN:
                if token in line:
                    hits.append(f"{rel}:{lineno}: {line.strip()}")
    assert not hits, "dashboard still references a server admin key:\n" + "\n".join(hits)


def test_client_key_is_browser_supplied_only() -> None:
    client = (DASHBOARD_SRC / "lib" / "api-client.ts").read_text(encoding="utf-8")
    # The key comes from localStorage and is sent by the caller; it is never
    # sourced from a build-time NEXT_PUBLIC_* variable.
    assert 'localStorage.getItem("qna-api-key")' in client
    assert "NEXT_PUBLIC_QNA" not in client
