"""Locate externally installed executables (MT5 terminals, Edge) portably.

No machine-pinned literals: candidates are built from environment variables
the OS itself defines (``PROGRAMFILES``, ``PROGRAMFILES(X86)``,
``LOCALAPPDATA``, ``APPDATA``) plus operator overrides. Missing variables are
skipped, so a minimal host yields an empty list instead of a bogus path.

Overrides, checked before any derived candidate:

- ``QNA_MT5_TERMINAL_DIRS`` / ``QNA_MT5_TERMINALS`` — ``os.pathsep``-separated
  terminal directories or ``terminal64.exe`` paths.
- ``MT5_TERMINAL_PATH`` — explicit executable for a single connection.
- ``QNA_EDGE_PATH`` — explicit ``msedge.exe`` path.
"""

from __future__ import annotations

import os
from typing import Iterable

_MT5_DIR_NAMES = (
    "MetaTrader 5",
    "Valutrades MT5",
    "Exness MT5",
    "IC Markets MT5",
    "Pepperstone MT5",
    "MetaTrader 5 Valetax",
    "MetaTrader 5 Exness",
    "MetaTrader 5 IC Markets",
    "MetaTrader 5 Pepperstone",
    "MetaTrader 5 XM",
    os.path.join("MetaQuotes", "Terminal"),
)

_BASE_VARS = ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "APPDATA")


def _split_env(name: str) -> list[str]:
    raw = os.environ.get(name)
    if not raw:
        return []
    return [part.strip() for part in raw.split(os.pathsep) if part.strip()]


def _dedupe(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


def mt5_terminal_dirs() -> list[str]:
    """Candidate MT5 install directories, overrides first, deduped."""
    dirs = _split_env("QNA_MT5_TERMINAL_DIRS")
    dirs += _split_env("QNA_MT5_TERMINALS")  # legacy knob, still honoured
    for var in _BASE_VARS:
        base = os.environ.get(var)
        if base:
            dirs.extend(os.path.join(base, name) for name in _MT5_DIR_NAMES)
    # An override may name the exe itself; the caller wants the directory.
    normalised = [
        os.path.dirname(item) if item.lower().endswith(".exe") else item
        for item in dirs
    ]
    return _dedupe(normalised)


def mt5_terminal_exes() -> list[str]:
    """Candidate ``terminal64.exe``/``terminal.exe`` paths, overrides first."""
    exes: list[str] = []
    for item in _split_env("QNA_MT5_TERMINAL_DIRS") + _split_env("QNA_MT5_TERMINALS"):
        if item.lower().endswith(".exe"):
            exes.append(item)
        else:
            exes.extend(os.path.join(item, exe) for exe in ("terminal64.exe", "terminal.exe"))
    for directory in mt5_terminal_dirs():
        exes.extend(
            os.path.join(directory, exe) for exe in ("terminal64.exe", "terminal.exe")
        )
    return _dedupe(exes)


def first_existing_mt5_terminal() -> str | None:
    """First installed terminal executable, or ``None`` when none is found."""
    for exe in mt5_terminal_exes():
        if os.path.isfile(exe):
            return exe
    return None


def mt5_terminal_path() -> str | None:
    """Explicit ``MT5_TERMINAL_PATH`` first, else the first installed terminal."""
    override = os.environ.get("MT5_TERMINAL_PATH")
    if override:
        return override
    return first_existing_mt5_terminal()


def mt5_initialize_kwargs(timeout_ms: int = 15000) -> dict:
    """Keyword args for ``mt5.initialize``; omits ``path`` when unresolved."""
    kwargs: dict = {"timeout": timeout_ms}
    terminal = mt5_terminal_path()
    if terminal:
        kwargs["path"] = terminal
    return kwargs


def edge_executable() -> str | None:
    """Explicit ``QNA_EDGE_PATH`` first, else the first installed Edge."""
    override = os.environ.get("QNA_EDGE_PATH")
    if override:
        return override
    for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if not base:
            continue
        candidate = os.path.join(
            base, "Microsoft", "Edge", "Application", "msedge.exe"
        )
        if os.path.isfile(candidate):
            return candidate
    return None
