"""ML analytics: labeling, meta-labeling, cross-sectional ranking, sparse alpha.

Pure functions and frozen dataclasses. No strategy classes, no registry
participation, no side effects at import time.

Import policy
-------------
``numpy``, ``pandas``, ``scipy`` and ``scikit-learn`` are hard requirements and
are imported at module level — they are declared in the project's dependencies,
so a missing one means a broken install, and failing at import is the honest
signal. A package that is genuinely optional and NOT installed is imported
inside the function that needs it, so one absent package costs exactly one call
rather than the whole ``mlanalytics`` namespace. Nothing is ever wrapped in a
``try``/``except ImportError: pass`` that leaves an undefined name behind, and
no function ever substitutes a fabricated number for a missing computation.

Look-ahead safety
-----------------
Nothing in this package reads a price series on its own; reference statistics and
forward windows are always explicit arguments. The labeling functions are the one
exception by design — their labels ARE future outcomes — and their docstrings
state precisely which timestamps each one reads and when the label becomes
knowable.
"""

from __future__ import annotations

from .cross_sectional import (
    DEFAULT_RIDGE,
    DEFAULT_SIGMA,
    MahalanobisResult,
    lambda_rank_objective,
    listnet_ranking_loss,
    mahalanobis_distance,
    pca_distance,
)
from .labeling import (
    HORIZON_BARRIER,
    LOSS_BARRIER,
    PROFIT_BARRIER,
    SIDE_LONG,
    SIDE_SHORT,
    BarrierEvent,
    DegeneratePriceData,
    get_events,
    triple_barrier_events,
)
from .meta_labeling import (
    META_REJECT_THRESHOLD,
    MetaModel,
    fit_meta_model,
    meta_position_size,
)
from .sparse_alpha import (
    DEFAULT_L1_RATIO,
    ElasticNetAlpha,
    fit_elasticnet_alpha,
    fit_sparse_var,
)

__all__ = [
    # labeling
    "BarrierEvent",
    "DegeneratePriceData",
    "HORIZON_BARRIER",
    "LOSS_BARRIER",
    "PROFIT_BARRIER",
    "SIDE_LONG",
    "SIDE_SHORT",
    "get_events",
    "triple_barrier_events",
    # meta_labeling
    "META_REJECT_THRESHOLD",
    "MetaModel",
    "fit_meta_model",
    "meta_position_size",
    # cross_sectional
    "DEFAULT_RIDGE",
    "DEFAULT_SIGMA",
    "MahalanobisResult",
    "lambda_rank_objective",
    "listnet_ranking_loss",
    "mahalanobis_distance",
    "pca_distance",
    # sparse_alpha
    "DEFAULT_L1_RATIO",
    "ElasticNetAlpha",
    "fit_elasticnet_alpha",
    "fit_sparse_var",
]