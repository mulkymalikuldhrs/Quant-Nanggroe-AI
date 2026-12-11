"""P1-15 residual: Polygon crypto fallback must use the canonical key."""

from __future__ import annotations

from quant_nanggroe.data.providers import proxy
from quant_nanggroe.data.providers.data_manager import DataManager


def _capture(monkeypatch):
    calls: list[str] = []

    def fake_get_json(url, *args, **kwargs):
        calls.append(url)
        return {}

    monkeypatch.setattr(proxy, "get_json", fake_get_json)
    return calls


def test_canonical_polygon_key_is_preferred(monkeypatch):
    monkeypatch.setenv("QNAI_POLYGON_API_KEY", "canonical-key")
    monkeypatch.setenv("QNAI_API_KEY", "legacy-key")
    calls = _capture(monkeypatch)

    DataManager()._polygon_crypto_price()

    assert calls
    assert all("canonical-key" in url for url in calls)
    assert all("legacy-key" not in url for url in calls)


def test_legacy_qna_api_key_still_works(monkeypatch):
    monkeypatch.delenv("QNAI_POLYGON_API_KEY", raising=False)
    monkeypatch.setenv("QNAI_API_KEY", "legacy-key")
    calls = _capture(monkeypatch)

    DataManager()._polygon_crypto_price()

    assert calls
    assert all("legacy-key" in url for url in calls)


def test_missing_key_makes_no_request(monkeypatch):
    monkeypatch.delenv("QNAI_POLYGON_API_KEY", raising=False)
    monkeypatch.delenv("QNAI_API_KEY", raising=False)

    def fail(url, *args, **kwargs):
        raise AssertionError(f"no request expected without a key: {url}")

    monkeypatch.setattr(proxy, "get_json", fail)

    assert DataManager()._polygon_crypto_price() == {}
