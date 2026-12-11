"""ctypes bridge to the Rust drawdown kernel.

The Python :class:`~quant_nanggroe.engine.risk.drawdown.DrawdownMonitor` remains
the default. Selecting ``QNA_RISK_BACKEND=rust`` instantiates this class through
``DrawdownMonitor.__new__``; a missing/invalid library is a hard failure, never a
silent fallback to Python.

Build the shared library first::

    python scripts/build_rust_risk.py

or set ``QNA_RUST_RISK_LIB`` to an existing ``qna_risk_core`` shared library.
"""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
from typing import Any

from quant_nanggroe.engine.risk.constants import MAX_DRAWDOWN_PCT as MAX_DRAWDOWN
from quant_nanggroe.engine.risk.drawdown import DrawdownInfo

_DLL_ENV = "QNA_RUST_RISK_LIB"
_REPO_ROOT = Path(__file__).resolve().parents[3]
REQUIRED_ABI_VERSION = 3


class RustRiskUnavailable(RuntimeError):
    """Raised when the Rust risk kernel cannot be loaded or called."""


class _DrawdownResult(ctypes.Structure):
    _fields_ = [
        ("current_drawdown", ctypes.c_double),
        ("max_drawdown", ctypes.c_double),
        ("drawdown_duration", ctypes.c_longlong),
        ("recovery_factor", ctypes.c_double),
        ("is_breached", ctypes.c_int),
    ]


class _DrawdownSnapshot(ctypes.Structure):
    _fields_ = [
        ("peak_equity", ctypes.c_double),
        ("current_equity", ctypes.c_double),
        ("max_drawdown_observed", ctypes.c_double),
        ("bars_since_peak", ctypes.c_longlong),
        ("needs_rebaseline", ctypes.c_int),
        ("invalid_equity", ctypes.c_int),
        ("invalid_state", ctypes.c_int),
    ]


def _library_names() -> tuple[str, ...]:
    if os.name == "nt":
        return ("qna_risk_core.dll",)
    if os.uname().sysname == "Darwin":  # type: ignore[attr-defined]
        return ("libqna_risk_core.dylib",)
    return ("libqna_risk_core.so",)


def _candidate_paths() -> list[Path]:
    env_path = os.environ.get(_DLL_ENV)
    if env_path:
        return [Path(env_path)]

    from quant_nanggroe.rust_runtime import rust_root

    root = rust_root()
    paths: list[Path] = []
    for profile in ("release", "debug"):
        # Workspace builds write to <workspace>/target; a fresh build must win
        # over any stale per-member copy left by a standalone crate build.
        for base in (
            root / "target" / profile,
            root / "qna-risk-core" / "target" / profile,
        ):
            for name in _library_names():
                paths.append(base / name)
    return paths


def load_library() -> ctypes.CDLL:
    """Load and bind the Rust shared library, or raise RustRiskUnavailable."""
    errors: list[str] = []
    for path in _candidate_paths():
        if not path.is_file():
            errors.append(f"missing: {path}")
            continue
        try:
            lib = ctypes.CDLL(str(path))
            lib.qna_risk_abi_version.argtypes = []
            lib.qna_risk_abi_version.restype = ctypes.c_int
            abi_version = int(lib.qna_risk_abi_version())
            if abi_version != REQUIRED_ABI_VERSION:
                errors.append(
                    f"{path}: ABI version {abi_version} != required {REQUIRED_ABI_VERSION}"
                )
                continue
            lib.qna_dd_new.argtypes = [
                ctypes.c_double,
                ctypes.c_double,
                ctypes.c_double,
            ]
            lib.qna_dd_new.restype = ctypes.c_void_p
            lib.qna_dd_free.argtypes = [ctypes.c_void_p]
            lib.qna_dd_free.restype = None
            lib.qna_dd_update.argtypes = [
                ctypes.c_void_p,
                ctypes.c_double,
                ctypes.POINTER(_DrawdownResult),
            ]
            lib.qna_dd_update.restype = ctypes.c_int
            lib.qna_dd_current_drawdown.argtypes = [ctypes.c_void_p]
            lib.qna_dd_current_drawdown.restype = ctypes.c_double
            lib.qna_dd_max_drawdown_observed.argtypes = [ctypes.c_void_p]
            lib.qna_dd_max_drawdown_observed.restype = ctypes.c_double
            lib.qna_dd_is_breached.argtypes = [ctypes.c_void_p]
            lib.qna_dd_is_breached.restype = ctypes.c_int
            lib.qna_dd_snapshot.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_DrawdownSnapshot),
            ]
            lib.qna_dd_snapshot.restype = ctypes.c_int
            lib.qna_dd_restore.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_DrawdownSnapshot),
            ]
            lib.qna_dd_restore.restype = ctypes.c_int
            return lib
        except (OSError, AttributeError) as exc:
            errors.append(f"{path}: {exc}")

    raise RustRiskUnavailable(
        "Rust drawdown kernel not available; build it with "
        "`python scripts/build_rust_risk.py` or set QNA_RUST_RISK_LIB. "
        + "; ".join(errors)
    )


