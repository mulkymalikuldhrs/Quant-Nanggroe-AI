"""
StateManager — Live cross-process state management.

Manages the QNA trading state across processes:
- Strategy states (ACTIVE/HIBERNATING/KILLED)
- Position states (open/closed/pending)
- Order states (filled/partial/failed)
- Risk states (within_limits/violation/kill_triggered)
- Session states (boot/connected/disconnected)
"""

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class StateManager:
    """Live cross-process state management with file-based locking."""
    
    STATE_DIR = Path(__file__).parent.parent / "state" / "live"
    LOCK_FILE = STATE_DIR / "state.lock"
    STATE_FILE = STATE_DIR / "state.json"
    
    def __init__(self, state_dir: Optional[str] = None):
        self._dir = Path(state_dir) if state_dir else self.STATE_DIR
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._cache: Dict[str, Any] = {}
        self._last_update: float = 0
        self._cache_ttl = 5.0  # seconds
        
    def get(self, key: str, default: Any = None) -> Any:
        """Get a state value by key."""
        self._ensure_cache_fresh()
        return self._cache.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Set a state value and persist."""
        with self._lock:
            self._cache[key] = value
            self._persist()
    
    def get_strategy_state(self, strategy_name: str) -> str:
        """Get the current state of a strategy (ACTIVE/HIBERNATING/KILLED)."""
        states = self.get("strategy_states", {})
        return states.get(strategy_name, "UNKNOWN")
    
    def set_strategy_state(self, strategy_name: str, state: str) -> None:
        """Set the current state of a strategy."""
        states = self.get("strategy_states", {})
        states[strategy_name] = state
        self.set("strategy_states", states)
    
    def get_positions(self) -> List[Dict]:
        """Get all open positions."""
        return self.get("positions", [])
    
    def add_position(self, position: Dict) -> None:
        """Add a new position."""
        positions = self.get("positions", [])
        positions.append(position)
        self.set("positions", positions)
    
    def get_orders(self) -> List[Dict]:
        """Get all orders."""
        return self.get("orders", [])
    
    def add_order(self, order: Dict) -> None:
        """Add a new order."""
        orders = self.get("orders", [])
        orders.append(order)
        self.set("orders", orders)
    
    def get_session_state(self) -> Dict:
        """Get the current session state."""
        return self.get("session", {"status": "disconnected"})
    
    def set_session_state(self, status: str, **kwargs) -> None:
        """Set the session state."""
        session = {"status": status, **kwargs, "updated_at": datetime.now(timezone.utc).isoformat()}
        self.set("session", session)
    
    def get_risk_state(self) -> Dict:
        """Get the current risk state."""
        return self.get("risk", {"status": "within_limits"})
    
    def set_risk_state(self, status: str, **kwargs) -> None:
        """Set the risk state."""
        risk = {"status": status, **kwargs, "updated_at": datetime.now(timezone.utc).isoformat()}
        self.set("risk", risk)
    
    def get_all(self) -> Dict[str, Any]:
        """Get all state."""
        self._ensure_cache_fresh()
        return dict(self._cache)
    
    def _ensure_cache_fresh(self) -> None:
        """Ensure cache is up-to-date from disk."""
        now = time.time()
        if now - self._last_update < self._cache_ttl and self._cache:
            return
        self._load_from_disk()
        self._last_update = now
    
    def _load_from_disk(self) -> None:
        """Load state from disk."""
        if self.STATE_FILE.exists():
            try:
                with open(self.STATE_FILE) as f:
                    self._cache = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._cache = {}
        else:
            self._cache = {}
    
    def _persist(self) -> None:
        """Persist state to disk."""
        with open(self.LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))
        with open(self.STATE_FILE, "w") as f:
            json.dump(self._cache, f, indent=2, default=str)
    
    def reset(self) -> None:
        """Reset all state."""
        with self._lock:
            self._cache = {}
            self._persist()


class LiveState:
    """Live trading state container."""
    
    def __init__(self, state_manager: Optional[StateManager] = None):
        self.sm = state_manager or StateManager()
    
    def is_connected(self) -> bool:
        return self.sm.get_session_state().get("status") == "connected"
    
    def get_open_positions(self) -> List[Dict]:
        return self.sm.get_positions()
    
    def get_active_strategies(self) -> List[str]:
        states = self.sm.get("strategy_states", {})
        return [name for name, state in states.items() if state == "ACTIVE"]
    
    def get_pnl(self) -> float:
        return self.sm.get("pnl", 0.0)
    
    def update_pnl(self, delta: float) -> None:
        current = self.sm.get("pnl", 0.0)
        self.sm.set("pnl", current + delta)
    
    def is_risk_ok(self) -> bool:
        return self.sm.get_risk_state().get("status") == "within_limits"
    
    def kill_switch_active(self) -> bool:
        return self.sm.get_risk_state().get("kill_triggered", False)


class PositionTracker:
    """Track open positions."""
    
    def __init__(self, state_manager: Optional[StateManager] = None):
        self.sm = state_manager or StateManager()
    
    def add(self, position: Dict) -> None:
        self.sm.add_position(position)
    
    def close(self, position_id: str) -> None:
        positions = self.sm.get_positions()
        self.sm.set("positions", [p for p in positions if p.get("id") != position_id])
    
    def get_all(self) -> List[Dict]:
        return self.sm.get_positions()
    
    def get_by_symbol(self, symbol: str) -> List[Dict]:
        return [p for p in self.sm.get_positions() if p.get("symbol") == symbol]
    
    def total_exposure(self) -> float:
        return sum(p.get("size", 0) * p.get("price", 0) for p in self.sm.get_positions())


class OrderTracker:
    """Track order states."""
    
    def __init__(self, state_manager: Optional[StateManager] = None):
        self.sm = state_manager or StateManager()
    
    def add(self, order: Dict) -> None:
        self.sm.add_order(order)
    
    def update_status(self, order_id: str, status: str) -> None:
        orders = self.sm.get_orders()
        for order in orders:
            if order.get("id") == order_id:
                order["status"] = status
                order["updated_at"] = datetime.now(timezone.utc).isoformat()
                break
        self.sm.set("orders", orders)
    
    def get_all(self) -> List[Dict]:
        return self.sm.get_orders()
    
    def get_pending(self) -> List[Dict]:
        return [o for o in self.sm.get_orders() if o.get("status") == "pending"]
    
    def get_filled(self) -> List[Dict]:
        return [o for o in self.sm.get_orders() if o.get("status") == "filled"]
