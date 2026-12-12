"""Legacy providers — DEPRECATED. Use quant_nanggroe.data.providers instead."""

# Removed: coingecko_provider, crypto_provider, finnhub_provider, macro_provider
# (replaced by async versions in data/providers/ with DataProvider ABC).
#
# CORRECTION (2026-09-28 import sweep): this docstring previously claimed
# "Remaining files kept for scripts/setup_warp.sh compatibility: proxy.py,
# warp". That was FALSE - neither file exists on disk. The bare
# `from . import proxy, warp` at the bottom raised ModuleNotFoundError, which
# made the ENTIRE quant_nanggroe.providers package unimportable and accounted
# for 5 of the 15 remaining import-sweep failures.
#
# lse_provider.py is present but has a self-referential import and an optional
# dependency, so it is imported defensively.
#
# These are legacy shells. Anything that actually needs data access must use
# quant_nanggroe.data.providers, which implements the DataProvider ABC.

try:
    from . import lse_provider
    __all__ = ['lse_provider']
except ImportError:  # optional, self-referential
    __all__ = []

# proxy and warp are referenced by scripts/setup_warp.sh but are not present in
# this tree. Probe for them instead of importing blindly, so a missing legacy
# shell degrades the __all__ list rather than breaking the whole package.
import os as _os  # noqa: E402

for _name in ('proxy', 'warp'):
    _path = _os.path.join(_os.path.dirname(__file__), f"{_name}.py")
    if not _os.path.exists(_path):
        continue
    try:
        globals()[_name] = __import__(f"{__name__}.{_name}", fromlist=[_name])
        __all__.append(_name)
    except ImportError:
        pass
