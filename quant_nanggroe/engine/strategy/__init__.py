"""Walk-forward strategy registry package.

This package contains one concern: the walk-forward metadata registry
(``WalkForwardRegistry`` and its result/metadata types). It is not a strategy
implementation tree; every strategy class lives in
``quant_nanggroe.engine.strategies``.

The historical ``engine.strategy.strategies`` re-export shim was removed:
runtime importers were repointed to ``quant_nanggroe.engine.strategies`` and
operational scripts to the same package, so no compatibility layer remains.
"""
