"""
Tests for D6: camelCase/snake_case coercion and HashableDict/DictBase.
"""

import pytest

from quant_nanggroe.utils.case_dict import (
    CoercibleDict,
    DictBase,
    HashableDict,
    camel_to_snake,
    coerce_keys_to_camel_case,
    coerce_keys_to_snake_case,
    snake_to_camel,
)


class TestCaseConversion:
    """Test camelCase <-> snake_case round-trip invariants."""

    def test_snake_to_camel_basic(self):
        assert snake_to_camel("snake_case") == "snakeCase"
        assert snake_to_camel("hello_world") == "helloWorld"
        assert snake_to_camel("a_b_c") == "aBC"

    def test_camel_to_snake_basic(self):
        assert camel_to_snake("camelCase") == "camel_case"
        assert camel_to_snake("helloWorld") == "hello_world"
        assert camel_to_snake("aBC") == "a_b_c"

    def test_round_trip_snake_to_camel_to_snake(self):
        """Invariant: snake_case -> camelCase -> snake_case round-trips exactly."""
        original = "snake_case_example"
        camel = snake_to_camel(original)
        back = camel_to_snake(camel)
        assert back == original

    def test_round_trip_camel_to_snake_to_camel(self):
        """Invariant: camelCase -> snake_case -> camelCase round-trips exactly."""
        original = "camelCaseExample"
        snake = camel_to_snake(original)
        back = snake_to_camel(snake)
        assert back == original

    def test_consecutive_capitals(self):
        """Handle consecutive capitals correctly."""
        assert camel_to_snake("XMLHttpRequest") == "xml_http_request"
        assert snake_to_camel("xml_http_request") == "xmlHttpRequest"

    def test_empty_string(self):
        assert snake_to_camel("") == ""
        assert camel_to_snake("") == ""

    def test_no_underscores(self):
        assert snake_to_camel("nocase") == "nocase"
        assert camel_to_snake("nocase") == "nocase"


class TestDictCoercion:
    """Test recursive key coercion."""

    def test_coerce_flat_dict(self):
        d = {"camelCase": 1, "anotherKey": 2}
        result = coerce_keys_to_snake_case(d)
        assert result == {"camel_case": 1, "another_key": 2}

    def test_coerce_nested_dict(self):
        d = {"outerKey": {"innerKey": 1}}
        result = coerce_keys_to_snake_case(d)
        assert result == {"outer_key": {"inner_key": 1}}

    def test_coerce_list_of_dicts(self):
        d = {"items": [{"itemKey": 1}, {"itemKey": 2}]}
        result = coerce_keys_to_snake_case(d)
        assert result == {"items": [{"item_key": 1}, {"item_key": 2}]}

    def test_coerce_to_camel(self):
        d = {"snake_case": 1, "nested_dict": {"inner_key": 2}}
        result = coerce_keys_to_camel_case(d)
        assert result == {"snakeCase": 1, "nestedDict": {"innerKey": 2}}

    def test_round_trip_dict_coercion(self):
        """Full dict round-trip: snake -> camel -> snake."""
        original = {"outer_key": {"inner_key": 1}, "items": [{"item_value": 2}]}
        camel = coerce_keys_to_camel_case(original)
        back = coerce_keys_to_snake_case(camel)
        assert back == original


class TestDictBase:
    """Test DictBase hashable behavior."""

    def test_hashable_by_content(self):
        """Invariant: two equal-by-content instances hash equal."""
        a = DictBase({"a": 1, "b": 2})
        b = DictBase({"b": 2, "a": 1})  # different insertion order
        assert a == b
        assert hash(a) == hash(b)

    def test_hashable_in_set(self):
        """Can be used in sets."""
        a = DictBase({"x": 1})
        b = DictBase({"x": 1})
        s = {a, b}
        assert len(s) == 1

    def test_hashable_as_dict_key(self):
        """Can be used as dict key."""
        a = DictBase({"k": 1})
        d = {a: "value"}
        assert d[DictBase({"k": 1})] == "value"

    def test_mutation_invalidates_hash(self):
        """Mutating the dict invalidates cached hash."""
        a = DictBase({"a": 1})
        h1 = hash(a)
        a["b"] = 2
        h2 = hash(a)
        assert h1 != h2

    def test_deletion_invalidates_hash(self):
        a = DictBase({"a": 1, "b": 2})
        h1 = hash(a)
        del a["b"]
        h2 = hash(a)
        assert h1 != h2

    def test_clear_invalidates_hash(self):
        a = DictBase({"a": 1})
        h1 = hash(a)
        a.clear()
        h2 = hash(a)
        assert h1 != h2


class TestHashableDict:
    """Test HashableDict (alias for DictBase with explicit naming)."""

    def test_hashable_dict_works(self):
        a = HashableDict({"a": 1})
        b = HashableDict({"a": 1})
        assert hash(a) == hash(b)
        assert a == b


class TestCoercibleDict:
    """Test CoercibleDict case-insensitive access."""

    def test_access_by_camel_case(self):
        d = CoercibleDict({"snake_case": 1})
        assert d["snakeCase"] == 1

    def test_access_by_snake_case(self):
        d = CoercibleDict({"snake_case": 1})
        assert d["snake_case"] == 1

    def test_set_by_camel_case(self):
        d = CoercibleDict()
        d["camelCase"] = 1
        assert d["camel_case"] == 1

    def test_contains_both_cases(self):
        d = CoercibleDict({"snake_case": 1})
        assert "snakeCase" in d
        assert "snake_case" in d

    def test_get_method(self):
        d = CoercibleDict({"snake_case": 1})
        assert d.get("snakeCase") == 1
        assert d.get("missing", "default") == "default"

    def test_as_camel_case(self):
        d = CoercibleDict({"snake_case": {"inner_key": 1}})
        camel = d.as_camel_case()
        assert camel == {"snakeCase": {"innerKey": 1}}

    def test_as_snake_case(self):
        d = CoercibleDict({"snake_case": 1})
        snake = d.as_snake_case()
        assert snake == {"snake_case": 1}

    def test_update(self):
        d = CoercibleDict()
        d.update({"camelCase": 1})
        assert d["camel_case"] == 1


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_round_trip_fails_if_snake_to_camel_broken(self):
        """If snake_to_camel is broken, round-trip fails."""
        # This test would fail if we deliberately break the implementation
        # by not handling consecutive capitals correctly
        original = "xml_http_request"
        camel = snake_to_camel(original)
        back = camel_to_snake(camel)
        assert back == original, "Round-trip broken"

    def test_hashable_fails_if_mutation_not_tracked(self):
        """If __setitem__ doesn't invalidate hash, hash equality breaks."""
        # This would fail if we removed the self._hash = None line
        a = DictBase({"a": 1})
        h1 = hash(a)
        a["b"] = 2
        h2 = hash(a)
        assert h1 != h2, "Hash not invalidated on mutation"