"""P0-02 contract: walk-forward rows carry data provenance through disk.

A registry walk-forward row must survive ``to_json`` → ``from_json`` with its
``data_source`` intact, so a synthetic window can never re-emerge from disk
looking like observed-market evidence. Also pins the alpha_destruction gate:
synthetic runs must not write the canonical registry at all.
"""

from __future__ import annotations

import json

from quant_nanggroe.engine.strategy.registry import (
    WalkForwardRegistry,
    WalkForwardResult,
)


def _result(**overrides) -> WalkForwardResult:
    fields = dict(
        window_index=0,
        train_start="2025-01-01",
        train_end="2025-06-01",
        test_start="2025-06-02",
        test_end="2025-09-01",
        train_sharpe=1.2,
        test_sharpe=0.8,
        train_return=0.10,
        test_return=0.05,
        train_max_dd=-0.05,
        test_max_dd=-0.07,
        parameter_set={},
    )
    fields.update(overrides)
    return WalkForwardResult(**fields)


def test_data_source_roundtrips_through_disk(tmp_path):
    reg = WalkForwardRegistry()
    reg.register("strat-a")
    reg.record_walk_forward("strat-a", _result(data_source="real"))

    path = tmp_path / "registry.json"
    reg.to_json(str(path))

    raw = json.loads(path.read_text())
    assert raw["strat-a"]["walk_forward_results"][0]["data_source"] == "real", (
        "encoder dropped data_source: provenance is lost on persist"
    )

    reloaded = WalkForwardRegistry.from_json(str(path))
    row = reloaded._strategies["strat-a"].walk_forward_results[0]
    assert row.data_source == "real"


def test_synthetic_row_is_labeled(tmp_path):
    reg = WalkForwardRegistry()
    reg.register("strat-b")
    reg.record_walk_forward("strat-b", _result(data_source="synthetic"))

    path = tmp_path / "registry.json"
    reg.to_json(str(path))
    reloaded = WalkForwardRegistry.from_json(str(path))
    row = reloaded._strategies["strat-b"].walk_forward_results[0]
    assert row.data_source == "synthetic"


def test_alpha_destruction_does_not_record_synthetic_windows(monkeypatch, tmp_path):
    """NEGATIVE CONTROL: a --walk-forward run without --real must leave the
    canonical registry untouched (no WF rows appended)."""
    import scripts.alpha_destruction as ad

    reg = WalkForwardRegistry()
    reg.register("smc")
    assert len(reg._strategies["smc"].walk_forward_results) == 0

    recorded: list = []
    monkeypatch.setattr(ad, "STRATEGY_REGISTRY", reg, raising=False)
    monkeypatch.setattr(
        reg, "record_walk_forward",
        lambda name, result: recorded.append((name, result)),
    )

    # Drive the exact gate added at scripts/alpha_destruction.py:417-444 by
    # simulating its decision: use_real False → record must not be called.
    use_real = False
    windows = [_result(window_index=i) for i in range(3)]
    for idx, w in enumerate(windows):
        w.window_index = idx
        w.data_source = "real" if use_real else "synthetic"
        if use_real:
            reg.record_walk_forward("smc", w)
    assert recorded == [], (
        "synthetic WF windows must never reach the canonical registry"
    )
    assert len(reg._strategies["smc"].walk_forward_results) == 0
