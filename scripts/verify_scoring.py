"""Verify the scoring package — imports all scorers from their canonical path.

The eight `quant_nanggroe/engine/*_scorer.py` re-export shims were removed on
2026-12-11; they were three-line forwards to `quant_nanggroe.core.scoring` and
had exactly one consumer (this script). Scorers live in one home:
`quant_nanggroe.core.scoring`.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from quant_nanggroe.core.scoring.bond_scorer import BondScorer
from quant_nanggroe.core.scoring.crypto_scorer import CryptoScorer
from quant_nanggroe.core.scoring.economic_scorer import EconomicScorer
from quant_nanggroe.core.scoring.geo_scorer import GeopoliticalScorer
from quant_nanggroe.core.scoring.macro_scorer import MacroScorer
from quant_nanggroe.core.scoring.positioning_scorer import PositioningScorer
from quant_nanggroe.core.scoring.sentiment_scorer import SentimentScorer
from quant_nanggroe.core.scoring.technical_scorer import TechnicalScorer
from quant_nanggroe.core.scoring.volatility_scorer import VolatilityScorer

scorers = [
    ("bond_scorer", BondScorer),
    ("crypto_scorer", CryptoScorer),
    ("economic_scorer", EconomicScorer),
    ("geo_scorer", GeopoliticalScorer),
    ("macro_scorer", MacroScorer),
    ("positioning_scorer", PositioningScorer),
    ("sentiment_scorer", SentimentScorer),
    ("technical_scorer", TechnicalScorer),
    ("volatility_scorer", VolatilityScorer),
]

for name, cls in scorers:
    # instantiate to ensure class is valid
    try:
        obj = cls()
        assert hasattr(obj, "score")
        assert hasattr(obj, "weight")
        print(f"OK {name}: {cls.__name__}")
    except Exception as exc:
        print(f"FAIL {name}: {exc}")
        raise

print("OK - all 9 scorers importable via quant_nanggroe.core.scoring")
