"""Archive strategy copies — research artifacts, never live defaults.

Loaded only when the parent package sees ``QNA_ALLOW_ARCHIVE=1``; live
``create_strategy`` rejects ``archive_`` names and archive-module classes.
Many files are placeholder momentum shells (see the 2026-12-08 audit, A-03):
their strategy name does not establish that the named indicator is computed.
"""
# ponytail: expose archive strategies to AutoRegistry
# Auto-import all archive modules so @StrategyRegistry.register decorators fire.
import importlib
import logging
import pkgutil

log = logging.getLogger('archive_init')
_pkg_path = __path__[0]
for mod in sorted(pkgutil.iter_modules([_pkg_path])):
    name = mod.name
    if name.startswith('_'):
        continue
    try:
        importlib.import_module(f'quant_nanggroe.engine.strategies.archive.{name}')
    except Exception as e:
        log.debug('Archive import %s failed: %s', name, e)
