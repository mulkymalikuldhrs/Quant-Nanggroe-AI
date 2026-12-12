"""MT5X-backed BrokerConnector: the MT5 execution surface, without importing MetaTrader5.

MT5X (`external/mt5x/`) is a Rust CLI gateway that owns the MT5 terminal IPC, the
risk/permission checks and the append-only audit log. QNA talks to it as a
subprocess: one command in, one JSON document out, non-zero exit on failure.

Safety contract (unchanged by this adapter):
- This connector is a *transport*: it never bypasses ``ExecutionManager``'s
  permission, kill-switch or size gates, which run before ``submit_order``.
- MT5X keeps its own fail-closed posture: ``permission = read_only`` unless an
  operator grants more, and an engaged emergency stop refuses execution.
  Both surface here as :class:`MT5XError` — never as a fabricated success and
  never as a silent fallback to the mock adapter.
- ``ok: false`` in the JSON payload is treated as failure even when the exit
  code is 0, and a non-zero exit is a failure even when stdout parses: the
  gateway signals refusal in both channels.

Environment:
    QNA_MT5X_BIN     path to mt5x.exe    (default: external/mt5x/bin/mt5x.exe)
    QNA_MT5X_WORKER  path to worker main.py (default: external/mt5x/adapters/python/worker/main.py)
    MT5X_PYTHON      interpreter that can ``import MetaTrader5`` (passed through)
    QNA_MT5X_TIMEOUT seconds per command (default: 60)
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence, Tuple

from quant_nanggroe.connectors.broker_base import BrokerConnector, Order, Position
from quant_nanggroe.engine.execution.account_type import AccountType
from quant_nanggroe.engine.execution.broker_profiles import (
    BrokerSymbolCatalog,
    detect_broker,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_BIN = _REPO_ROOT / "external" / "mt5x" / "bin" / "mt5x.exe"
_DEFAULT_WORKER = _REPO_ROOT / "external" / "mt5x" / "adapters" / "python" / "worker" / "main.py"

#: MT5 timeframe enum (as used across QNA) -> mt5x ``--tf`` value.
_TF_MAP = {
    1: "M1", 5: "M5", 15: "M15", 30: "M30",
    16385: "H1", 16388: "H4", 16408: "D1",
    32769: "W1", 49153: "MN1",
}

#: MT5 trade_mode integers QNA code compares against.
_TRADE_MODE_INT = {"disabled": 0, "longonly": 1, "shortonly": 2, "closeonly": 3, "full": 4}
_ACCOUNT_TYPE = {"demo": AccountType.DEMO, "contest": AccountType.CONTEST, "real": AccountType.LIVE}

#: Order statuses that mean "the venue accepted or executed it".
_ACCEPTED_STATUSES = {"filled", "partially_filled", "accepted"}


class MT5XError(RuntimeError):
    """MT5X returned a typed failure (or its output could not be trusted)."""

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        exit_code: Optional[int] = None,
        command: Sequence[str] = (),
        payload: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.command = tuple(command)
        self.payload = payload


class MT5XUnavailable(MT5XError):
    """The binary or the Python worker is missing — nothing can be executed."""


class MT5XRefused(MT5XError):
    """A definite refusal (permission, emergency stop, broker retcode).

    Definite means nothing filled: this is the class ``submit_order`` maps to a
    REJECTED order without tripping the circuit breaker.
    """

    def __init__(self, *args: Any, retcode: Optional[int] = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.retcode = retcode


def _dec(value: Any) -> Optional[float]:
    """Parse MT5X decimal strings; ``None`` stays ``None`` (unknown is not zero)."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _require_kill_switch(risk_reducing: bool, *, switch: Any = None) -> None:
    """Fail closed unless the kill switch permits this operation.

    `close_position` is risk-reducing: it stays allowed under LEVEL_1/2 and is
    refused only when the switch forbids holding (LEVEL_3).
    `modify_position` can widen or remove a stop, so it is never exempt.
    """
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitch,
        configure_kill_switch_file,
    )

    try:
        configure_kill_switch_file()
        ks = switch or KillSwitch()
        permitted = ks.can_hold_positions() if risk_reducing else ks.can_trade()
    except Exception as exc:  # noqa: BLE001 - unreadable is not permission
        raise MT5XError(
            f"KILL_SWITCH_UNREADABLE: {exc} — refusing the operation", code="kill_switch"
        ) from exc
    if not permitted:
        code = "KILL_SWITCH_FORBIDS_HOLDING" if risk_reducing else "KILL_SWITCH_ACTIVE"
        raise MT5XError(
            f"{code}: refusing {'risk-reducing' if risk_reducing else 'modify'} "
            "operation on a halted account",
            code="kill_switch",
        )


