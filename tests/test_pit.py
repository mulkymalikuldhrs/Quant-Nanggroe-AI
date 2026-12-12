"""
Tests for D8: Point-in-time financial access.
"""

from datetime import date

import pytest

from quant_nanggroe.engine.pit import FinancialsPITStore, FinancialStatement, MultiPITStore, PITStore


class TestPITStore:
    """Test PITStore invariants."""

    def test_basic_add_and_get(self):
        store = PITStore[str]()
        store.add(date(2024, 1, 1), "value1")
        store.add(date(2024, 2, 1), "value2")

        assert store.get_as_of(date(2024, 1, 15)) == "value1"
        assert store.get_as_of(date(2024, 2, 15)) == "value2"

    def test_get_before_first_record(self):
        store = PITStore[str]()
        store.add(date(2024, 2, 1), "value1")
        assert store.get_as_of(date(2024, 1, 1)) is None

    def test_get_latest(self):
        store = PITStore[str]()
        store.add(date(2024, 1, 1), "value1")
        store.add(date(2024, 2, 1), "value2")
        assert store.get_latest() == "value2"

    def test_restatement_after_query_date_invisible(self):
        """Invariant: a restatement dated after the query date is invisible to that query."""
        store = PITStore[str]()
        # Original filing
        store.add(date(2024, 1, 15), "original", revision_date=date(2024, 1, 15))
        # Restatement filed later
        store.add(date(2024, 1, 15), "restated", revision_date=date(2024, 2, 15))

        # Query before restatement filing date
        assert store.get_as_of(date(2024, 1, 31)) == "original"
        # Query after restatement filing date
        assert store.get_as_of(date(2024, 2, 28)) == "restated"

    def test_multiple_revisions_same_as_of_date(self):
        """Multiple revisions for the same as_of_date: latest revision wins for queries after it."""
        store = PITStore[str]()
        store.add(date(2024, 1, 1), "v1", revision_date=date(2024, 1, 1))
        store.add(date(2024, 1, 1), "v2", revision_date=date(2024, 1, 15))
        store.add(date(2024, 1, 1), "v3", revision_date=date(2024, 2, 1))

        assert store.get_as_of(date(2024, 1, 10)) == "v1"
        assert store.get_as_of(date(2024, 1, 20)) == "v2"
        assert store.get_as_of(date(2024, 2, 10)) == "v3"

    def test_get_history_up_to(self):
        store = PITStore[str]()
        store.add(date(2024, 1, 1), "v1")
        store.add(date(2024, 2, 1), "v2")
        store.add(date(2024, 3, 1), "v3")

        history = store.get_history_up_to(date(2024, 2, 15))
        assert len(history) == 2
        assert history[0].value == "v1"
        assert history[1].value == "v2"


class TestMultiPITStore:
    """Test MultiPITStore."""

    def test_multi_key_storage(self):
        store = MultiPITStore()
        store.add("AAPL", date(2024, 1, 1), 100)
        store.add("GOOGL", date(2024, 1, 1), 200)

        assert store.get_as_of("AAPL", date(2024, 1, 15)) == 100
        assert store.get_as_of("GOOGL", date(2024, 1, 15)) == 200
        assert store.get_as_of("MSFT", date(2024, 1, 15)) is None


class TestFinancialsPITStore:
    """Test FinancialsPITStore for financial statements."""

    def test_add_and_get_statement(self):
        store = FinancialsPITStore()
        stmt = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 1000000, "net_income": 100000},
            filing_date=date(2024, 1, 30)
        )
        store.add_statement(stmt, "AAPL", "income")

        result = store.get_as_of("AAPL", "income", date(2023, 12, 31), date(2024, 2, 1))
        assert result is not None
        assert result.line_items["revenue"] == 1000000

    def test_restatement_invisible_before_filing(self):
        """Invariant: restatement filed after query date is invisible."""
        store = FinancialsPITStore()

        # Original filing
        original = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 1000000, "net_income": 100000},
            filing_date=date(2024, 1, 30)
        )
        store.add_statement(original, "AAPL", "income")

        # Restatement filed later
        restated = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 950000, "net_income": 90000},  # Restated values
            filing_date=date(2024, 3, 15)
        )
        store.add_statement(restated, "AAPL", "income")

        # Query before restatement filing
        result = store.get_as_of("AAPL", "income", date(2023, 12, 31), date(2024, 2, 15))
        assert result is not None
        assert result.line_items["revenue"] == 1000000  # Original value

        # Query after restatement filing
        result = store.get_as_of("AAPL", "income", date(2023, 12, 31), date(2024, 4, 1))
        assert result is not None
        assert result.line_items["revenue"] == 950000  # Restated value

    def test_get_line_item_as_of(self):
        store = FinancialsPITStore()
        stmt = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 1000000, "net_income": 100000},
            filing_date=date(2024, 1, 30)
        )
        store.add_statement(stmt, "AAPL", "income")

        revenue = store.get_line_item_as_of("AAPL", "income", date(2023, 12, 31), "revenue", date(2024, 2, 1))
        assert revenue == 1000000

        missing = store.get_line_item_as_of("AAPL", "income", date(2023, 12, 31), "ebitda", date(2024, 2, 1))
        assert missing is None

    def test_get_latest_filing(self):
        store = FinancialsPITStore()
        original = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 1000000},
            filing_date=date(2024, 1, 30)
        )
        restated = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 950000},
            filing_date=date(2024, 3, 15)
        )
        store.add_statement(original, "AAPL", "income")
        store.add_statement(restated, "AAPL", "income")

        latest = store.get_latest_filing("AAPL", "income", date(2023, 12, 31))
        assert latest is not None
        assert latest.line_items["revenue"] == 950000


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_restatement_invisible_before_filing_date(self):
        """If a restatement is visible before its filing date, this test fails."""
        store = FinancialsPITStore()

        original = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 1000000},
            filing_date=date(2024, 1, 30)
        )
        restated = FinancialStatement(
            period_end=date(2023, 12, 31),
            fiscal_year=2023,
            fiscal_quarter=4,
            line_items={"revenue": 950000},
            filing_date=date(2024, 3, 15)
        )
        store.add_statement(original, "AAPL", "income")
        store.add_statement(restated, "AAPL", "income")

        # Query between original and restatement filing
        result = store.get_as_of("AAPL", "income", date(2023, 12, 31), date(2024, 2, 15))
        assert result is not None
        # This assertion would fail if restatement were visible early
        assert result.line_items["revenue"] == 1000000, (
            "Restatement visible before its filing date - LOOK-AHEAD BIAS!"
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])