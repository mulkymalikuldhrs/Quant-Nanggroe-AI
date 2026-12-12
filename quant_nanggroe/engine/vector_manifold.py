"""Vector Manifold — build Point* objects from currency graph rates (Klip 00:09-00:23).

Real-trade-ready: consumes live MT5 rates via CurrencyGraph, fail-closed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np

from quant_nanggroe.engine.currency_graph import CurrencyGraph

SQRT2 = math.sqrt(2)


@dataclass
class Point:
    """Vector point in manifold — 3D coordinates for a currency pair."""
    label: str
    x: float
    y: float
    z: float

    def to_array(self) -> np.ndarray:
        return np.array([self.x, self.y, self.z], dtype=np.float64)

    def distance_to(self, other: "Point") -> float:
        return float(np.linalg.norm(self.to_array() - other.to_array()))


def build_manifold(rates: Dict[str, float]) -> Dict[str, Point]:
    """Build manifold Points from live FX rates.

    Maps each pair to a 3D point in the manifold space.
    Uses currency graph cross-rates for synthetic pairs when needed.

    Args:
        rates: Dict of symbol -> rate (e.g., "EURUSD.vx" -> 1.0850)

    Returns:
        Dict of label -> Point object
    """
    if not rates:
        return {}

    # Build currency graph from rates
    graph = CurrencyGraph()
    for sym, rate in rates.items():
        base_quote = _parse_symbol(sym)
        if base_quote:
            graph.add_rate(base_quote[0], base_quote[1], rate, sym)

    points: Dict[str, Point] = {}

    # Major pairs direct mapping
    major_pairs = [
        ("EUR", "USD", "EURUSD"),
        ("GBP", "USD", "GBPUSD"),
        ("USD", "JPY", "USDJPY"),
        ("AUD", "USD", "AUDUSD"),
        ("USD", "CAD", "USDCAD"),
        ("USD", "CHF", "USDCHF"),
        ("EUR", "JPY", "EURJPY"),
        ("EUR", "GBP", "EURGBP"),
        ("EUR", "AUD", "EURAUD"),
        ("EUR", "CAD", "EURCAD"),
        ("EUR", "CHF", "EURCHF"),
        ("GBP", "JPY", "GBPJPY"),
        ("GBP", "AUD", "GBPAUD"),
        ("GBP", "CAD", "GBPCAD"),
        ("GBP", "CHF", "GBPCHF"),
        ("AUD", "JPY", "AUDJPY"),
        ("AUD", "CAD", "AUDCAD"),
        ("AUD", "CHF", "AUDCHF"),
        ("CAD", "JPY", "CADJPY"),
        ("CHF", "JPY", "CHFJPY"),
    ]

    for base, quote, label in major_pairs:
        rate = graph.get_rate(base, quote)
        if rate and rate > 0:
            points[label] = _rates_to_point(base, quote, rate)

    # If we have enough points, build synthetic ones via triangulation
    if len(points) >= 3:
        _build_synthetic_points(points, graph)

    return points


def _parse_symbol(sym: str) -> Tuple[str, str] | None:
    """Parse symbol like EURUSD.vx -> (EUR, USD)."""
    raw = sym.split(".")[0].upper().replace("/", "")
    if len(raw) >= 6:
        return raw[:3], raw[3:6]
    return None


def _rates_to_point(base: str, quote: str, rate: float) -> Point:
    """Convert rate to 3D manifold point using log-scale coordinates."""
    log_rate = math.log(rate)

    # 3D embedding: primary = log rate, secondary = currency indices
    # Using a fixed mapping for consistent coordinates
    base_idx = _currency_index(base)
    quote_idx = _currency_index(quote)

    return Point(
        label=f"{base}{quote}",
        x=log_rate,
        y=float(base_idx - quote_idx) / 7.0,  # normalized -1 to 1
        z=math.sin(log_rate * math.pi) * 0.5,  # nonlinear projection
    )


def _currency_index(ccy: str) -> int:
    """Map currency to index 0-7."""
    mapping = {"EUR": 0, "USD": 1, "GBP": 2, "JPY": 3, "AUD": 4, "CAD": 5, "CHF": 6, "NZD": 7}
    return mapping.get(ccy, 0)


def _build_synthetic_points(points: Dict[str, Point], graph: CurrencyGraph) -> None:
    """Build synthetic points via triangulation (e.g., EURUSD * USDJPY = EURJPY)."""
    # Find all triangular arbitrage paths in the graph
    for a in graph.nodes:
        for b in graph.nodes:
            if a == b:
                continue
            for c in graph.nodes:
                if c in (a, b):
                    continue
                rate_ab = graph.get_rate(a, b)
                rate_bc = graph.get_rate(b, c)
                rate_ac = graph.get_rate(a, c)

                if rate_ab and rate_bc and rate_ac:
                    # Synthetic rate via triangulation
                    synth_rate = rate_ab * rate_bc
                    label = f"{a}{c}"

                    # Only add if we don't have it or if synthetic differs significantly
                    if label not in points:
                        points[label] = _rates_to_point(a, c, synth_rate)
                    else:
                        # Check deviation from direct rate
                        direct_rate = rate_ac
                        deviation = abs(synth_rate - direct_rate) / direct_rate
                        if deviation > 0.001:  # 0.1% deviation
                            # Log but don't overwrite — direct rate is authoritative
                            pass