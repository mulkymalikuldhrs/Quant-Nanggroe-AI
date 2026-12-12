"""Write operator actions to the shared audit trail.

An action that changes tradability or halts the system must leave a durable
record. Failures here are logged but never alter the action's response: the
audit sink is evidence, not the authority that performs the action.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def record(
    app: Any,
    layer: str,
    severity: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        from quant_nanggroe.services import get_audit_logger

        audit = get_audit_logger(app)
        audit.log(layer, severity, message, details or {})
        # An operator action may be the only audit event of a session. Do not
        # let it sit in the process buffer until the INFO batch threshold.
        audit.flush_pending()
    except Exception:
        logger.exception("audit_record_failed message=%s", message)
