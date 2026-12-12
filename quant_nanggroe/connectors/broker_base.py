"""QuantDinger-inspired multi-broker abstraction layer."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class BrokerType(Enum):
    CRYPTO = "crypto"
    IBKR = "ibkr"
    MT5 = "mt5"
    SIMULATED = "simulated"


@dataclass
class Order:
    symbol: str
    side: str  # buy/sell
    quantity: float
    order_type: str  # market/limit/stop
    price: Optional[float] = None
    stop_loss: Optional[float] = None  # P0 fix: protective SL price sent to broker
    take_profit: Optional[float] = None  # P0 fix: protective TP price sent to broker
    broker: str = ""
    # Strategy attribution and risk-reducing intent must survive the hop from
    # engine.execution.base.Order into this connector. The MT5 edge gate reads
    # the strategy name from here, and a closing order is only allowed through
    # when reduce_only is set. Dropping this dict made every live order raise
    # AttributeError on `order.strategy` and be rejected before order_send.
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def strategy(self) -> Optional[str]:
        """Strategy id carried over from the upstream order, if any."""
        for key in ("strategy", "strategy_name"):
            value = self.metadata.get(key)
            if value:
                return str(value)
        return None


@dataclass
class Position:
    symbol: str
    quantity: float
    entry_price: float
    current_price: float
    pnl: float = 0.0
    broker: str = ""
    #: Broker-side identity. A stop can only be attached to a position the
    #: venue can name, so `ticket` is what `modify_position` addresses. It is
    #: Optional because a broker that does not expose one must not be forced
    #: to invent an identity — but a caller that needs one must fail closed on
    #: `None` rather than substituting 0, which addresses nothing.
    ticket: Optional[int] = None
    #: Direction as the broker reports it, normalised to "buy"/"sell".
    #: `None` means unknown, which callers must treat as a refusal to act:
    #: guessing inverts a short, and an inverted stop walks the loss wider.
    side: Optional[str] = None
    #: Broker-held protective levels. MT5 reports "no stop" as exactly 0.0,
    #: not None — the raw sentinel is preserved here so callers can apply
    #: their own normalisation rather than having it done for them.
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    #: Broker contract size (units per lot). `quantity` is LOTS for MT5, so
    #: notional is `quantity * contract_size * price`; omitting it understates
    #: FX/CFD exposure by 100x. None means the broker did not report it.
    contract_size: Optional[float] = None
    #: Absolute notional in account currency, populated by the adapter when it
    #: can measure it. None means UNMEASURED — consumers must fail closed, not
    #: substitute `quantity * price`.
    market_value: Optional[float] = None


class BrokerConnector(ABC):
    @abstractmethod
    def connect(self) -> bool: ...

    @abstractmethod
    def place_order(self, order: Order) -> str: ...  # returns order_id

    @abstractmethod
    def get_positions(self) -> List[Position]: ...

    @abstractmethod
    def get_balance(self) -> float: ...

    @abstractmethod
    def disconnect(self): ...
