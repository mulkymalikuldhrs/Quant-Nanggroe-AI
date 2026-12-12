#!/usr/bin/env python3
"""Realtime QA monitor for the API and dashboard.

Polls both services and tails the API/UI log trees between ticks, so an
operator (or CI) sees request-level activity as it happens instead of only
after the fact. Read-only: it opens no order, permission, risk or account path.

Usage:
    python scripts/qa_live_monitor.py --seconds 60
    python scripts/qa_live_monitor.py --seconds 300 --jsonl logs/qa/live.jsonl

Exit codes:
    0  no anomaly recorded
    1  at least one anomaly (5xx, 429, traceback) or an unhealthy endpoint
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_ROOTS = ("logs/backend/api", "logs/ui")
STATUS_LINE = re.compile(r'"status":\s*(\d{3})')
ANOMALY_LINE = re.compile(r"Traceback \(most recent call last\)|unhandled_exception")
ANOMALY_STATUSES = {429}
# 503 is QNA's fail-closed refusal (MT5/broker absent, no validated strategy).
# It is expected in this deployment, so it is reported, not alarmed.
REFUSAL_STATUSES = {503}


def probe(url: str, timeout: float = 3.0) -> tuple[int, int]:
    """Return (HTTP status, elapsed ms). Status 0 means the request failed."""
    started = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            resp.read(1)
            status = resp.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except (urllib.error.URLError, TimeoutError, OSError):
        status = 0
    return status, int((time.monotonic() - started) * 1000)


def classify_line(line: str) -> str:
    """Return 'ok', 'anomaly' or 'ignore' for one log line.

    4xx refusals are normal fail-closed audit events (404 stale client, 503
    MT5 absent); 5xx, 429 and tracebacks are the anomalies this monitor exists
    to surface.
    """
    if ANOMALY_LINE.search(line):
        return "anomaly"
    match = STATUS_LINE.search(line)
    if not match:
        return "ignore"
    status = int(match.group(1))
    if status in REFUSAL_STATUSES:
        return "ok"
    if status in ANOMALY_STATUSES or status >= 500:
        return "anomaly"
    return "ok"


class LogTail:
    """Incremental reader over the log tree: only new bytes are examined."""

    def __init__(self, roots: tuple[str, ...] = LOG_ROOTS):
        self.roots = [ROOT / root for root in roots]
        self.offsets: dict[Path, int] = {}

    def _files(self) -> list[Path]:
        out: list[Path] = []
        for root in self.roots:
            if root.is_dir():
                out.extend(p for p in root.rglob("*.log") if p.is_file())
        return out

    def drain(self) -> dict[str, int]:
        counts = {"lines": 0, "ok": 0, "anomaly": 0, "ignore": 0, "files": 0}
        for path in self._files():
            try:
                size = path.stat().st_size
            except OSError:
                continue
            start = self.offsets.get(path, 0)
            if size < start:  # rotated or truncated
                start = 0
            if size == start:
                continue
            try:
                with path.open("rb") as fh:
                    fh.seek(start)
                    chunk = fh.read(size - start)
            except OSError:
                continue
            self.offsets[path] = size
            text = chunk.decode("utf-8", "replace")
            counts["files"] += 1
            for line in text.splitlines():
                counts["lines"] += 1
                counts[classify_line(line)] += 1
        return counts


def run(
    api: str,
    dashboard: str,
    seconds: float,
    interval: float,
    jsonl: Path,
) -> int:
    tail = LogTail()
    tail.drain()  # baseline: do not blame this run for older lines
    deadline = time.monotonic() + seconds
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    anomalies = 0
    print(f"monitor start {datetime.now(timezone.utc).isoformat(timespec='seconds')} "
          f"api={api} dashboard={dashboard} seconds={seconds:g}")
    with jsonl.open("a", encoding="utf-8") as sink:
        while time.monotonic() < deadline:
            api_status, api_ms = probe(f"{api}/health")
            dash_status, dash_ms = probe(f"{dashboard}/")
            counts = tail.drain()
            unhealthy = (
                api_status == 0
                or (api_status >= 500 and api_status not in REFUSAL_STATUSES)
                or dash_status != 200
            )
            if counts["anomaly"] or unhealthy:
                anomalies += 1
            record = {
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "api_status": api_status,
                "api_ms": api_ms,
                "dashboard_status": dash_status,
                "dashboard_ms": dash_ms,
                "log_lines": counts["lines"],
                "log_ok": counts["ok"],
                "log_anomaly": counts["anomaly"],
                "log_files": counts["files"],
            }
            sink.write(json.dumps(record) + "\n")
            sink.flush()
            flag = "ANOMALY" if (counts["anomaly"] or unhealthy) else "ok"
            print(
                f"{record['ts']} {flag:7s} api={api_status}({api_ms}ms) "
                f"ui={dash_status}({dash_ms}ms) new_lines={counts['lines']} "
                f"anomaly_lines={counts['anomaly']}"
            )
            time.sleep(interval)
    print(f"monitor done: anomaly_ticks={anomalies}")
    return 1 if anomalies else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--dashboard", default="http://127.0.0.1:3000")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--jsonl", default=str(ROOT / "logs" / "qa" / "live_monitor.jsonl"))
    args = ap.parse_args()
    if args.seconds <= 0 or args.interval <= 0:
        raise SystemExit("--seconds and --interval must be positive")
    return run(args.api, args.dashboard, args.seconds, args.interval, Path(args.jsonl))


if __name__ == "__main__":
    raise SystemExit(main())