def _finite_or(value: Any, fallback: float | None) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return math.nan if fallback is None else fallback
    return parsed if math.isfinite(parsed) else (math.nan if fallback is None else fallback)


class RustDrawdownMonitor:
    """Rust-backed equivalent of ``DrawdownMonitor`` numeric behavior."""

    def __init__(
        self,
        max_drawdown: float = MAX_DRAWDOWN,
        initial_equity: float = 1_000_000.0,
    ) -> None:
        if not math.isfinite(max_drawdown) or max_drawdown <= 0:
            raise ValueError("max_drawdown must be finite and greater than zero")
        self._lib = load_library()
        self._max_dd = min(max_drawdown, MAX_DRAWDOWN)
        self._handle = self._lib.qna_dd_new(
            float(max_drawdown), float(initial_equity), float(MAX_DRAWDOWN)
        )
        if not self._handle:
            raise RustRiskUnavailable("qna_dd_new returned a null handle")
        # Hot path: bind the function once and reuse the output struct so a
        # per-bar update does not allocate a ctypes object or relookup a symbol.
        self._update_fn = self._lib.qna_dd_update
        self._out = _DrawdownResult()
        self._out_ref = ctypes.byref(self._out)

    def close(self) -> None:
        handle = getattr(self, "_handle", None)
        if handle:
            self._lib.qna_dd_free(handle)
            self._handle = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self) -> "RustDrawdownMonitor":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _require_handle(self) -> int:
        handle = self._handle
        if not handle:
            raise RustRiskUnavailable("Rust drawdown monitor is closed")
        return handle

    @property
    def current_drawdown(self) -> float:
        return float(self._lib.qna_dd_current_drawdown(self._require_handle()))

    @property
    def max_drawdown_observed(self) -> float:
        return float(self._lib.qna_dd_max_drawdown_observed(self._require_handle()))

    @property
    def is_breached(self) -> bool:
        return bool(self._lib.qna_dd_is_breached(self._require_handle()))

    def snapshot(self) -> dict[str, float | int | bool]:
        out = _DrawdownSnapshot()
        if not self._lib.qna_dd_snapshot(self._require_handle(), ctypes.byref(out)):
            raise RustRiskUnavailable("qna_dd_snapshot failed")
        return {
            "peak_equity": float(out.peak_equity),
            "current_equity": float(out.current_equity),
            "max_drawdown_observed": float(out.max_drawdown_observed),
            "bars_since_peak": int(out.bars_since_peak),
            "needs_rebaseline": bool(out.needs_rebaseline),
            "invalid_equity": bool(out.invalid_equity),
            "invalid_state": bool(out.invalid_state),
        }

    def restore(self, snap: dict | None) -> bool:
        if snap is None:
            return False
        if not isinstance(snap, dict):
            snap = {}

        peak = _finite_or(snap.get("peak_equity"), None)
        current = _finite_or(snap.get("current_equity"), None)
        worst = _finite_or(snap.get("max_drawdown_observed"), 0.0)
        try:
            bars = max(0, int(snap.get("bars_since_peak", 0)))
        except (TypeError, ValueError, OverflowError):
            bars = 0

        out = _DrawdownSnapshot(
            peak_equity=peak,
            current_equity=current,
            max_drawdown_observed=worst,
            bars_since_peak=bars,
            needs_rebaseline=1 if snap.get("needs_rebaseline") else 0,
            invalid_equity=1 if (
                snap.get("invalid_equity")
                or math.isnan(current)
                or current <= 0
            ) else 0,
            invalid_state=1 if snap.get("invalid_state") else 0,
        )
        return bool(self._lib.qna_dd_restore(self._require_handle(), ctypes.byref(out)))

    def update(self, equity: float) -> Any:
        out = self._out
        if not self._update_fn(self._require_handle(), float(equity), self._out_ref):
            raise RustRiskUnavailable("qna_dd_update failed")
        return DrawdownInfo(
            current_drawdown=float(out.current_drawdown),
            max_drawdown=float(out.max_drawdown),
            drawdown_duration=int(out.drawdown_duration),
            recovery_factor=float(out.recovery_factor),
            is_breached=bool(out.is_breached),
        )

    def get_status(self) -> dict[str, object]:
        snap = self.snapshot()
        peak = float(snap["peak_equity"])
        current = float(snap["current_equity"])
        return {
            "current_drawdown": f"{self.current_drawdown:.4f}",
            "max_drawdown_observed": f"{float(snap['max_drawdown_observed']):.4f}",
            "constitutional_limit": f"{self._max_dd:.4f}",
            "drawdown_breached": self.is_breached,
            "bars_since_peak": int(snap["bars_since_peak"]),
            "recovery_factor": (
                f"{current / peak:.4f}"
                if peak > 0 and not (snap["invalid_equity"] or snap["invalid_state"])
                else "0.0000"
            ),
        }
