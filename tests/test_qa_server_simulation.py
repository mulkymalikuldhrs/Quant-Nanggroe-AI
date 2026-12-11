"""qa_server must never present fixture data or fake execution as real."""

from __future__ import annotations

import http.client
import json
import threading
from http.server import HTTPServer

from quant_nanggroe.engine import qa_server


def _serve():
    server = HTTPServer(("127.0.0.1", 0), qa_server.QNA_Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def _request(server, method, path):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        conn.request(method, path)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), json.loads(response.read())
    finally:
        conn.close()


def test_get_payloads_are_labelled_simulated():
    server = _serve()
    try:
        status, headers, body = _request(server, "GET", "/api/pnl")
        assert status == 200
        assert headers[qa_server.HEADER] == "true"
        assert body["simulated"] is True
        assert body["source"] == qa_server.SOURCE
        assert body["total"] == 0.0
    finally:
        server.shutdown()
        server.server_close()


def test_post_never_returns_an_executed_order():
    server = _serve()
    try:
        status, _, body = _request(server, "POST", "/api/order")
        assert status == 501
        assert body["status"] == "refused"
        assert "orderId" not in body
    finally:
        server.shutdown()
        server.server_close()
