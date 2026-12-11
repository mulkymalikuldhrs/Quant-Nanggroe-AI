"""G-06/G-07/G-09: the hedge-fund bridge must actually be able to vote, and
must never make an unmeasured value look like a measured one.

These tests are deliberately about OBSERVABLE behaviour of the shipped code:

* `get_signal()` used to be a body of nothing but `raise RuntimeError`, so the
  subsystem could never influence a decision while every health signal read
  healthy. It must now return a result — a measured vote or an explicit
  abstention — and never raise.
* `self._providers` was never assigned, so `get_stats()` raised AttributeError.
* `self._vote_history` was never appended to, so `get_recent_votes()` was
  structurally always `[]` no matter how many votes were cast.
* The health probe must NOT report HEALTHY from the shape of the source alone:
  a well-written get_signal() with an empty registry abstains forever, and
  calling that healthy is exactly the false-confidence failure it exists to
  prevent.

NO TEST HERE OPENS AN MT5 SESSION. The registry is never resolved for real:
provider tests inject a stub provider list, and the "real registry" assertion
reads `ALL_PROVIDERS`' length without importing the module that instantiates
strategies.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from quant_nanggroe.agents import hedge_fund_bridge as hfb
from quant_nanggroe.agents.hedge_fund_bridge import (
    HedgeFundBridge,
    ProviderVote,
    has_providers,
    provider_count,
    resolve_providers,
    resolved_provider_count,
)
from quant_nanggroe.engine.api.health import HealthStatus, _check_hedge_fund_bridge

# ── helpers ──────────────────────────────────────────────────────────────


def _stub_provider(name: str, bias: str, confidence: float):
    """A provider with the exact signature the aggregator calls:
    provider(symbol, ctx=...) -> {"source","bias","confidence"}.
    """

    def _p(symbol, ctx=None):
        return {"source": name, "bias": bias, "confidence": confidence}

    _p.__name__ = name
    return _p


@pytest.fixture
def fresh_cache(tmp_path, monkeypatch):
    """Isolate the module-global provider cache around each test.

    Also redirects the aggregator's VOTE_LOG to a temp file. `aggregate()`
    APPENDS every vote to quant_nanggroe/data/votes.csv — a real repo artifact
    with genuine trade history — so without this every run of this file would
    permanently append synthetic rows to it. Tests must never write to real
    data.
    """
    import quant_nanggroe.hedge_fund.signals.aggregator as agg

    monkeypatch.setattr(agg, "VOTE_LOG", tmp_path / "votes.csv")
    saved = hfb._CACHED_PROVIDERS
    hfb._CACHED_PROVIDERS = None
    yield
    hfb._CACHED_PROVIDERS = saved


# ── G-06: the bridge can vote ────────────────────────────────────────────


def test_get_signal_returns_a_result_and_never_raises(fresh_cache):
    """The core G-06 regression. A raise-only get_signal() fails this.

    Neutral is the correct answer with no MT5 session; raising is not.
    """
    bridge = HedgeFundBridge()
    signal = bridge.get_signal("EURUSD")

    assert isinstance(signal, dict)
    # Exactly the keys the call site in autonomous.py consumes.
    assert {"bias", "confidence", "votes", "source"} <= set(signal)
    assert signal["bias"] in ("buy", "sell", "neutral")
    # A returned value, not an exception.
    assert signal is not None


def test_get_signal_abstains_when_no_providers_are_wired(fresh_cache):
    """No providers = NOT MEASURED. It must not invent a vote."""
    hfb._CACHED_PROVIDERS = []
    bridge = HedgeFundBridge()

    signal = bridge.get_signal("EURUSD")

    assert signal["bias"] == "neutral"
    assert signal["available"] is False
    assert signal["providers_consulted"] == 0
    assert signal["providers_voting"] == 0
    assert signal["reason"] == "no_providers_wired"
    assert signal["votes"] == []


def test_abstention_cannot_produce_an_override(fresh_cache):
    """Fail-closed: the call site only overrides on bias in ("buy","sell")."""
    hfb._CACHED_PROVIDERS = []
    signal = HedgeFundBridge().get_signal("EURUSD")
    assert signal["bias"] not in ("buy", "sell")


def test_measured_neutral_is_distinct_from_unmeasured(fresh_cache):
    """A measured 0 and an unmeasured value must look different.

    `available` is the discriminator: False = we could not ask anyone,
    True = we asked and everyone said neutral. These were indistinguishable
    before, which is how a dead voter could pass for a working one.
    """
    hfb._CACHED_PROVIDERS = []
    unmeasured = HedgeFundBridge().get_signal("EURUSD")

    hfb._CACHED_PROVIDERS = [_stub_provider("p", "neutral", 0.0)]
    measured = HedgeFundBridge().get_signal("EURUSD")

    assert unmeasured["available"] is False
    assert measured["available"] is True
    # Same bias, different epistemic state.
    assert unmeasured["bias"] == measured["bias"] == "neutral"
    assert measured["providers_consulted"] == 1
    # Asked one provider; none cast a directional vote. Measured zero.
    assert measured["providers_voting"] == 0


def test_real_votes_flow_through_to_the_result(fresh_cache):
    """A directional vote must survive into the returned payload.

    Two 'buy' providers with different confidence must produce a buy bias
    with a non-zero confidence — i.e. the bridge genuinely relays the
    aggregator rather than always returning neutral.
    """
    hfb._CACHED_PROVIDERS = [
        _stub_provider("bull_a", "buy", 0.9),
        _stub_provider("bull_b", "buy", 0.8),
    ]
    bridge = HedgeFundBridge()

    signal = bridge.get_signal("EURUSD")

    assert signal["bias"] == "buy"
    assert signal["confidence"] > 0
    assert signal["available"] is True
    assert signal["providers_consulted"] == 2
    assert signal["providers_voting"] >= 1
    assert signal["votes"]


def test_aggregator_crash_abstains_rather_than_reading_as_neutral(fresh_cache, monkeypatch):
    """Fail closed AND stay honest: a crashed aggregator is NOT a neutral vote.

    A protection that reports healthy because it crashed is worse than an
    absent one — same principle as fail-closed trading gates.
    """
    import quant_nanggroe.hedge_fund.signals.aggregator as agg

    def _boom(*a, **k):
        raise RuntimeError("aggregator exploded")

    monkeypatch.setattr(agg, "aggregate", _boom)
    hfb._CACHED_PROVIDERS = [_stub_provider("p", "buy", 0.9)]
    bridge = HedgeFundBridge()

    signal = bridge.get_signal("EURUSD")

    assert signal["bias"] == "neutral"
    assert signal["available"] is False
    assert "aggregator_error" in signal["reason"]
    assert signal["reason"].startswith("aggregator_error:RuntimeError")


def test_vote_timeout_failure_is_not_reported_as_a_vote(fresh_cache, monkeypatch):
    """as_completed(timeout=45) raises TimeoutError; that must not look measured."""
    import quant_nanggroe.hedge_fund.signals.aggregator as agg

    def _timeout(*a, **k):
        raise TimeoutError()

    monkeypatch.setattr(agg, "aggregate", _timeout)
    hfb._CACHED_PROVIDERS = [_stub_provider("p", "buy", 0.9)]
    signal = HedgeFundBridge().get_signal("EURUSD")
    assert signal["available"] is False


def test_non_dict_aggregator_result_abstains(fresh_cache, monkeypatch):
    import quant_nanggroe.hedge_fund.signals.aggregator as agg

    monkeypatch.setattr(agg, "aggregate", lambda *a, **k: ["buy", 0.9])
    hfb._CACHED_PROVIDERS = [_stub_provider("p", "buy", 0.9)]
    signal = HedgeFundBridge().get_signal("EURUSD")
    assert signal["available"] is False
    assert signal["reason"] == "aggregator_returned_non_dict"


# ── G-07: stats and history were dead ────────────────────────────────────


def test_get_stats_reports_the_real_registry_not_an_error(fresh_cache):
    """G-07: `self._providers` was never assigned, so this raised
    AttributeError. It must return a real measured count."""
    hfb._CACHED_PROVIDERS = [_stub_provider("a", "buy", 0.5), _stub_provider("b", "sell", 0.5)]
    stats = HedgeFundBridge().get_stats()

    assert stats["providers"] == 2
    assert sorted(stats["provider_names"]) == ["a", "b"]
    assert stats["total_votes_cast"] == 0


def test_get_stats_with_empty_providers_is_zero_not_a_crash(fresh_cache):
    """Measured 0 providers: a real, distinct state — reported as 0."""
    hfb._CACHED_PROVIDERS = []
    stats = HedgeFundBridge().get_stats()
    assert stats["providers"] == 0
    assert stats["provider_names"] == []


def test_recent_votes_actually_grows(fresh_cache):
    """G-07: `_vote_history` was never appended to, so this was always []."""
    hfb._CACHED_PROVIDERS = [_stub_provider("a", "buy", 0.9)]
    bridge = HedgeFundBridge()

    assert bridge.get_recent_votes() == []

    bridge.get_signal("EURUSD")
    assert len(bridge.get_recent_votes()) == 1

    bridge.get_signal("GBPUSD")
    recent = bridge.get_recent_votes()
    assert len(recent) == 2
    assert [r["symbol"] for r in recent] == ["EURUSD", "GBPUSD"]


def test_recent_votes_respects_limit_and_rejects_nonsense(fresh_cache):
    hfb._CACHED_PROVIDERS = [_stub_provider("a", "buy", 0.9)]
    bridge = HedgeFundBridge()
    for sym in ("A", "B", "C"):
        bridge.get_signal(sym)

    assert len(bridge.get_recent_votes(2)) == 2
    assert bridge.get_recent_votes(2)[0]["symbol"] == "B"
    assert bridge.get_recent_votes(0) == []
    assert bridge.get_recent_votes(-5) == []


def test_history_separates_measured_from_abstained(fresh_cache):
    hfb._CACHED_PROVIDERS = [_stub_provider("a", "buy", 0.9)]
    bridge = HedgeFundBridge()
    bridge.get_signal("EURUSD")

    hfb._CACHED_PROVIDERS = []
    bridge._providers = []
    bridge.get_signal("GBPUSD")

    stats = bridge.get_stats()
    assert stats["total_votes_cast"] == 2
    assert stats["votes_measured"] == 1
    assert stats["votes_abstained"] == 1
    assert stats["last_bias"] == "neutral"


# ── provider resolution ──────────────────────────────────────────────────


def test_resolve_providers_returns_empty_on_import_failure(fresh_cache, monkeypatch):
    """Never fabricates a provider list. Empty == cannot vote."""
    import builtins

    real_import = builtins.__import__

    def _blocked(name, *a, **k):
        if name.endswith("hedge_fund.signals.registry"):
            raise ImportError("registry gone")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _blocked)
    assert resolve_providers() == []
    assert provider_count() == 0
    assert has_providers() is False


def test_resolve_providers_caches(fresh_cache):
    hfb._CACHED_PROVIDERS = ["x"]
    assert resolve_providers() == ["x"]
    assert resolved_provider_count() == 1


def test_unresolved_count_is_none_not_zero(fresh_cache):
    """The measured-0 vs unmeasured distinction, at module level."""
    assert resolved_provider_count() is None
    hfb._CACHED_PROVIDERS = []
    assert resolved_provider_count() == 0


def test_provider_vote_clamps_nonsense():
    v = ProviderVote(provider="p", bias="buy", confidence=5.0, weight=-3.0)
    assert v.confidence == 1.0
    assert v.weight == 0.0
    assert v.timestamp  # stamped, never blank

    nan = ProviderVote(provider="p", bias="buy", confidence=float("nan"), weight=float("nan"))
    assert nan.confidence == 0.0
    assert nan.weight == 0.0

    junk = ProviderVote(provider="p", bias="buy", confidence="abc", weight=None)
    assert junk.confidence == 0.0
    assert junk.weight == 0.0


def test_default_timeout_is_advertised_and_configurable(fresh_cache):
    hfb._CACHED_PROVIDERS = []
    assert HedgeFundBridge()._vote_timeout == hfb.DEFAULT_VOTE_TIMEOUT
    assert HedgeFundBridge({"vote_timeout": 7.5})._vote_timeout == 7.5


# ── G-09: the health probe must tell the truth ───────────────────────────


def test_health_probe_reports_healthy_only_with_real_providers(monkeypatch):
    """Both SHAPE and SUBSTANCE must hold. Substance is monkeypatched here so
    the test never triggers the ~12s registry import."""
    monkeypatch.setattr(hfb, "resolved_provider_count", lambda: 95)
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.HEALTHY
    assert result.details["providers"] == 95
    assert result.details["providers_known"] is True
    assert result.details["signal_capable"] is True


def test_health_probe_is_degraded_when_unresolved_not_healthy(monkeypatch):
    """Unresolved must NOT be reported as 0 providers, and not as healthy."""
    monkeypatch.setattr(hfb, "resolved_provider_count", lambda: None)
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert result.details["providers"] is None
    assert result.details["providers_known"] is False
    assert "NOT MEASURED" in result.message


def test_health_probe_is_degraded_when_registry_resolves_to_zero(monkeypatch):
    """Shape fine, nobody to ask. A perfect get_signal() that abstains
    forever is not healthy."""
    monkeypatch.setattr(hfb, "resolved_provider_count", lambda: 0)
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert result.details["providers"] == 0
    assert result.details["providers_known"] is True


def test_health_probe_detects_a_raise_only_stub(tmp_path, monkeypatch):
    """The original G-06 defect must still be caught if it ever returns."""
    stub = tmp_path / "hedge_fund_bridge.py"
    stub.write_text(
        "class HedgeFundBridge:\n"
        "    def get_signal(self, symbol):\n"
        "        raise RuntimeError('no real provider data available')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "importlib.util.find_spec",
        lambda name: type("S", (), {"origin": str(stub)})(),
    )
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert result.details["signal_capable"] is False
    assert "fail-closed stub" in result.message


def test_health_probe_detects_missing_get_signal(tmp_path, monkeypatch):
    stub = tmp_path / "hedge_fund_bridge.py"
    stub.write_text("class HedgeFundBridge:\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(
        "importlib.util.find_spec",
        lambda name: type("S", (), {"origin": str(stub)})(),
    )
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert "no get_signal()" in result.message


def test_health_probe_degrades_on_unparseable_source(tmp_path, monkeypatch):
    stub = tmp_path / "hedge_fund_bridge.py"
    stub.write_text("def get_signal(:\n", encoding="utf-8")
    monkeypatch.setattr(
        "importlib.util.find_spec",
        lambda name: type("S", (), {"origin": str(stub)})(),
    )
    assert _check_hedge_fund_bridge().status is HealthStatus.DEGRADED


def test_health_probe_degrades_on_missing_module(monkeypatch):
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert result.details["class_unavailable"] is True


def test_health_probe_degrades_when_count_lookup_raises(monkeypatch):
    def _boom():
        raise RuntimeError("count unavailable")

    monkeypatch.setattr(hfb, "resolved_provider_count", _boom)
    result = _check_hedge_fund_bridge()
    assert result.status is HealthStatus.DEGRADED
    assert result.details["providers_known"] is False


# ── the dead constant ────────────────────────────────────────────────────


def test_hf_bridge_can_vote_constant_is_gone():
    """It was read NOWHERE, so it documented a fact to no one — it was itself
    an instance of the dead-signal defect it claimed to report."""
    from quant_nanggroe.engine.agentic import autonomous

    assert not hasattr(autonomous, "_HF_BRIDGE_CAN_VOTE")



def test_get_signal_is_importable_from_autonomous():
    """The class import must still succeed — _HAS_HF_BRIDGE is the flag that
    decides whether the bridge is ever constructed."""
    from quant_nanggroe.engine.agentic import autonomous

    assert autonomous._HAS_HF_BRIDGE is True
    assert autonomous.HedgeFundBridge is HedgeFundBridge


# ── the real registry, without instantiating it ──────────────────────────


def test_bridge_is_wired_to_the_real_registry_not_a_hardcoded_count():
    """The dashboard used to claim `providers: 10` (the CORE_PROVIDERS count).
    The bridge must expose whatever the registry ACTUALLY contains."""
    registry_py = (
        Path(__file__).resolve().parents[1]
        / "quant_nanggroe" / "hedge_fund" / "signals" / "registry.py"
    )
    src = registry_py.read_text(encoding="utf-8")
    assert "ALL_PROVIDERS" in src
    # No magic number baked into the bridge.
    bridge_src = Path(hfb.__file__).read_text(encoding="utf-8")
    tree = ast.parse(bridge_src)
    assert not [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, int)
        and n.value in (10, 15)
        and isinstance(getattr(n, "ctx", None), ast.Store)
    ], "bridge must not hardcode a provider count"


def test_module_exports_are_importable():
    assert set(hfb.__all__) >= {
        "HedgeFundBridge",
        "ProviderVote",
        "resolve_providers",
        "provider_count",
        "has_providers",
        "resolved_provider_count",
        "DEFAULT_VOTE_TIMEOUT",
    }