def _first_env(*names: str) -> Optional[str]:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


class MT5XBroker(BrokerConnector):
    """``BrokerConnector`` implementation backed by ``mt5x.exe`` subprocess calls."""

    def __init__(
        self,
        login: int = 0,
        password: str = "",
        server: str = "",
        magic: int = 888888,
        terminal_path: str = "",
        *,
        binary: Optional[str] = None,
        worker: Optional[str] = None,
        python_exe: Optional[str] = None,
        timeout: Optional[float] = None,
        runner: Any = None,
        base_env: Optional[Dict[str, str]] = None,
    ) -> None:
        self.login = int(login or 0)
        self.password = password  # never forwarded to a command line; MT5X reads env
        self.server = server
        self.magic = magic
        self.terminal_path = terminal_path
        self.connected = False
        self.account_type: AccountType = AccountType.UNKNOWN
        self._binary = binary
        self._worker = worker
        self._python_exe = python_exe
        self._timeout = float(timeout if timeout is not None else (_first_env("QNA_MT5X_TIMEOUT") or 60))
        self._runner = runner or subprocess.run
        self._base_env = dict(base_env) if base_env is not None else None
        self._symbol_cache: Dict[str, Dict[str, Any]] = {}
        self._available_symbols_cache: Dict[str, Tuple[str, int]] = {}
        self._symbol_catalog: Optional[BrokerSymbolCatalog] = None
        self.broker_identity = detect_broker()
        self._last_account: Dict[str, Any] = {}

    # ── path resolution ────────────────────────────────────────────────
    def binary_path(self) -> str:
        path = self._binary or _first_env("QNA_MT5X_BIN") or str(_DEFAULT_BIN)
        if not Path(path).is_file():
            found = shutil.which("mt5x")
            if found:
                return found
            raise MT5XUnavailable(
                f"mt5x binary not found at {path}; set QNA_MT5X_BIN or vendor external/mt5x/bin/mt5x.exe"
            )
        return path

    def worker_path(self) -> str:
        path = self._worker or _first_env("QNA_MT5X_WORKER", "MT5X_WORKER") or str(_DEFAULT_WORKER)
        if not Path(path).is_file():
            raise MT5XUnavailable(
                f"mt5x python worker not found at {path}; set QNA_MT5X_WORKER"
            )
        return path

    def _proc_env(self) -> Dict[str, str]:
        env = dict(self._base_env if self._base_env is not None else os.environ)
        env["MT5X_WORKER"] = self.worker_path()
        python_exe = self._python_exe or _first_env("MT5X_PYTHON")
        if python_exe:
            env["MT5X_PYTHON"] = python_exe
        return env

    # ── transport ─────────────────────────────────────────────────────
    def _call(self, *args: str, timeout: Optional[float] = None) -> Any:
        cmd = [self.binary_path(), *args, "--format", "json"]
        try:
            proc = self._runner(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout if timeout is not None else self._timeout,
                env=self._proc_env(),
            )
        except subprocess.TimeoutExpired as exc:
            raise MT5XError(
                f"mt5x {' '.join(args)} timed out after {self._timeout}s",
                code="timeout",
                command=cmd,
            ) from exc
        except OSError as exc:
            raise MT5XUnavailable(f"mt5x could not be launched: {exc}", command=cmd) from exc

        stdout = (getattr(proc, "stdout", "") or "").strip()
        stderr = (getattr(proc, "stderr", "") or "").strip()
        payload: Any = None
        parse_error: Optional[Exception] = None
        for text in (stdout, stderr):
            if not text:
                continue
            try:
                payload = json.loads(text)
                break
            except json.JSONDecodeError as exc:
                parse_error = exc

        exit_code = int(getattr(proc, "returncode", 0) or 0)
        if exit_code != 0:
            error = payload.get("error") if isinstance(payload, dict) else None
            message = (error or {}).get("message") if isinstance(error, dict) else None
            code = (error or {}).get("code") if isinstance(error, dict) else None
            raise MT5XRefused(
                f"mt5x {' '.join(args)} failed (exit {exit_code}): {message or stderr or 'no message'}",
                code=code,
                exit_code=exit_code,
                command=cmd,
                payload=payload,
            )
        if isinstance(payload, dict) and payload.get("ok") is False:
            error = payload.get("error") or {}
            raise MT5XRefused(
                f"mt5x {' '.join(args)} refused: {error.get('message') or 'unknown error'}",
                code=error.get("code"),
                exit_code=exit_code,
                command=cmd,
                payload=payload,
            )
        if payload is None:
            raise MT5XError(
                f"mt5x {' '.join(args)} returned no parseable JSON"
                + (f": {parse_error}" if parse_error else ""),
                code="bad_output",
                exit_code=exit_code,
                command=cmd,
            )
        if isinstance(payload, dict) and "ok" in payload and payload.get("ok") is True:
            return payload.get("result")
        return payload

    # ── connection / account ──────────────────────────────────────────
    def connect(self) -> bool:
        """Probe the gateway; return True only when MT5X reports a healthy adapter.

        A missing worker/binary raises :class:`MT5XUnavailable` instead of
        returning False, so callers cannot mistake "not installed" for "not
        logged in" and continue into a paper fallback that hides the failure.
        """
        doctor = self._call("doctor")
        if not isinstance(doctor, dict) or not doctor.get("healthy"):
            self.connected = False
            return False
        self.connected = True
        try:
            self._last_account = self.account_snapshot()
        except MT5XError:
            self._last_account = {}
        if self._last_account:
            raw_login = self._last_account.get("login")
            try:
                snap_login = int(raw_login or 0)
            except (TypeError, ValueError) as exc:
                self.connected = False
                self._last_account = {}
                raise MT5XRefused(
                    f"identity mismatch: gateway reported a non-numeric login {raw_login!r}",
                    code="identity_mismatch",
                ) from exc
            snap_server = str(self._last_account.get("server") or "").strip()
            if (self.login and snap_login and snap_login != int(self.login)) or (
                self.server
                and snap_server
                and snap_server.lower() != str(self.server).strip().lower()
            ):
                self.connected = False
                self._last_account = {}
                raise MT5XRefused(
                    "identity mismatch: configured "
                    f"{self.login}/{self.server} != gateway {snap_login}/{snap_server}",
                    code="identity_mismatch",
                )
            self.login = snap_login or self.login
            self.server = snap_server or self.server
            self.account_type = _ACCOUNT_TYPE.get(
                str(self._last_account.get("trade_mode") or "").lower(), AccountType.UNKNOWN
            )
        try:
            self._available_symbols_cache = {
                key: (
                    str(item.get("name") or ""),
                    _TRADE_MODE_INT.get(str(item.get("trade_mode", "")).lower(), 0),
                )
                for key, item in self._symbols().items()
            }
        except MT5XError:
            # The universe is optional for connection health; empty means
            # "no proven tradeable symbols" and every consumer fails closed.
            self._available_symbols_cache = {}
        self._symbol_catalog = BrokerSymbolCatalog(
            self._available_symbols_cache,
            server=self.server,
            company=str(self._last_account.get("company") or ""),
            name=str(self._last_account.get("name") or ""),
        )
        self.broker_identity = self._symbol_catalog.identity
        return True

    def disconnect(self) -> None:
        # The worker is a short-lived sidecar: no persisted connection to close.
        self.connected = False

    def account_snapshot(self) -> Dict[str, Any]:
        """Raw ``account info`` payload (numeric decimals normalised to floats)."""
        payload = self._call("account", "info")
        if not isinstance(payload, dict):
            raise MT5XError("mt5x account info returned an unexpected payload", code="bad_output")
        snapshot = dict(payload)
        for field in ("balance", "equity", "margin", "free_margin", "profit", "margin_level"):
            snapshot[field] = _dec(payload.get(field))
        snapshot["trade_mode"] = str(payload.get("trade_mode") or "").lower()
        return snapshot

    def get_balance(self) -> float:
        balance = self.account_snapshot().get("balance")
        if balance is None:
            raise MT5XError("mt5x account info did not report a balance", code="bad_output")
        return float(balance)

    def get_equity(self) -> float:
        snapshot = self.account_snapshot()
        equity = snapshot.get("equity")
        if equity is None:
            raise MT5XError("mt5x account info did not report equity", code="bad_output")
        return float(equity)

    # ── symbols / market data ─────────────────────────────────────────
    def _symbols(self) -> Dict[str, Dict[str, Any]]:
        if not self._symbol_cache:
            payload = self._call("market", "symbols")
            if not isinstance(payload, list):
                raise MT5XError("mt5x market symbols returned an unexpected payload", code="bad_output")
            self._symbol_cache = {
                str(item.get("name", "")).lower(): item for item in payload if isinstance(item, dict)
            }
        return self._symbol_cache

    @property
    def _available_symbols(self) -> Dict[str, Tuple[str, int]]:
        """``{lowercase_name: (name, trade_mode_int)}`` for the universe.

        Same shape as ``MT5Broker._available_symbols`` so execution, risk, and
        kill-switch consumers need no backend-specific branch. Populated by
        ``connect()``; a failed snapshot holds ``{}`` and therefore yields an
        empty universe rather than inventing tradeable symbols.
        """
        return self._available_symbols_cache

    def resolve_symbol(self, qna_symbol: str) -> str:
        catalog = self._symbol_catalog
        if catalog is not None:
            match = catalog.resolve(qna_symbol)
            if match is not None:
                return match.name

        symbols = self._symbols()
        raw = str(qna_symbol or "")
        base = raw.replace("-", "")
        bare = base.split(".")[0] if "." in base else base
        candidates = [raw, raw.replace("-", ""), base, bare.upper(), bare]
        suffixes = sorted({"." + name.rsplit(".", 1)[1] for name in symbols if "." in name})
        for suffix in suffixes:
            candidates.append(bare + suffix)
        best: Optional[Tuple[int, str]] = None
        for cand in candidates:
            hit = symbols.get(cand.lower())
            if hit is None:
                continue
            mode = _TRADE_MODE_INT.get(str(hit.get("trade_mode", "")).lower(), 0)
            if mode == 0:
                continue
            if best is None or mode > best[0]:
                best = (mode, str(hit["name"]))
        return best[1] if best else base.upper()

    def _spec(self, qna_symbol: str) -> Dict[str, Any]:
        name = self.resolve_symbol(qna_symbol)
        hit = self._symbols().get(name.lower())
        if hit is None:
            raise MT5XError(f"mt5x has no symbol specification for {qna_symbol}", code="unknown_symbol")
        return hit

    def symbol_info(self, qna_symbol: str) -> Optional[Any]:
        try:
            spec = self._spec(qna_symbol)
        except MT5XError:
            return None
        mode = str(spec.get("trade_mode", "")).lower()
        return SimpleNamespace(
            name=spec.get("name"),
            digits=int(spec.get("digits") or 0),
            point=_dec(spec.get("point")) or 0.0,
            tick_size=_dec(spec.get("tick_size")) or 0.0,
            tick_value=_dec(spec.get("tick_value")) or 0.0,
            trade_contract_size=_dec(spec.get("contract_size")) or 0.0,
            volume_min=_dec(spec.get("volume_min")) or 0.0,
            volume_max=_dec(spec.get("volume_max")) or 0.0,
            volume_step=_dec(spec.get("volume_step")) or 0.0,
            trade_mode=_TRADE_MODE_INT.get(mode, 0),
            visible=bool(spec.get("visible", False)),
        )

    def get_quote(self, qna_symbol: str) -> Dict[str, Any]:
        payload = self._call("market", "quote", self.resolve_symbol(qna_symbol))
        if not isinstance(payload, dict):
            raise MT5XError(f"mt5x market quote returned an unexpected payload for {qna_symbol}", code="bad_output")
        quote = dict(payload)
        for field in ("bid", "ask", "last"):
            quote[field] = _dec(payload.get(field))
        return quote

    def symbol_info_tick(self, qna_symbol: str) -> Optional[Tuple[float, float, float, float]]:
        try:
            quote = self.get_quote(qna_symbol)
        except MT5XError:
            return None
        bid, ask = quote.get("bid"), quote.get("ask")
        if bid is None or ask is None:
            return None
        return (float(bid), float(ask), float(quote.get("last") or 0.0), float(quote.get("volume") or 0.0))

    def get_current_price(self, qna_symbol: str, side: str) -> float:
        side = str(side or "").strip().lower()
        if side not in ("buy", "sell"):
            raise ValueError("side must be buy or sell")
        tick = self.symbol_info_tick(qna_symbol)
        if tick is None:
            raise MT5XError(f"mt5x live quote unavailable for {qna_symbol}", code="no_quote")
        price = tick[1] if side == "buy" else tick[0]
        if not math.isfinite(price) or price <= 0:
            raise MT5XError(f"invalid mt5x price for {qna_symbol}: {price}", code="bad_quote")
        return float(price)

    def get_contract_size(self, qna_symbol: str) -> float:
        info = self.symbol_info(qna_symbol)
        if info is None or not math.isfinite(info.trade_contract_size) or info.trade_contract_size <= 0:
            raise MT5XError(f"invalid contract size for {qna_symbol}", code="bad_symbol")
        return float(info.trade_contract_size)

    def get_rates(self, symbol: str, timeframe: Optional[int] = None, count: int = 200):
        """MT5-compatible structured array so existing DataFrame consumers keep working."""
        tf = _TF_MAP.get(int(timeframe) if timeframe is not None else 16385)
        if tf is None:
            raise MT5XError(f"unsupported timeframe enum {timeframe}", code="bad_timeframe")
        payload = self._call(
            "market", "candles", self.resolve_symbol(symbol), "--tf", tf, "--limit", str(int(count))
        )
        if not isinstance(payload, list):
            raise MT5XError("mt5x market candles returned an unexpected payload", code="bad_output")
        import numpy as np  # local import: read paths only

        dtype = [
            ("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
            ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8"),
        ]
        rows = [
            (
                int(bar.get("time") or 0),
                _dec(bar.get("open")) or 0.0,
                _dec(bar.get("high")) or 0.0,
                _dec(bar.get("low")) or 0.0,
                _dec(bar.get("close")) or 0.0,
                int(bar.get("tick_volume") or 0),
                int(bar.get("spread") or 0),
                int(bar.get("real_volume") or 0),
            )
            for bar in payload
            if isinstance(bar, dict)
        ]
        return np.array(rows, dtype=dtype)

    def history_deals_get(self, from_dt: Any = 0, to_dt: Any = 0):
        def _unix(value: Any) -> int:
            if hasattr(value, "timestamp"):
                return int(value.timestamp())
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                return 0

        payload = self._call("history", "deals", "--from", str(_unix(from_dt)), "--to", str(_unix(to_dt)))
        return payload if isinstance(payload, list) else []

    # ── positions ─────────────────────────────────────────────────────
    def get_positions(self) -> List[Position]:
        payload = self._call("positions", "list")
        if not isinstance(payload, list):
            raise MT5XError("mt5x positions list returned an unexpected payload", code="bad_output")
        out: List[Position] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            volume = _dec(item.get("volume")) or 0.0
            price_open = _dec(item.get("price_open")) or 0.0
            price_current = _dec(item.get("price_current")) or 0.0
            profit = sum(
                value for value in (
                    _dec(item.get("profit")), _dec(item.get("swap")), _dec(item.get("commission"))
                ) if value is not None
            )
            out.append(
                Position(
                    symbol=str(item.get("symbol") or ""),
                    quantity=volume,
                    entry_price=price_open,
                    current_price=price_current,
                    pnl=profit,
                    broker="mt5x",
                    ticket=int(item.get("ticket") or 0) or None,
                    side=str(item.get("side") or "").lower() or None,
                    stop_loss=_dec(item.get("stop_loss")),
                    take_profit=_dec(item.get("take_profit")),
                )
            )
        return out

    def close_position(self, ticket: int, volume: Optional[float] = None) -> Dict[str, Any]:
        _require_kill_switch(True, switch=getattr(self, "kill_switch", None))
        args = ["positions", "close", str(int(ticket))]
        if volume is not None:
            args.extend(["--volume", str(volume)])
        payload = self._call(*args)
        return payload if isinstance(payload, dict) else {"raw": payload}

    def modify_position(self, ticket: int, stop_loss: Optional[float] = None, take_profit: Optional[float] = None) -> Dict[str, Any]:
        _require_kill_switch(False, switch=getattr(self, "kill_switch", None))
        if stop_loss is None and take_profit is None:
            raise MT5XError("modify_position requires a stop_loss or take_profit", code="bad_request")
        args = ["positions", "modify", str(int(ticket))]
        if stop_loss is not None:
            args.extend(["--sl", str(stop_loss)])
        if take_profit is not None:
            args.extend(["--tp", str(take_profit)])
        payload = self._call(*args)
        return payload if isinstance(payload, dict) else {"raw": payload}

    # ── orders ────────────────────────────────────────────────────────
    def _clamp_volume(self, quantity: float, spec: Dict[str, Any]) -> float:
        step = _dec(spec.get("volume_step")) or 0.0
        minimum = _dec(spec.get("volume_min")) or 0.0
        maximum = _dec(spec.get("volume_max")) or 0.0
        requested = float(quantity)
        if not all(math.isfinite(v) for v in (requested, step, minimum, maximum)):
            raise MT5XError("non-finite volume or broker volume limits", code="bad_volume")
        if requested <= 0 or step <= 0 or minimum <= 0 or maximum < minimum:
            raise MT5XError("invalid requested volume or broker volume limits", code="bad_volume")
        if requested < minimum:
            raise MT5XError(
                f"requested volume {requested} below broker minimum {minimum}; refusing to round risk upward",
                code="bad_volume",
            )
        steps = math.floor((min(requested, maximum) / step) + 1e-12)
        normalized = round(steps * step, 8)
        if normalized < minimum:
            raise MT5XError(f"normalized volume {normalized} below broker minimum {minimum}", code="bad_volume")
        if normalized > requested + 1e-10:
            raise MT5XError("volume normalization would increase requested risk", code="bad_volume")
        return normalized

    def _live_identity(self) -> Tuple[int, str, AccountType]:
        """Read one coherent login/server/trade_mode snapshot for THIS order.

        The cached values from ``connect()`` are not enough: the worker is a
        short-lived sidecar attached to whichever terminal session is logged
        in now. A DEMO type cached at connect combined with a funded session
        would spend one account's verdict on another account's order.
        """
        snapshot = self.account_snapshot()
        login = snapshot.get("login")
        server = snapshot.get("server")
        if isinstance(login, bool) or not isinstance(login, int) or login <= 0:
            raise MT5XError(
                "ACCOUNT_IDENTITY_UNAVAILABLE: mt5x did not report a usable login",
                code="account_identity_unavailable",
                payload=snapshot,
            )
        if not isinstance(server, str) or not server.strip():
            raise MT5XError(
                "ACCOUNT_IDENTITY_UNAVAILABLE: mt5x did not report a server name",
                code="account_identity_unavailable",
                payload=snapshot,
            )
        return (
            login,
            server.strip(),
            _ACCOUNT_TYPE.get(str(snapshot.get("trade_mode") or "").lower(), AccountType.UNKNOWN),
        )

    def _enforce_terminal_gates(self, order: Order) -> AccountType:
        """LAST GATE before the CLI submits: account policy, kill switch, edge gate.

        Also reached when a caller skips ExecutionManager. Mirrors
        ``MT5Broker.place_order``: a broker can be constructed directly, so the
        account-policy and edge gates cannot live only upstream. UNKNOWN
        account type is live-equivalent and is refused by the policy for a
        non-allowlisted account.
        """
        from quant_nanggroe.engine.execution.account_policy import evaluate_account
        from quant_nanggroe.engine.execution.order_gateway import (
            OrderGatewayRefused,
            enforce_kill_switch_gate,
            enforce_permission_gate,
            enforce_size_gate,
        )

        live_login, live_server, live_type = self._live_identity()
        bound_login = getattr(self, "login", None)
        bound_server = getattr(self, "server", None)
        if (
            isinstance(bound_login, bool)
            or not isinstance(bound_login, int)
            or bound_login <= 0
            or not isinstance(bound_server, str)
            or not bound_server.strip()
            or live_login != bound_login
            or live_server.casefold() != bound_server.strip().casefold()
        ):
            raise MT5XError(
                "ACCOUNT_IDENTITY_CHANGED: mt5x session no longer matches the "
                f"connected broker (bound login={bound_login!r} "
                f"server={bound_server!r}; live login={live_login} "
                f"server={live_server!r}); reconnect before ordering",
                code="account_identity_changed",
            )
        verdict = evaluate_account(live_login, live_server, live_type)
        if not verdict.may_trade:
            raise MT5XError(
                f"ACCOUNT POLICY REFUSAL: order blocked on login={live_login} "
                f"server={live_server!r} account_type={live_type.value} — "
                f"{verdict.reason}",
                code="account_policy_refused",
            )

        meta = order.metadata if isinstance(getattr(order, "metadata", None), dict) else {}
        risk_reducing = bool(meta.get("reduce_only") or meta.get("risk_reducing"))
        if risk_reducing:
            try:
                from quant_nanggroe.engine.execution.risk_reduction import (
                    verify_risk_reducing,
                )

                risk_reducing = verify_risk_reducing(
                    getattr(order.side, "value", order.side),
                    order.quantity,
                    order.symbol,
                    self.get_positions(),
                )
            except Exception:  # noqa: BLE001 - unreadable proof is opening risk
                risk_reducing = False
        try:
            enforce_kill_switch_gate(risk_reducing=risk_reducing)
            enforce_permission_gate(
                order.strategy,
                risk_reducing=risk_reducing,
                account_type=live_type,
                symbol=order.symbol,
            )
        except OrderGatewayRefused as exc:
            raise MT5XRefused(str(exc), code="gate_refused") from exc

        if not risk_reducing:
            # The CLI has no in-process order_send for send_order_request to
            # wrap, so the size gate is invoked directly here. A direct caller
            # that skipped ExecutionManager must not reach the venue with an
            # unmeasured position.
            _side = str(getattr(order.side, "value", order.side) or "").strip().lower()
            try:
                entry = float(order.price) if order.price is not None else 0.0
                if not math.isfinite(entry) or entry <= 0:
                    entry = self.get_current_price(order.symbol, _side)
                account_balance = self.get_balance()
                contract_size = self.get_contract_size(order.symbol)
            except Exception as exc:  # noqa: BLE001 - unmeasurable is a refusal
                raise MT5XRefused(
                    f"SIZE_UNVERIFIABLE: {exc}", code="size_unverifiable"
                ) from exc
            try:
                enforce_size_gate(
                    {
                        "symbol": order.symbol,
                        "volume": float(order.quantity),
                        "type": _side,
                    },
                    strategy=order.strategy,
                    direction=_side.upper(),
                    entry=entry,
                    stop_loss=order.stop_loss,
                    take_profit=order.take_profit,
                    account_balance=account_balance,
                    contract_size=contract_size,
                    account_login=bound_login,
                )
            except OrderGatewayRefused as exc:
                raise MT5XRefused(str(exc), code="size_refused") from exc
        return live_type

    def place_order(self, order: Order) -> str:
        side = str(order.side or "").strip().lower()
        if side not in ("buy", "sell"):
            raise MT5XError(f"invalid order side {order.side!r}", code="bad_request")
        order_type = str(order.order_type or "market").strip().lower()
        if order_type not in ("market",):
            # mt5x exposes no price flag for limit/stop orders; silently dropping
            # the price would turn a limit into a market order. Refuse instead.
            raise MT5XError(
                f"mt5x CLI exposes no price flag for order type {order_type!r}; refusing",
                code="unsupported_order_type",
            )
        spec = self._spec(order.symbol)
        # LAST GATE before the CLI submits; a caller that skipped
        # ExecutionManager still cannot reach the venue unguarded.
        self._enforce_terminal_gates(order)
        volume = self._clamp_volume(float(order.quantity), spec)
        args = ["orders", side, str(order.symbol), "--volume", str(volume)]
        if order.stop_loss is not None:
            args.extend(["--sl", str(order.stop_loss)])
        if order.take_profit is not None:
            args.extend(["--tp", str(order.take_profit)])
        result = self._call(*args)
        if not isinstance(result, dict):
            raise MT5XError("mt5x order submission returned an unexpected payload", code="bad_output")
        status = str(result.get("status") or "").lower()
        if status not in _ACCEPTED_STATUSES:
            raise MT5XRefused(
                f"mt5x order not accepted (status={status or 'unknown'}, "
                f"retcode={result.get('retcode')}): {result.get('comment') or ''}".strip(),
                code="order_rejected",
                retcode=int(result.get("retcode") or 0),
                payload=result,
            )
        ticket = result.get("order_ticket") or result.get("deal_ticket")
        if ticket is None:
            # Accepted but unidentifiable: the caller must reconcile, not retry.
            raise MT5XRefused(
                "mt5x accepted the order but returned no ticket; broker reconciliation required",
                code="ambiguous_submission",
                retcode=int(result.get("retcode") or 0),
                payload=result,
            )
        return str(ticket)

    # ── emergency / audit ─────────────────────────────────────────────
    def emergency_status(self) -> Dict[str, Any]:
        payload = self._call("emergency", "status")
        return payload if isinstance(payload, dict) else {"raw": payload}

    def emergency_stop(self, reason: str = "") -> Dict[str, Any]:
        args = ["emergency", "stop"]
        if reason:
            args.extend(["--reason", reason])
        payload = self._call(*args)
        return payload if isinstance(payload, dict) else {"raw": payload}

    def emergency_reset(self) -> Dict[str, Any]:
        payload = self._call("emergency", "reset")
        return payload if isinstance(payload, dict) else {"raw": payload}

    def audit_events(self, limit: int = 20) -> List[Dict[str, Any]]:
        payload = self._call("audit", "list", "--limit", str(int(limit)))
        return payload if isinstance(payload, list) else []


def backend_selected() -> bool:
    """True when ``QNA_BROKER_BACKEND=mt5x`` (or ``QNA_MT5X_ENABLED=1``) is set."""
    return (_first_env("QNA_BROKER_BACKEND") or "").lower() in ("mt5x", "mt5-x") or (
        _first_env("QNA_MT5X_ENABLED") == "1"
    )


def create_mt5_connector(
    *,
    login: int = 0,
    password: str = "",
    server: str = "",
    magic: int = 888888,
    terminal_path: str = "",
    **kwargs: Any,
) -> BrokerConnector:
    """Return the configured MT5 surface: raw MetaTrader5 or the MT5X gateway.

    Selection is explicit (``QNA_BROKER_BACKEND``); there is no automatic
    fallback in either direction. A requested-but-unavailable MT5X raises on
    first use rather than quietly degrading to the in-process MT5 module.
    """
    if backend_selected():
        return MT5XBroker(
            login=login,
            password=password,
            server=server,
            magic=magic,
            terminal_path=terminal_path,
            **kwargs,
        )
    from quant_nanggroe.connectors.mt5_broker import MT5Broker

    return MT5Broker(login=login, password=password, server=server, magic=magic, terminal_path=terminal_path)
