"""Self-evaluation API route — the measured record, read-only.

Contract: **always 200**. "Nothing has been measured yet" and "the record
cannot be read" are answers about the book, so they are served as data
(``state: "insufficient_data"``, ``usable: false``, plus the reason and the
error name) rather than as an HTTP failure. Two reasons this is not pedantry:

  * a 5xx would teach the dashboard to render "backend broken" where the truth
    is "do not trust this book", and the UI has no way to recover the detail;
  * ``qna_status.py`` already set the rule for this API ("Never 500s — every
    sub-block is wrapped"), and two status surfaces disagreeing about what
    "unknown" looks like is how an operator learns to ignore both.

``self_eval.api_payload`` is total: it returns the unavailable shape for a
missing, unreadable or off-schema file. The ``except`` below is the last line
of defence for a path that throws something the engine did not anticipate
(e.g. a directory where a file is expected); it keeps the 200 and names the
error instead of hiding it behind "unknown".

Read-only by design. A record is produced by the cadence that owns the book
(`self_eval.record`), never by a request: an HTTP caller cannot choose the
window, the margin or the baseline, so it cannot move a finding.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter

from quant_nanggroe.engine.analytics import self_eval as self_eval_engine

logger = logging.getLogger(__name__)
router = APIRouter()

#: Redirects the read for tests and for a deployment whose data dir differs
#: from the repo checkout. Same style as the dashboard's QNA_* path overrides.
STATE_PATH_ENV = "QNA_SELF_EVAL_STATE_PATH"


def state_path() -> Path:
    """The state file this surface reports on."""
    override = (os.environ.get(STATE_PATH_ENV) or "").strip()
    return Path(override) if override else Path(self_eval_engine.DEFAULT_STATE_PATH)


@router.get("/self-eval")
async def get_self_eval() -> dict:
    """Return the latest self-evaluation record, verbatim, or why there is none."""
    path = state_path()
    try:
        return self_eval_engine.api_payload(path, now=datetime.now(timezone.utc))
    except Exception as exc:  # pragma: no cover - api_payload is total
        logger.exception("self_eval_api_payload_failed: %s", path)
        return self_eval_engine.unavailable_payload(
            f"self-eval record could not be served: {path}: {exc}",
            error=type(exc).__name__,
        )
