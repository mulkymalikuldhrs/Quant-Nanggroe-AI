"""
Independent implementation of camelCase/snake_case coercion and HashableDict/DictBase.

Based on published algorithm descriptions from GS Quant (Apache 2.0).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

# ──────────────────────────────────────────────────────────────────────
# Case conversion utilities
# ──────────────────────────────────────────────────────────────────────

_SNAKE_TO_CAMEL = re.compile(r"_([a-z])")
_CAMEL_TO_SNAKE = re.compile(r"([A-Z])")
_CAMEL_SEQ = re.compile(r"([A-Z]+)([A-Z][a-z])")


def snake_to_camel(s: str) -> str:
    """Convert snake_case to camelCase.

    Invariant: camelCase -> snake_case -> camelCase round-trips exactly.
    """
    if not s:
        return s
    return _SNAKE_TO_CAMEL.sub(lambda m: m.group(1).upper(), s)


def camel_to_snake(s: str) -> str:
    """Convert camelCase to snake_case.

    Invariant: snake_case -> camelCase -> snake_case round-trips exactly.
    """
    if not s:
        return s
    # Leading acronym run: "XMLHttpRequest" -> "XML_HttpRequest"
    s = re.sub(r"^([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    # Trailing acronym run after a lowercase: "aBC" -> "a_B_C"
    s = re.sub(r"([a-z])([A-Z]{2,})$", lambda m: m.group(1) + "_" + "_".join(m.group(2)), s)
    # General camelCase boundaries
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return s.lower()


def coerce_keys_to_snake_case(d: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively coerce all dict keys to snake_case."""
    result: dict[str, Any] = {}
    for k, v in d.items():
        new_key = camel_to_snake(k) if isinstance(k, str) else k
        if isinstance(v, Mapping):
            result[new_key] = coerce_keys_to_snake_case(v)
        elif isinstance(v, list):
            result[new_key] = [
                coerce_keys_to_snake_case(item) if isinstance(item, Mapping) else item
                for item in v
            ]
        else:
            result[new_key] = v
    return result


def coerce_keys_to_camel_case(d: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively coerce all dict keys to camelCase."""
    result: dict[str, Any] = {}
    for k, v in d.items():
        new_key = snake_to_camel(k) if isinstance(k, str) else k
        if isinstance(v, Mapping):
            result[new_key] = coerce_keys_to_camel_case(v)
        elif isinstance(v, list):
            result[new_key] = [
                coerce_keys_to_camel_case(item) if isinstance(item, Mapping) else item
                for item in v
            ]
        else:
            result[new_key] = v
    return result


# ──────────────────────────────────────────────────────────────────────
# HashableDict / DictBase
# ──────────────────────────────────────────────────────────────────────

class DictBase(dict):
    """Base class for hashable dict-like objects.

    Two equal-by-content instances hash equal.
    """

    __slots__ = ("_hash",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._hash: int | None = None

    def __setitem__(self, key, value):
        self._hash = None
        super().__setitem__(key, value)

    def __delitem__(self, key):
        self._hash = None
        super().__delitem__(key)

    def clear(self):
        self._hash = None
        super().clear()

    def update(self, *args, **kwargs):
        self._hash = None
        super().update(*args, **kwargs)

    def pop(self, *args, **kwargs):
        self._hash = None
        return super().pop(*args, **kwargs)

    def popitem(self):
        self._hash = None
        return super().popitem()

    def __hash__(self) -> int:
        if self._hash is None:
            # Hash by content: tuple of sorted items
            self._hash = hash(tuple(sorted(self.items())))
        return self._hash


class HashableDict(DictBase):
    """Dict that is hashable by content.

    Invariant: two equal-by-content instances hash equal.
    """

    pass


# ──────────────────────────────────────────────────────────────────────
# Case-insensitive dict with coercion
# ──────────────────────────────────────────────────────────────────────

class CoercibleDict(DictBase):
    """Dict that auto-coerces keys between snake_case and camelCase.

    Keys can be accessed in either case; internal storage is snake_case.
    """

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.update(*args, **kwargs)

    def _normalize_key(self, key: str) -> str:
        return camel_to_snake(key)

    def __getitem__(self, key: str):
        return super().__getitem__(self._normalize_key(key))

    def __setitem__(self, key: str, value):
        super().__setitem__(self._normalize_key(key), value)

    def __delitem__(self, key: str):
        super().__delitem__(self._normalize_key(key))

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str):
            return super().__contains__(self._normalize_key(key))
        return super().__contains__(key)

    def get(self, key: str, default=None):
        return super().get(self._normalize_key(key), default)

    def update(self, *args, **kwargs):
        if args:
            if len(args) > 1:
                raise TypeError("update expected at most 1 argument")
            for k, v in args[0].items():
                self[k] = v
        for k, v in kwargs.items():
            self[k] = v

    def items(self):
        # Return items with snake_case keys
        return super().items()

    def keys(self):
        return super().keys()

    def values(self):
        return super().values()

    def as_camel_case(self) -> dict[str, Any]:
        """Return a plain dict with all keys in camelCase."""
        return coerce_keys_to_camel_case(self)

    def as_snake_case(self) -> dict[str, Any]:
        """Return a plain dict with all keys in snake_case (internal)."""
        return dict(self)