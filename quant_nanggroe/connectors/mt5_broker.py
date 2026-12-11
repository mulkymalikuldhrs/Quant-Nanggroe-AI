"""Live MT5 broker connector (Exness/Valutrades). Fail-closed: no terminal -> raise, never silent.
Reuses BrokerConnector ABC + Order/Position from broker_base. Symbol map: BTC-USD -> BTCUSD.

ACTIVE IMPLEMENTATION — This is the broker used by the engine execution layer.
The exchange-layer adapter at quant_nanggroe/exchange/mt5_broker.py provides
the ExchangeInterface abstraction (async, Pydantic models) for external consumers.
"""

import logging as _module_logging
import math
from typing import Any, Dict, List, Optional, Tuple

from quant_nanggroe.connectors.broker_base import BrokerConnector, BrokerType, Order, Position
from quant_nanggroe.engine.execution.account_type import (
    AccountType,
    account_type_from_info,
)
from quant_nanggroe.engine.execution.broker_profiles import (
    BrokerSymbolCatalog,
    detect_broker,
)
from quant_nanggroe.engine.execution.brokers.retcodes import (
    MT5PartialFill,
    MT5TradeRefused,
    classify_retcode,
    is_complete_fill,
    is_partial_fill,
    refusal_from_result,
)
from quant_nanggroe.engine.magic_registry import UNKNOWN_MAGIC, magic_for_strategy
from quant_nanggroe.utils import tool_paths

_module_logger = _module_logging.getLogger(__name__)

# The constructor default. It is registry-assigned to "ensemble", so it must
# never be applied to an order that carries no strategy name.
_DEFAULT_MAGIC = 888888


def _mt5_symbol(qna_symbol: str) -> str:
    # ponytail: yfinance BTC-USD -> MT5 BTCUSD; forex EUR-USD -> EURUSD
    # Keep suffix case (Valetax uses lowercase ".vx", e.g. EURUSD.vx) — .upper()
    # breaks symbol_select. Only strip dashes and upper-case the base part.
    s = qna_symbol.replace("-", "")
    if "." in s:
        base, ext = s.split(".", 1)
        return base.upper() + "." + ext  # ext kept as-is (vx, not VX)
    return s.upper()


