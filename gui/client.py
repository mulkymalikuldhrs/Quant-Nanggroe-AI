"""httpx client mirroring the dashboard's FastAPI calls.

No new backend routes: every method hits an endpoint that already exists in
``quant_nanggroe/api``. The client never reads a key from a file; credentials
come from ``QNA_API_TOKEN`` (or an explicit constructor argument).
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

import httpx


class ApiError(Exception):
    """Backend returned a non-2xx status or the transport failed."""

    def __init__(self, message: str, *, status: int = 0, body: Any = None) -> None:
        self.status = status
        self.body = body
        self.message = message
        super().__init__(message)

    @property
    def retryable(self) -> bool:
        return self.status >= 500 and self.status != 503


class BackendUnavailable(ApiError):
    """HTTP 503 / transport failure: the operator surface must say STOP."""


class QnaApiClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        *,
        token: Optional[str] = None,
        client: Optional[httpx.Client] = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("QNA_API_URL") or "http://localhost:8000").rstrip("/")
        self._token = token if token is not None else os.environ.get("QNA_API_TOKEN")
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
    ) -> Any:
        try:
            response = self._client.request(
                method,
                f"{self.base_url}{path}",
                params=params,
                json=json_body,
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            raise BackendUnavailable(f"backend unreachable: {exc}", status=0) from exc
        if response.status_code == 503:
            raise BackendUnavailable(
                _detail(response) or "backend unavailable (503)", status=503, body=_safe_json(response),
            )
        if response.status_code >= 400:
            raise ApiError(
                _detail(response) or f"HTTP {response.status_code}",
                status=response.status_code,
                body=_safe_json(response),
            )
        return _safe_json(response)

    def get(self, path: str, params: Optional[dict] = None) -> Any:
        return self._request("GET", path, params)

    def post(self, path: str, body: Optional[dict] = None) -> Any:
        return self._request("POST", path, json_body=body)

    # ── endpoints used by the six screens ───────────────────────────
    def status(self) -> dict:
        return self.get("/api/qna-status")

    def readiness(self) -> dict:
        return self.get("/api/readiness")

    def portfolio_summary(self) -> dict:
        return self.get("/api/portfolio/summary")

    def portfolio_risk(self) -> dict:
        return self.get("/api/portfolio/risk")

    def positions(self) -> dict:
        return self.get("/api/trading/positions")

    def trade_history(self, limit: int = 50) -> dict:
        return self.get("/api/trading/history", {"limit": int(limit)})

    def pending_orders(self) -> dict:
        return self.get("/api/trading/orders")

    def kill_switch(self) -> dict:
        return self.get("/api/agents/kill-switch/status")

    def risk_config(self) -> dict:
        return self.get("/api/risk-config")

    def ledger(self) -> dict:
        return self.get("/api/accounts/ledger")

    def market_regime(self) -> dict:
        return self.get("/api/monitor/regime")

    def signals(self) -> dict:
        return self.get("/api/market/signals")

    def fomc_events(self) -> dict:
        return self.get("/api/macro/fomc/events")

    def system_health(self) -> dict:
        return self.get("/api/system/health")

    def doctor(self) -> dict:
        return self.get("/api/system/doctor")

    def guardian(self) -> dict:
        return self.get("/api/system/guardian")

    def monitor_audit(self, limit: int = 50) -> dict:
        return self.get("/api/monitor/audit", {"limit": int(limit)})

    def security_events(self, limit: int = 50) -> dict:
        return self.get("/api/security/events", {"limit": int(limit)})

    def orderbook(self, symbol: str) -> dict:
        return self.get(f"/api/market/orderbook/{symbol}")


def _safe_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text


def _detail(response: httpx.Response) -> str:
    payload = _safe_json(response)
    if isinstance(payload, dict):
        detail = payload.get("detail") or payload.get("message")
        if isinstance(detail, str) and detail:
            return detail
    return ""
