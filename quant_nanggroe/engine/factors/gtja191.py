"""GTJA191 — modular split aggregator. Originals archived to archive/gtja191_original.py.

Each ``gtja191_partN`` defines a slice of the zoo as ``__alpha_meta_<stem>``
plus ``def compute_<stem>(panel)``.

The accessor lives HERE, in the aggregator, rather than in a part module,
because two independent mechanisms otherwise produce SILENT zero registration:

1. A function defined in ``gtja191_part1`` resolves free names in *part1's*
   ``__globals__``. The parts are separate modules, so a tuple naming a meta
   defined in a sibling part raises ``NameError`` at call time even though the
   name is present and healthy in the aggregator namespace.
2. ``from module import *`` does not re-export names beginning with an
   underscore, so every ``__alpha_meta_*`` is dropped by the star-imports. Only
   the module where a function was *defined* can see its own metas.

Building the list from the aggregator's merged namespace is the only placement
where every part's metas and compute functions are visible together.

``FactorRegistry._register_function_factors`` (registry.py:282-342) calls this
and requires ``(meta_dict, compute_fn)`` pairs.
"""

from __future__ import annotations

from . import gtja191_part1 as _p1
from . import gtja191_part2 as _p2
from . import gtja191_part3 as _p3
from . import gtja191_part4 as _p4
from . import gtja191_part5 as _p5

_PARTS = (_p1, _p2, _p3, _p4, _p5)


def get_all_gtja191_factors() -> list:
    """Return ``(meta_dict, compute_fn)`` pairs for every GTJA191 factor.

    A stem is skipped only when either half is genuinely absent: a meta with no
    compute function is not registerable, and registering it would hand the
    pipeline a handle that raises on compute.
    """
    pairs = []
    seen: set[str] = set()
    for part in _PARTS:
        for name, meta in vars(part).items():
            if not name.startswith("__alpha_meta_") or name in seen:
                continue
            stem = name[len("__alpha_meta_") :]
            compute = getattr(part, f"compute_{stem}", None)
            if compute is None:
                for other in _PARTS:
                    compute = getattr(other, f"compute_{stem}", None)
                    if compute is not None:
                        break
            if compute is None or not isinstance(meta, dict):
                continue
            seen.add(name)
            pairs.append((meta, compute))
    return pairs

from .gtja191_part1 import *  # noqa: F401,F403
from .gtja191_part2 import *  # noqa: F401,F403
from .gtja191_part3 import *  # noqa: F401,F403
from .gtja191_part4 import *  # noqa: F401,F403
from .gtja191_part5 import *  # noqa: F401,F403
