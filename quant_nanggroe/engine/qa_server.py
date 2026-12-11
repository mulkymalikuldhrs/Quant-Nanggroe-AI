"""QNA simulation HTTP server — NOT a data or execution endpoint.

Every response from this server is fabricated fixture data for UI development.
It does not read the trading journal, broker state, strategy registry, or risk
manager, and it never places an order. Each JSON body therefore carries
``"simulated": true`` and ``"source": "qa_server_simulation"``, and the
``X-QNA-Simulated`` response header is set. ``POST`` is refused with 501: an
HTTP surface that answers ``{"status": "executed"}`` without reaching the
sanctioned execution gateway is indistinguishable from a fabrication, so it is
not offered at all.

For real state, use the FastAPI application in ``quant_nanggroe/api`` and the
sanctioned execution gateway. If you need a fixture server for dashboard work,
keep it on a clearly separate port and never point decision tooling at it.
"""

from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

SIMULATED = True
SOURCE = "qa_server_simulation"
HEADER = "X-QNA-Simulated"

# Fixture values are deliberately shaped like real payloads so the dashboard
# can render, but they are static and labelled simulated in every response.
_FIXTURES = {
    "/api/status": {"running": True, "strategies": 0, "daemonPid": None, "lersActive": False, "riskManagerActive": False, "watchDogRestarts": 0},
    "/api/pnl": {"total": 0.0, "daily": 0.0, "weekly": 0.0, "monthly": 0.0, "winRate": 0.0},
    "/api/lers": {"lastSignal": None, "pair": None, "strength": 0.0},
    "/api/risk": {"gates": 0, "breached": 0, "dailyLoss": 0.0, "weeklyLoss": 0.0, "maxDrawdown": 0.0, "dailyLimit": 0.0, "weeklyLimit": 0.0},
    "/api/strategies": {"total": 0, "active": 0, "archived": 0, "withRiskMixin": 0, "withExitLogic": 0},
    "/api/hedge/status": {"total_capital": 0.0, "pnl_today": 0.0, "sharpe": 0.0, "max_drawdown": 0.0, "active_strategies": 0, "allocation": {}},
    "/api/backtest/status": {"engine": "simulation", "strategies_tested": 0, "last_run": None, "walkforward_iterations": 0, "avg_sharpe": 0.0},
    "/api/walkforward": {"iterations": 0, "avg_sharpe": 0.0, "avg_profit_factor": 0.0, "stability": 0.0, "avg_max_drawdown": 0.0},
    "/api/market/data": {},
    "/api/portfolio/status": {"total_assets": 0.0, "cash": 0.0, "positions": 0, "unrealized_pnl": 0.0},
    "/api/agents": {"total": 0, "active": 0, "types": []},
    "/api/autonomous": {"loop_active": False, "cycle": 0, "status": "simulation", "last_cycle_ms": 0, "next_cycle": None},
    "/api/causal": {"regimes": 0, "active": False, "smt_divergence": False, "lead_lag": False, "weather_matrix": False, "thesis_guard": False},
    "/api/memory": {"knowledge_graph": 0, "vector_store": 0, "paging_cache": 0, "entries": 0, "categories": 0},
    "/api/brokers": {"mt5": {"connected": False}, "binance": {"connected": False}, "bybit": {"connected": False}},
    "/api/strategies/viewer": {"strategies": []},
    "/api/market/history": {"prices": []},
}


class QNA_Handler(BaseHTTPRequestHandler):
    def _write(self, status: int, payload: dict) -> None:
        body = {"simulated": SIMULATED, "source": SOURCE, **payload}
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(HEADER, "true")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        payload = _FIXTURES.get(path)
        if payload is None:
            self._write(404, {"path": path, "status": "not_found"})
            return
        self._write(200, payload)

    def do_POST(self) -> None:
        self._write(
            501,
            {
                "status": "refused",
                "reason_code": "SIMULATION_HAS_NO_EXECUTION",
                "detail": "qa_server is a fixture server; orders must go through the sanctioned execution gateway",
            },
        )

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    server = HTTPServer(("localhost", 3000), QNA_Handler)
    print("QNA SIMULATION server on http://localhost:3000 (fabricated fixtures; no execution)")
    server.serve_forever()