class MT5Broker(BrokerConnector):
    def __init__(self, login: int = 0, password: str = "", server: str = "",
                 magic: int = _DEFAULT_MAGIC, terminal_path: str = ""):
        self.login = login
        self.password = password
        self.server = server
        self.magic = magic
        self.terminal_path = terminal_path  # explicit terminal path (multi-terminal copytrade)
        self._mt5 = None
        self.connected = False
        self._available_symbols = {}  # GATE-2: populated at connect
        self._symbol_catalog: Optional[BrokerSymbolCatalog] = None
        self.broker_identity = detect_broker()
        # Read from the terminal, never from the caller. `place_order` re-reads
        # it there, so a broker that was never connected is UNKNOWN, which is
        # live-equivalent and cannot reach the demo relaxation.
        self.account_type: AccountType = AccountType.UNKNOWN

    @classmethod
    def from_terminal_path(cls, terminal_path: str, magic: int = _DEFAULT_MAGIC) -> "MT5Broker":
        """Construct an MT5Broker bound to a specific terminal path.

        Used by multi-terminal copytrade: each discovered account carries its own
        ``terminal_path`` (the directory containing its ``terminal64.exe``).
        The broker will attach to whatever account is already logged into that
        terminal — no login/password is required or used.

        Args:
            terminal_path: Directory path containing the MT5 terminal64.exe.
            magic: Order magic number (default registry ensemble).

        Returns:
            An unconnected MT5Broker. Call ``connect()`` to attach.
        """
        return cls(login=0, password="", server="", magic=magic, terminal_path=str(terminal_path))

    def connect(self) -> bool:
        try:
            import MetaTrader5 as mt5  # ponytail: only dep; pip install MetaTrader5
        except ImportError:
            raise RuntimeError("MetaTrader5 lib missing — pip install MetaTrader5")
        self._mt5 = mt5
        import logging as _logging
        import os as _os
        _logger = _logging.getLogger(__name__)
        # Multi-terminal copytrade: an explicit terminal_path overrides the env
        # default so each MT5Broker attaches to its own terminal64.exe.
        # discovered terminal_path may be a directory (from account_discovery),
        # so append terminal64.exe if it doesn't already look like an exe path.
        if self.terminal_path:
            term_path = self.terminal_path
            if not term_path.lower().endswith(("terminal64.exe", "terminal.exe")):
                term_path = _os.path.join(term_path, "terminal64.exe")
        else:
            term_path = _os.environ.get("MT5_TERMINAL_PATH") or tool_paths.first_existing_mt5_terminal()
        # terminal. Attach to the running session FIRST (no creds) and adopt
        # the active account; only fall back to a credential login when the
        # terminal is not already authenticated. Prevents QNA from
        # switching/logging-into the wrong account (e.g. Exness #999 or the
        # stale config server name instead of ValetaxIntl-Live2 #372044706).
        try:
            attach_kwargs = {"timeout": 15000}
            if term_path:
                attach_kwargs["path"] = term_path
            if mt5.initialize(**attach_kwargs):
                info = mt5.account_info()
                if info is not None:
                    identity = self._live_account_identity()
                    if identity is None:
                        raise RuntimeError(
                            "MT5 attached session has no complete login/server/trade_mode identity"
                        )
                    self.login, self.server, self.account_type = identity
                    self.connected = True
                    self._snapshot_symbols()  # GATE-2: real symbol catalog
                    _logger.info(
                        "MT5Broker: attached to ALREADY-LOGGED-IN terminal account "
                        "login=%s server=%s account_type=%s",
                        self.login, self.server, self.account_type.value,
                    )
                    return True
                # Initialized but not logged in — fall through to credential login.
        except Exception as _e:
            _logger.debug("MT5Broker attach-to-session failed (will try credential login): %s", _e)
        if not self.login:
            raise RuntimeError(
                "MT5 not logged in and no login provided (REAL-ONLY — cannot trade)"
            )
        # retry=3 survives transient IPC timeouts; timeout=15000ms bounds each try.
        for attempt in range(3):
            try:
                login_kwargs = dict(
                    login=self.login,
                    password=self.password,
                    server=self.server,
                    timeout=15000,
                )
                if term_path:
                    login_kwargs["path"] = term_path
                ok = mt5.initialize(**login_kwargs)
                if ok:
                    # Bind to the authenticated identity MT5 reports. Refuse
                    # an initialize result that landed on a different account
                    # or cannot prove which account is active.
                    identity = self._live_account_identity()
                    if identity is None:
                        raise RuntimeError(
                            "MT5 credential login succeeded but active account identity is unavailable"
                        )
                    live_login, live_server, live_type = identity
                    if (
                        live_login != self.login
                        or live_server.casefold() != self.server.strip().casefold()
                    ):
                        raise RuntimeError(
                            "MT5 credential login resolved to a different account: "
                            f"requested login={self.login} server={self.server!r}, "
                            f"active login={live_login} server={live_server!r}"
                        )
                    self.login, self.server, self.account_type = identity
                    self.connected = True
                    self._snapshot_symbols()  # GATE-2: real symbol catalog
                    _logger.info(
                        "MT5Broker: credential login OK login=%s server=%s "
                        "account_type=%s",
                        self.login, self.server, self.account_type.value,
                    )
                    return True
                err = mt5.last_error()
                if isinstance(err, (tuple, list)) and err and err[0] == -10005:
                    # -10005 IPC timeout — transient, retry after brief pause
                    import time as _t
                    _t.sleep(1.5 * (attempt + 1))
                    continue
                raise RuntimeError(f"MT5 init failed: {err}")  # ponytail: fail-closed, no silent paper fallback
            except RuntimeError:
                raise
            except Exception as e:  # unexpected — fail closed
                raise RuntimeError(f"MT5 init exception: {e}")
        raise RuntimeError("MT5 init failed after retries: IPC timeout")

    # Retcode names used to be matched here as a bare set. The decision now
    # lives in engine/execution/brokers/retcodes.py, which classifies the
    # refusal before deciding whether a retry is worthwhile — including for the
    # codes this set never mentioned (10017 trade disabled, 10018 market
    # closed), which is how they became invisible.
    # ── GATE-2: broker suffix auto-detect ────────────────────────────
    # Instead of hardcoding ".vx" (Valetax) or any broker-specific suffix,
    # we snapshot the terminal's REAL tradable symbol list once at connect
    # and resolve every internal symbol against it. Works for any broker:
    # Valetax (.vx), Exness (bare), IC Markets (.m), Future (.r), etc.
    def _snapshot_symbols(self) -> None:
        """Snapshot ALL terminal symbols for suffix auto-detect.

        Stores every symbol the terminal knows about (trade_mode 0 and 4).
        resolve_symbol() will pick the best match at order time.  This
        lets us support ANY broker suffix: bare, .vx, .vxc, .m, .r, etc.
        """
        try:
            raw = self._mt5.symbols_get() or []
            self._available_symbols = {
                s.name.lower(): (s.name, s.trade_mode)
                for s in raw
            }
        except Exception:
            self._available_symbols = {}
        self._symbol_catalog = BrokerSymbolCatalog(
            self._available_symbols,
            server=self.server,
        )
        self.broker_identity = self._symbol_catalog.identity
        if self._available_symbols:
            _module_logger.info(
                "MT5 SYMBOL CATALOG broker=%s server=%s suffixes=%s",
                self.broker_identity.broker_id,
                self.server,
                self._symbol_catalog.observed_suffixes(),
            )

    def resolve_symbol(self, qna_symbol: str) -> str:
        """Resolve internal symbol to the terminal's actual tradable name.

        Candidate order: exact → dash-stripped → base-only → suffixed
        variants of the base. The base is always the symbol WITHOUT any
        existing suffix (so "EURUSD.vx" probes "EURUSD.vxc", not
        "EURUSD.vx.vxc"). Only candidates that exist in the terminal's
        own symbol list are accepted.

        v8.0.12 FIX: MT5 trade_mode semantics:
          0=DISABLED, 1=LONG_ONLY, 2=SHORT_ONLY, 3=CLOSE_ONLY, 4=FULL
        The old code PREFERRING trade_mode=0 was fatal — it selected
        DISABLED symbols over FULL ones. Now prefers HIGHER trade_mode.
        """
        avail = getattr(self, "_available_symbols", {}) or {}
        catalog = getattr(self, "_symbol_catalog", None)
        if catalog is not None:
            match = catalog.resolve(qna_symbol)
            if match is not None:
                _module_logger.debug(
                    "MT5 SYMBOL RESOLVED %s -> %s (broker=%s source=%s suffix=%r)",
                    qna_symbol,
                    match.name,
                    self.broker_identity.broker_id,
                    match.source,
                    match.suffix,
                )
                return match.name

        base = _mt5_symbol(qna_symbol)
        bare = base.split(".")[0] if "." in base else base
        candidates = [qna_symbol, qna_symbol.replace("-", ""), base, bare]
        # suffix probes derived from what this terminal actually hosts
        suffixes = set()
        for name, _tm in avail.values():
            if "." in name:
                suffixes.add("." + name.rsplit(".", 1)[1])
        for suf in sorted(suffixes):
            candidates.append(bare + suf)

        # Collect all hits — prefer HIGHER trade_mode (4=FULL > 0=DISABLED)
        best_tradeable = None  # best with trade_mode >= 3 (close/full)
        best_any = None        # any trade_mode > 0
        for cand in candidates:
            hit = avail.get(cand.lower())
            if hit is None:
                continue
            name, trade_mode = hit
            if trade_mode == 0:
                continue  # skip DISABLED symbols entirely
            if trade_mode >= 3 and best_tradeable is None:
                best_tradeable = name
            if best_any is None:
                best_any = name
        result = best_tradeable or best_any or base
        return result

    def symbol_info(self, qna_symbol: str) -> Optional[object]:
        """Return the raw ``mt5.SymbolInfo`` for a resolved QNA symbol."""
        broker_name = self.resolve_symbol(qna_symbol)
        if broker_name is None:
            return None
        return self._mt5.symbol_info(broker_name) if self._mt5 else None

    def symbol_info_tick(
        self, qna_symbol: str
    ) -> Optional[Tuple[float, float, float, float]]:
        """Return ``(bid, ask, last, volume)`` for a resolved QNA symbol.

        Returns ``None`` when the symbol cannot be resolved (fail-closed).
        """
        broker_name = self.resolve_symbol(qna_symbol)
        if broker_name is None or self._mt5 is None:
            return None
        tick = self._mt5.symbol_info_tick(broker_name)
        if tick is None:
            return None
        return (tick.bid, tick.ask, tick.last, tick.volume)

    def get_current_price(self, qna_symbol: str, side: str) -> float:
        """Return the executable ask for BUY or bid for SELL from the live MT5 tick."""
        if not self.connected or self._mt5 is None:
            raise RuntimeError("MT5 is not connected; live price is unavailable")
        side = str(side or "").strip().lower()
        if side not in ("buy", "sell"):
            raise ValueError("side must be buy or sell")
        tick = self.symbol_info_tick(qna_symbol)
        if tick is None:
            raise RuntimeError(f"Live MT5 tick unavailable for {qna_symbol}")
        bid, ask, _last, _volume = tick
        price = float(ask if side == "buy" else bid)
        if not math.isfinite(price) or price <= 0:
            raise RuntimeError(f"Invalid live MT5 price for {qna_symbol}: {price}")
        return price

    @staticmethod
    def _clamp_volume(quantity: float, symbol_info) -> float:
        """Round volume DOWN to broker steps; never increase requested risk."""
        if not symbol_info:
            raise RuntimeError("MT5 symbol specifications unavailable; volume cannot be validated")
        try:
            requested = float(quantity)
            vol_step = float(getattr(symbol_info, "volume_step", 0.0))
            vol_min = float(getattr(symbol_info, "volume_min", 0.0))
            vol_max = float(getattr(symbol_info, "volume_max", 0.0))
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Invalid MT5 volume specifications") from exc
        if not all(math.isfinite(value) for value in (requested, vol_step, vol_min, vol_max)):
            raise RuntimeError("Non-finite MT5 volume or volume specifications")
        if requested <= 0 or vol_step <= 0 or vol_min <= 0 or vol_max < vol_min:
            raise RuntimeError("Invalid requested volume or MT5 volume limits")
        if requested < vol_min:
            raise RuntimeError(
                f"requested volume {requested} below broker minimum {vol_min}; "
                "refusing to round risk upward"
            )
        capped = min(requested, vol_max)
        steps = math.floor((capped / vol_step) + 1e-12)
        normalized = round(steps * vol_step, 8)
        if normalized < vol_min:
            raise RuntimeError(
                f"normalized volume {normalized} below broker minimum {vol_min}"
            )
        if normalized > requested + 1e-10:
            raise RuntimeError("volume normalization would increase requested risk")
        return normalized

    def get_contract_size(self, qna_symbol: str) -> float:
        """Return the broker's underlying units per lot for this symbol."""
        if not self.connected or self._mt5 is None:
            raise RuntimeError("MT5 is not connected; contract size is unknown")
        info = self.symbol_info(qna_symbol)
        if info is None:
            raise RuntimeError(f"MT5 symbol specifications unavailable for {qna_symbol}")
        contract_size = float(getattr(info, "trade_contract_size", 0.0) or 0.0)
        if not math.isfinite(contract_size) or contract_size <= 0:
            raise RuntimeError(f"Invalid contract size for {qna_symbol}: {contract_size}")
        return contract_size

    def calculate_position_size(
        self,
        qna_symbol: str,
        side: str,
        entry_price: float,
        stop_loss_price: float,
        risk_pct: float,
    ) -> float:
        """Calculate MT5 lots from account-currency loss at the actual stop.

        Uses MT5 order_calc_profit for one lot, so contract size, tick value,
        quote-currency conversion, and instrument-specific calculation are
        delegated to the broker. Volume is rounded DOWN to the broker step.
        If the risk budget cannot afford the minimum volume, this refuses the
        trade rather than rounding up to the broker minimum.
        """
        if not self.connected or self._mt5 is None:
            raise RuntimeError("MT5 is not connected; position sizing is unavailable")
        side = str(side or "").strip().lower()
        if side not in ("buy", "sell"):
            raise ValueError("side must be buy or sell")
        try:
            entry = float(entry_price)
            stop = float(stop_loss_price)
            requested_risk = float(risk_pct)
        except (TypeError, ValueError) as exc:
            raise ValueError("entry, stop loss, and risk percentage must be numeric") from exc
        if not all(math.isfinite(value) for value in (entry, stop, requested_risk)):
            raise ValueError("entry, stop loss, and risk percentage must be finite")
        if entry <= 0 or stop <= 0 or requested_risk <= 0:
            raise ValueError("entry, stop loss, and risk percentage must be positive")
        if side == "buy" and stop >= entry:
            raise ValueError("BUY stop loss must be below entry")
        if side == "sell" and stop <= entry:
            raise ValueError("SELL stop loss must be above entry")

        from quant_nanggroe.engine.risk.constants import MAX_RISK_PER_TRADE

        max_risk = float(MAX_RISK_PER_TRADE)
        effective_risk = min(requested_risk, max_risk)
        if effective_risk <= 0 or not math.isfinite(effective_risk):
            raise RuntimeError("Constitutional per-trade risk limit is unusable")

        broker_symbol = self.resolve_symbol(qna_symbol)
        if broker_symbol is None:
            raise RuntimeError(f"MT5 symbol cannot be resolved: {qna_symbol}")
        info = self._mt5.symbol_info(broker_symbol)
        if info is None or int(getattr(info, "trade_mode", 0) or 0) == 0:
            raise RuntimeError(f"MT5 symbol is unavailable or disabled: {broker_symbol}")

        equity = float(self.get_equity())
        if not math.isfinite(equity) or equity <= 0:
            raise RuntimeError("MT5 account equity is unavailable or invalid")
        risk_amount = equity * effective_risk
        order_type = (
            self._mt5.ORDER_TYPE_BUY if side == "buy" else self._mt5.ORDER_TYPE_SELL
        )
        try:
            one_lot_stop_pnl = self._mt5.order_calc_profit(
                order_type, broker_symbol, 1.0, entry, stop
            )
        except Exception as exc:
            raise RuntimeError("MT5 could not calculate one-lot loss at the stop") from exc
        if one_lot_stop_pnl is None:
            raise RuntimeError("MT5 could not calculate one-lot loss at the stop")
        one_lot_stop_pnl = float(one_lot_stop_pnl)
        if not math.isfinite(one_lot_stop_pnl) or one_lot_stop_pnl >= 0:
            raise RuntimeError(
                "MT5 stop-loss calculation is invalid; expected a finite negative PnL"
            )

        raw_volume = risk_amount / abs(one_lot_stop_pnl)
        volume_min = float(getattr(info, "volume_min", 0.0) or 0.0)
        volume_max = float(getattr(info, "volume_max", 0.0) or 0.0)
        volume_step = float(getattr(info, "volume_step", 0.0) or 0.0)
        if not all(math.isfinite(v) for v in (raw_volume, volume_min, volume_max, volume_step)):
            raise RuntimeError("MT5 returned non-finite volume specifications")
        if volume_min <= 0 or volume_step <= 0 or volume_max < volume_min:
            raise RuntimeError("MT5 returned invalid min/max/step volume specifications")
        if raw_volume < volume_min:
            raise RuntimeError(
                f"risk budget supports {raw_volume:.8f} lots, below broker minimum "
                f"{volume_min}; refusing to increase risk"
            )

        volume = math.floor((min(raw_volume, volume_max) / volume_step) + 1e-12) * volume_step
        volume = round(volume, 8)
        if volume < volume_min or volume <= 0 or volume > raw_volume + 1e-10:
            raise RuntimeError("No valid broker volume fits within the requested risk budget")

        account = self._mt5.account_info()
        margin_free = float(getattr(account, "margin_free", 0.0) or 0.0) if account else 0.0
        if not math.isfinite(margin_free) or margin_free <= 0:
            raise RuntimeError("MT5 free margin is unavailable or invalid")
        margin_required = self._mt5.order_calc_margin(
            order_type, broker_symbol, volume, entry
        )
        if margin_required is None:
            raise RuntimeError("MT5 could not calculate required margin")
        margin_required = float(margin_required)
        if not math.isfinite(margin_required) or margin_required <= 0:
            raise RuntimeError("MT5 returned invalid or unavailable required margin")
        if margin_required > margin_free:
            margin_per_lot = margin_required / volume if volume > 0 else 0.0
            if margin_per_lot <= 0 or not math.isfinite(margin_per_lot):
                raise RuntimeError("Cannot derive a valid margin-per-lot value")
            margin_volume = math.floor(
                (min(volume, margin_free / margin_per_lot) / volume_step) + 1e-12
            ) * volume_step
            volume = round(margin_volume, 8)
            if volume < volume_min or volume <= 0:
                raise RuntimeError("Available free margin cannot support broker minimum volume")
            margin_required = self._mt5.order_calc_margin(
                order_type, broker_symbol, volume, entry
            )
            if (
                margin_required is None
                or not math.isfinite(float(margin_required))
                or float(margin_required) <= 0
                or float(margin_required) > margin_free
            ):
                raise RuntimeError("Order exceeds available free margin after step rounding")

        return volume

    def _live_account_identity(self) -> tuple[int, str, AccountType] | None:
        """Read one coherent identity for the session THIS order would reach.

        Login, server, and trade mode must come from the same MT5 snapshot. A
        cached DEMO type paired with a newly switched terminal session could
        otherwise authorize an account other than the one the broker was bound
        to at connect time. If MT5 cannot provide the snapshot, the caller must
        refuse the order rather than reuse cached identity.
        """
        try:
            info = self._mt5.account_info() if self._mt5 is not None else None
        except Exception:  # noqa: BLE001 - a terminal that cannot answer is UNKNOWN
            info = None
        if info is None:
            return None

        login = getattr(info, "login", None)
        server = getattr(info, "server", None)
        if isinstance(login, bool) or not isinstance(login, int) or login <= 0:
            return None
        if not isinstance(server, str) or not server.strip():
            return None
        return login, server.strip(), account_type_from_info(info)

    def _live_account_type(self) -> AccountType:
        """Return the current type, or UNKNOWN if the terminal cannot answer."""
        identity = self._live_account_identity()
        return identity[2] if identity is not None else AccountType.UNKNOWN

    def place_order(self, order: Order) -> str:
        if not self.connected:
            raise RuntimeError("not connected")

        # Kill-switch gate. The connector is reachable by any caller, not only
        # order_gateway, so the halt must be enforced here too. Risk-reducing
        # orders stay allowed unless the switch is explicitly forbidding hold
        # (LEVEL_3); anything unreadable refuses the order.
        from quant_nanggroe.engine.risk.kill_switch import (
            KillSwitch,
            configure_kill_switch_file,
        )

        try:
            configure_kill_switch_file()
            _ks = getattr(self, "kill_switch", None) or KillSwitch()
            _reduce_only = bool((getattr(order, "metadata", {}) or {}).get("reduce_only"))
            if _reduce_only:
                # The metadata flag is a request, not evidence. Prove it
                # against the live broker book before it can exempt the order
                # from the halt. Any unreadable book or unproven claim is
                # opening risk and must pass `can_trade()`.
                try:
                    from quant_nanggroe.engine.execution.risk_reduction import (
                        verify_risk_reducing,
                    )

                    _reduce_only = verify_risk_reducing(
                        order.side,
                        order.quantity,
                        order.symbol,
                        self.get_positions(),
                    )
                except Exception:  # noqa: BLE001 - unreadable proof is a deny
                    _reduce_only = False
            if _reduce_only:
                if not _ks.can_hold_positions():
                    raise RuntimeError(
                        "KILL_SWITCH_FORBIDS_HOLDING: LEVEL_3 refuses even a "
                        "risk-reducing request."
                    )
            elif not _ks.can_trade():
                raise RuntimeError(
                    "KILL_SWITCH_ACTIVE: trading halted; refusing new risk."
                )
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001 - unreadable is not permission
            raise RuntimeError(
                f"KILL_SWITCH_UNREADABLE: {exc} — refusing the order."
            ) from exc

        # LAST GATE before order_send. builder.py already filters discovered
        # accounts, but a broker can be constructed directly by any caller, and
        # `connect()` adopts whatever account the terminal happens to be logged
        # into — including the funded Elite account, which is analysis-only.
        # Re-checking here means a future path that skips the builder still
        # cannot trade it. There is no legitimate reason for this check to be
        # reachable with a refusal on a correctly configured account.
        from quant_nanggroe.engine.execution.account_policy import evaluate_account
        # Read login, server, and trade mode from one live-session snapshot.
        # The terminal can be switched after connect; combining cached login /
        # server with a fresh DEMO type would spend one account's verdict on
        # another account's order.
        _identity = self._live_account_identity()
        if _identity is None:
            raise RuntimeError(
                "ACCOUNT_IDENTITY_UNAVAILABLE: MT5 did not provide a complete "
                "login/server/trade_mode snapshot; order refused"
            )
        _live_login, _live_server, _acct_type = _identity
        _bound_login = getattr(self, "login", None)
        _bound_server = getattr(self, "server", None)
        if (
            isinstance(_bound_login, bool)
            or not isinstance(_bound_login, int)
            or not isinstance(_bound_server, str)
            or not _bound_server.strip()
            or _live_login != _bound_login
            or _live_server.casefold() != _bound_server.strip().casefold()
        ):
            raise RuntimeError(
                "ACCOUNT_IDENTITY_CHANGED: MT5 session no longer matches the "
                f"connected broker (bound login={_bound_login!r} "
                f"server={_bound_server!r}; live login={_live_login} "
                f"server={_live_server!r}); reconnect before ordering"
            )
        _acct = evaluate_account(_live_login, _live_server, _acct_type)
        if not _acct.may_trade:
            raise RuntimeError(
                f"ACCOUNT POLICY REFUSAL: order blocked on login={_live_login} "
                f"server={_live_server!r} account_type={_acct_type.value} — "
                f"{_acct.reason}"
            )

        sym = self.resolve_symbol(order.symbol)
        avail_entry = (getattr(self, "_available_symbols", {}) or {}).get(sym.lower())
        tm = avail_entry[1] if avail_entry and isinstance(avail_entry, tuple) else "?"
        import logging as _log
        _log.getLogger(__name__).info(
            "place_order: %s -> resolved=%s (trade_mode=%s, available=%d)",
            order.symbol, sym, tm, len(getattr(self, "_available_symbols", {})),
        )
        if not self._mt5.symbol_select(sym, True):
            raise RuntimeError(f"MT5 symbol unavailable: {sym}")

        # R5 hotfix (F2): engine OrderSide is an enum ("BUY"/"SELL" uppercase)
        # while connector Orders carry plain "buy"/"sell". Comparing the enum
        # against the lowercase literal was always False → EVERY order went
        # out as ORDER_TYPE_SELL. Normalize via .value first.
        side_str = getattr(order.side, "value", order.side)
        side_str = str(side_str).strip().lower()
        if side_str not in ("buy", "sell"):
            raise RuntimeError(f"invalid order side: {order.side!r}")
        is_buy = side_str == "buy"

        # v8.0.12 FIX: filling_mode is a BITMASK, not an enum index.
        # SYMBOL_FILLING_FOK=1, SYMBOL_FILLING_IOC=2 (MT5 docs).
        # ORDER_FILLING_FOK=0, ORDER_FILLING_IOC=1, ORDER_FILLING_RETURN=2.
        # The old code treated bitmask 1 as enum IOC — ALWAYS WRONG.
        # ValetaxIntl-Live2 .vx symbols: filling_mode=1 (FOK only) →
        # required ORDER_FILLING_FOK(0), not ORDER_FILLING_IOC(1).
        _sym_info = self._mt5.symbol_info(sym)
        _raw_vol = self._clamp_volume(float(order.quantity), _sym_info)
        _filling = self._mt5.ORDER_FILLING_FOK
        if _sym_info:
            fm = getattr(_sym_info, "filling_mode", 0)
            if fm & 2:   # IOC bit set
                _filling = self._mt5.ORDER_FILLING_IOC
            elif fm & 1:  # FOK bit set
                _filling = self._mt5.ORDER_FILLING_FOK
            else:         # unknown — safe fallback
                _filling = self._mt5.ORDER_FILLING_RETURN

        # Attribution must come from the ORDER, not from the connector's
        # constructor default. `self.magic` is 888888 unless builder.py
        # overrides it, and 888888 is registry-assigned to "ensemble" — so
        # every live order was written to the journal as an ensemble trade.
        # Measured: 706 of 723 journal rows carry it. magic_registry is the
        # single source of truth and returns a stable per-strategy value for
        # every name, including unregistered ones, so derive it here.
        strat = order.strategy if hasattr(order, "strategy") else None
        if strat is None and hasattr(order, "metadata") and isinstance(order.metadata, dict):
            strat = (
                order.metadata.get("strategy_name")
                or order.metadata.get("strategy")
                or None
            )
        # An order with no strategy must not inherit the 888888 default, which
        # the registry assigns to "ensemble" — that is a false attribution, not
        # a neutral one. Fall back to the constructor's magic only when the
        # caller deliberately set a non-default one; otherwise record the
        # origin as genuinely unknown.
        if strat:
            _magic = magic_for_strategy(strat)
        elif self.magic != _DEFAULT_MAGIC:
            _magic = self.magic
        else:
            _magic = UNKNOWN_MAGIC

        req = {
            "action": self._mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": _raw_vol,
            "type": self._mt5.ORDER_TYPE_BUY if is_buy else self._mt5.ORDER_TYPE_SELL,
            "deviation": 20,
            "magic": _magic,
            "type_filling": _filling,
            "type_time": self._mt5.ORDER_TIME_GTC,
        }
        # Comment is a human-readable echo only; the magic above is what the
        # journal keys on. An unattributed order must not claim a strategy.
        req["comment"] = (str(strat)[:31] if strat else "")
        # A closing DEAL must name the position it reduces. Without the ticket
        # MT5 can open a new opposite position instead of closing the existing
        # one, so the "reduce_only" exemption would still leave the book with
        # two positions. Only carried when the caller resolved a ticket.
        _meta = getattr(order, "metadata", {}) or {}
        _position_ticket = _meta.get("position_ticket") or _meta.get("position")
        if _position_ticket:
            req["position"] = int(_position_ticket)
        if order.stop_loss is not None:
            req["sl"] = float(order.stop_loss)
        if order.take_profit is not None:
            req["tp"] = float(order.take_profit)

        # Fail-closed edge gate: no validated OOS evidence => no new position.
        from quant_nanggroe.engine.risk.trading_permission import (
            enforce_trading_permission,
        )
        # A close, a stop attach, or a stop tighten must never be refused: the
        # edge gate governs OPENING new risk only. `order.strategy` resolves
        # from the metadata dict the adapter now forwards.
        meta = order.metadata if isinstance(order.metadata, dict) else {}
        enforce_trading_permission(
            order.strategy or strat,
            risk_reducing=_reduce_only,
            account_type=_acct_type,
            symbol=sym,
        )

        # Refusals are classified before anything is retried. The retry
        # decision belongs to the error class, not to a hand-maintained tuple
        # of "probably transient" numbers: a TIMING refusal (market closed)
        # is worth resubmitting and a HARD denial (trade disabled) is not,
        # and only the class knows which is which.
        #
        # 10017 "Trade disabled" is not transient in any sense. The account or
        # terminal cannot trade; resubmitting burns broker quota, leaves no
        # trail for the operator, and can trip the circuit breaker on a
        # condition that no amount of cooling down will fix. It breaks out on
        # the first attempt and propagates as MT5TradeRefused so the caller
        # can see the class rather than a bare retcode inside a message.
        max_retries = 2
        last_error = None
        for attempt in range(max_retries):
            # Refresh tick price on each attempt (requote = stale price)
            tick = self._mt5.symbol_info_tick(sym)
            if tick is None:
                raise RuntimeError(f"no tick for {sym}")
            req["price"] = tick.ask if is_buy else tick.bid

            # Re-read immediately before each send attempt. The terminal is a
            # process-global session and may have changed while symbol, price,
            # and policy checks were running. Any change requires reconnecting
            # so this broker's bound identity and the order target stay aligned.
            _send_identity = self._live_account_identity()
            if _send_identity is None or _send_identity != _identity:
                raise RuntimeError(
                    "ACCOUNT_IDENTITY_CHANGED: MT5 identity changed or became "
                    "unreadable immediately before order_send; order refused"
                )

            # The connector is reachable by any caller, not only
            # ``ExecutionManager``. Send the built request through the
            # sanctioned gateway so kill switch, admission, edge and the
            # constitutional size gate all run at the terminal boundary.
            from quant_nanggroe.engine.execution.order_gateway import (
                send_order_request,
            )

            try:
                _balance = float(self.get_balance())
            except Exception:
                _balance = 0.0
            try:
                _contract_size = float(
                    getattr(_sym_info, "trade_contract_size", 0.0) or 0.0
                )
            except (TypeError, ValueError):
                _contract_size = 0.0
            res = send_order_request(
                self._mt5,
                req,
                strategy=order.strategy or strat,
                risk_reducing=_reduce_only,
                account_type=_acct_type,
                direction="BUY" if is_buy else "SELL",
                entry=float(req["price"]),
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                account_balance=_balance,
                contract_size=_contract_size if _contract_size > 0 else None,
                account_login=int(getattr(self, "login", 0) or 0),
            )
            res_retcode = getattr(res, "retcode", None)
            res_name = getattr(res, "retcode_name", None)
            if is_complete_fill(res_retcode, res_name):
                return str(res.order)
            if is_partial_fill(res_retcode, res_name):
                # A partial fill is a real broker position. Never retry it and
                # never downgrade it to a rejection: surface it so the caller
                # records PARTIALLY_FILLED and reconciles the residue.
                filled = getattr(res, "volume", None)
                raise MT5PartialFill(
                    order_id=str(getattr(res, "order", "")),
                    requested_volume=float(order.quantity),
                    filled_volume=float(filled) if filled is not None else None,
                )

            last_error = res
            refusal = refusal_from_result(res)
            if refusal.retryable and attempt < max_retries - 1:
                import time as _t
                _t.sleep(1.0 * (attempt + 1))
                continue
            raise refusal_from_result(res, "MT5 order refused.")

        # Unreachable in practice: the loop either returns, or raises. Kept as
        # a hard stop so a subclassed _mt5 that reports a falsy result cannot
        # fall out of the loop and return an unbound order id.
        raise MT5TradeRefused(
            classify_retcode(None, None), "MT5 order refused without a result."
        )

    def get_positions(self) -> List[Position]:
        if not self.connected:  # ponytail: fail-closed, consistent with get_balance/place_order
            raise RuntimeError("not connected")
        out = []
        for p in self._mt5.positions_get() or []:
            try:
                contract_size: Optional[float] = self.get_contract_size(p.symbol)
            except Exception:
                contract_size = None
            if contract_size is None:
                market_value = None
            else:
                market_value = abs(float(p.volume) * contract_size * float(p.price_current))
                if not math.isfinite(market_value):
                    market_value = None
            out.append(Position(
                symbol=p.symbol, quantity=p.volume, entry_price=p.price_open,
                current_price=p.price_current, pnl=p.profit, broker=BrokerType.MT5.value,
                ticket=getattr(p, "ticket", None),
                side={0: "buy", 1: "sell"}.get(getattr(p, "type", None)),
                contract_size=contract_size,
                market_value=market_value))
        return out

    def account_snapshot(self) -> Dict[str, Any]:
        """Return the active account as a normalised dict.

        Mirrors ``MT5XBroker.account_snapshot`` so callers (risk seeding,
        adapter ``get_account``, builder sync) never need a raw
        ``MetaTrader5`` import or private ``_mt5`` access.
        """
        if not self.connected or self._mt5 is None:
            raise RuntimeError("account_snapshot: broker not connected")
        acc = self._mt5.account_info()
        if acc is None:
            return {}
        snapshot: Dict[str, Any] = {
            "login": getattr(acc, "login", getattr(self, "login", 0)),
            "server": getattr(acc, "server", getattr(self, "server", "")),
            "name": getattr(acc, "name", ""),
            "currency": getattr(acc, "currency", ""),
            "balance": float(getattr(acc, "balance", 0.0) or 0.0),
            "equity": float(getattr(acc, "equity", 0.0) or 0.0),
            "margin": float(getattr(acc, "margin", 0.0) or 0.0),
            "free_margin": float(getattr(acc, "margin_free", 0.0) or 0.0),
            "profit": float(getattr(acc, "profit", 0.0) or 0.0),
            "margin_level": float(getattr(acc, "margin_level", 0.0) or 0.0),
        }
        return snapshot

    def get_balance(self) -> float:
        if not self.connected:  # ponytail: fail-closed, consistent with get_balance/place_order
            raise RuntimeError("not connected")
        acc = self._mt5.account_info()
        return float(acc.balance) if acc else 0.0

    def history_deals_get(self, from_dt, to_dt):
        """P0 fix: expose MT5 realized-deal history so RiskManager can read REAL
        daily/weekly P&L (closes the phantom-veto hole). Returns list of deals
        with `.profit` attribute.

        R6 hotfix (F3): a read FAILURE must RAISE, not return []. The old
        swallow made a transient MT5 IPC error indistinguishable from "no
        deals" — RiskManager then overwrote a real -4% day with 0.00 and the
        constitutional loss vetoes went blind. Fail-closed at the data layer.
        """
        if not self.connected or self._mt5 is None:
            raise RuntimeError("history_deals_get: broker not connected")
        deals = self._mt5.history_deals_get(from_dt, to_dt)
        return list(deals) if deals else []

    def get_rates(self, symbol: str, timeframe: int = None, count: int = 200):
        """Fetch OHLCV bars via the broker's own MT5 handle.

        Routes through self._mt5 (the session the broker initialized) to avoid
        the 'copy_rates_from_pos returned exception set' C-API corruption that
        happens when the cycle imports MetaTrader5 as a second bare module and
        calls copy_rates after the broker already initialized the terminal.
        Resolves symbol through resolve_symbol() to handle broker suffixes
        (.vx, .vxc, .m, etc.) automatically.
        Returns a list of rate tuples or empty list on failure.
        """
        if not self.connected or self._mt5 is None:
            return []
        tf = timeframe if timeframe is not None else self._mt5.TIMEFRAME_M15
        resolved = self.resolve_symbol(symbol)
        try:
            raw = self._mt5.copy_rates_from_pos(resolved, tf, 0, count)
            if raw is None:
                return []
            # Return numpy structured array directly — list() destroys dtype
            # names needed by autonomous._fetch_data for DataFrame construction.
            import numpy as _np
            return _np.asarray(raw)
        except Exception:
            return []

    def get_equity(self) -> float:
        """P0 fix: real equity (not balance) for risk/MTM calculations."""
        if not self.connected:
            raise RuntimeError("not connected")
        acc = self._mt5.account_info()
        return float(acc.equity) if acc else 0.0

    def disconnect(self):
        if self._mt5:
            self._mt5.shutdown()
        self.connected = False

