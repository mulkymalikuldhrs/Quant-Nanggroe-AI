"""Stable identity for graph edges.

``graphify`` emits one edge per extracted relation, so the same endpoint pair
can legitimately appear more than once when the relation or source location
differs (for example ``imports_from`` and ``re_exports`` on the same TS line).
A duplicate edge is an edge with the same identity in every semantic field, not
merely the same endpoint pair.

Used by ``scripts/graph_gate.py`` (reject exact duplicates) and
``scripts/graph_filter.py`` (drop exact duplicates while preserving parallel
edges that carry distinct meaning).
"""
from __future__ import annotations

from typing import Any, Iterable


def edge_key(link: dict[str, Any]) -> tuple[Any, ...]:
    """Return the semantic identity of one edge.

    ``source_file`` is normalised so a Windows and a POSIX spelling of the same
    path cannot masquerade as two distinct edges.
    """
    source_file = str(link.get("source_file") or "").replace("\\", "/")
    return (
        link.get("source"),
        link.get("target"),
        link.get("relation"),
        source_file,
        link.get("source_location"),
    )


def duplicate_edge_count(links: Iterable[dict[str, Any]]) -> int:
    """Count edges beyond the first for each repeated semantic identity."""
    seen: set[tuple[Any, ...]] = set()
    duplicates = 0
    for link in links:
        key = edge_key(link)
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)
    return duplicates


def dedupe_links(links: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first edge for each semantic identity, preserving order."""
    seen: set[tuple[Any, ...]] = set()
    kept: list[dict[str, Any]] = []
    for link in links:
        key = edge_key(link)
        if key in seen:
            continue
        seen.add(key)
        kept.append(link)
    return kept
