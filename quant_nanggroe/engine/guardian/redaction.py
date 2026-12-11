"""Credential scrubbing for everything the guardian says.

A `CheckResult.detail` is not an internal string. `Guardian.run_once` appends
it to `logs/guardian.log` (`core.py:90-95`), `POST /api/guardian/dispatch`
returns it in a response body (`api/routes/agents.py`, and
`api/health.py:663` `results=[r.to_dict() ...]`), and `_write_issue` pastes it
into a `.md` that is handed to a spawned coding agent. Every one of those is a
place a broker login ends up in a file that survives the process.

This check already leaked one: `check_mt5` printed `login=<account>` into its
detail (`checks.py:191-193`). The same hazard is structural, not a typo —
`check_kill_switch` echoes the kill-switch `reason` verbatim, and that string is
authored by operators and broker libraries. So the guard belongs where the
value enters the type, not on the one line that got it wrong:

`CheckResult.__post_init__` runs every `detail` and `hint` through `scrub`.
A future check cannot leak by forgetting to sanitise.

Two mechanisms, because either alone leaks:

* **key=value shape** — `login=12345678`, `server: "MetaTrader-Demo"` is
  replaced wherever it appears in free text. Catches a value this process has
  never heard of.
* **literal value** — every credential-shaped value in the environment is
  substituted out. Catches a bare secret with no key beside it, which is what a
  logger that prints a single field on its own line produces.

The key name is kept and the value replaced: an operator still needs to know
*which* field failed, and that fact is not the secret.
"""

from __future__ import annotations

import os
import re

REDACTED = "[redacted]"

#: A credential followed by its value. The key list matches the one the API
#: monitor already applies (`api/routes/monitor.py:255-258`) so the two
#: surfaces agree on what "credential-shaped" means — a detail that is scrubbed
#: out of the guardian log must also never reach the monitor response.
_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b(login|password|passwd|pwd|secret|token|api[_-]?key|account"
    r"|server|host)\b\s*[:=]\s*(\"[^\"]*\"|'[^']*'|[^\s,;)\]}]+)"
)

#: Values are matched literally, so a bare secret with no key next to it
#: (a login printed on its own line) is still caught. Six characters minimum:
#: below that a substring match would redact ordinary words.
_CREDENTIAL_ENV_SUFFIXES = (
    "SECRET", "KEY", "LOGIN", "PASSWORD", "SERVER", "TOKEN",
)
_MIN_SECRET_LEN = 6


def known_credential_values() -> tuple[str, ...]:
    """Every credential-shaped value this process can know about, longest
    first so the fullest match wins.
    """
    return tuple(
        sorted(
            {
                v.strip().strip("\"'")
                for k, v in os.environ.items()
                if k.upper().endswith(_CREDENTIAL_ENV_SUFFIXES)
                and len(v.strip()) >= _MIN_SECRET_LEN
            },
            key=len,
            reverse=True,
        )
    )


def _replace_assignment(match: "re.Match[str]") -> str:
    return f"{match.group(1)}={REDACTED}"


def scrub(text: str) -> str:
    """Return `text` with credential values removed.

    Never raises: `CheckResult.__post_init__` calls this, and a check that
    raises while constructing its result would take down the whole guardian
    pass rather than one finding.
    """
    if not text:
        return text
    try:
        out = _CREDENTIAL_ASSIGNMENT.sub(_replace_assignment, text)
        for secret in known_credential_values():
            if secret in out:
                out = out.replace(secret, REDACTED)
        return out
    except Exception:  # noqa: BLE001 — a scrubber must not break the caller
        return text


__all__ = ["REDACTED", "known_credential_values", "scrub"]