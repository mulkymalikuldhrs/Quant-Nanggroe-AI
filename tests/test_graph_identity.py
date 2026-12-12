"""Negative controls for graph edge identity.

Parallel edges with different meaning must survive; only exact semantic
duplicates may be removed. This pins the distinction that made the graph gate
report 1,777 false duplicate edges on a graph with zero exact duplicates.
"""
from __future__ import annotations

from scripts.graph_identity import dedupe_links, duplicate_edge_count


def _edge(**overrides):
    edge = {
        "source": "a",
        "target": "b",
        "relation": "imports_from",
        "source_file": "pkg/a.py",
        "source_location": "L1",
        "weight": 1.0,
    }
    edge.update(overrides)
    return edge


def test_exact_duplicate_is_counted_and_removed():
    links = [_edge(), _edge()]
    assert duplicate_edge_count(links) == 1
    assert dedupe_links(links) == [links[0]]


def test_parallel_edges_with_distinct_relation_are_preserved():
    links = [_edge(relation="imports_from"), _edge(relation="re_exports")]
    assert duplicate_edge_count(links) == 0
    assert dedupe_links(links) == links


def test_parallel_edges_with_distinct_source_location_are_preserved():
    links = [_edge(source_location="L1"), _edge(source_location="L4")]
    assert duplicate_edge_count(links) == 0
    assert dedupe_links(links) == links


def test_source_file_separator_does_not_create_a_distinct_edge():
    links = [_edge(source_file="pkg/a.py"), _edge(source_file="pkg\\a.py")]
    assert duplicate_edge_count(links) == 1
    assert len(dedupe_links(links)) == 1
