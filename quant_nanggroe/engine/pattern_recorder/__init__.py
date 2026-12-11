# Package init
#
# THIS PACKAGE IS AN EMPTY SHELL.
#
# This __init__.py previously declared `__all__ = ['matrix_profile']` and did
# `from . import matrix_profile`, but matrix_profile.py has never existed in
# this tree (verified 2026-09-28: the directory contains only this file and
# __pycache__). That made the package permanently unimportable.
#
# Its only consumer was a lazy import inside `_pipeline_execute` in
# quant_nanggroe/hedge_fund/portfolio/main.py. That call site has now been
# removed (2026-10-01): it could never run, and the `result["patterns"]` it
# wrote had no reader anywhere in the tree. Matrix profile detection remains
# unimplemented; it was never a regression or a deletion, the code was never
# there.
#
# This package is retained as an empty shell rather than deleted so the
# unimplemented feature stays visible instead of vanishing from the tree.
__all__ = []
