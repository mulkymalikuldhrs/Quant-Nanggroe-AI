"""
Independent implementation of point-in-time (PIT) financial data access.

Based on published algorithm descriptions from qlib (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass(order=True)
class PITRecord(Generic[T]):
    """A point-in-time record with the value and the date it became known.

    Invariant: a restatement dated after the query date is invisible to that query.
    """
    as_of_date: date  # The date this value was knowable (publication/release date)
    value: T = field(compare=False)
    revision_date: date | None = field(default=None, compare=False)  # When this revision was made


class PITStore(Generic[T]):
    """Point-in-time store for financial data.

    Stores values with their as_of_date (when they became knowable).
    Lookup returns the value knowable as of a query date, never a later revision.
    """

    def __init__(self):
        self._records: list[PITRecord[T]] = []

    def add(self, as_of_date: date, value: T, revision_date: date | None = None) -> None:
        """Add a record with its as-of date.

        Args:
            as_of_date: The date this value was knowable (publication date)
            value: The value
            revision_date: Optional revision date (when this was revised/restated)
        """
        record = PITRecord(as_of_date=as_of_date, value=value, revision_date=revision_date)
        # Insert maintaining sorted order by as_of_date
        bisect.insort(self._records, record)

    def get_as_of(self, query_date: date) -> T | None:
        """Get the value knowable as of query_date.

        Invariant: a restatement dated after the query date is invisible to that query.
        Only records with as_of_date <= query_date AND revision_date <= query_date (if provided) are considered.
        Among those, the latest as_of_date wins. For ties on as_of_date, the earliest revision_date wins.

        Args:
            query_date: The date to query for

        Returns:
            The value knowable as of query_date, or None if no data available
        """
        # Filter records where as_of_date <= query_date AND revision_date <= query_date (if provided)
        eligible = [
            r for r in self._records
            if r.as_of_date <= query_date and (r.revision_date is None or r.revision_date <= query_date)
        ]
        if not eligible:
            return None
        # Among eligible records, pick the one with latest as_of_date.
        # For ties on as_of_date, pick the earliest revision_date (first published revision).
        eligible.sort(key=lambda r: (r.as_of_date, r.revision_date or date.min))
        return eligible[-1].value

    def get_latest(self) -> T | None:
        """Get the most recent value (latest as_of_date)."""
        if not self._records:
            return None
        return self._records[-1].value

    def get_history_up_to(self, query_date: date) -> list[PITRecord[T]]:
        """Get all records knowable as of query_date."""
        idx = bisect.bisect_right(self._records, PITRecord(as_of_date=query_date, value=None))
        return self._records[:idx]

    def __len__(self) -> int:
        return len(self._records)

    def __bool__(self) -> bool:
        return bool(self._records)


class MultiPITStore:
    """Multiple PIT stores keyed by symbol/identifier."""

    def __init__(self):
        self._stores: dict[str, PITStore[Any]] = {}

    def _get_store(self, key: str) -> PITStore[Any]:
        if key not in self._stores:
            self._stores[key] = PITStore()
        return self._stores[key]

    def add(self, key: str, as_of_date: date, value: Any, revision_date: date | None = None) -> None:
        """Add a record for a key."""
        self._get_store(key).add(as_of_date, value, revision_date)

    def get_as_of(self, key: str, query_date: date) -> Any | None:
        """Get value for key as of query_date."""
        if key not in self._stores:
            return None
        return self._stores[key].get_as_of(query_date)

    def get_latest(self, key: str) -> Any | None:
        if key not in self._stores:
            return None
        return self._stores[key].get_latest()

    def get_store(self, key: str) -> PITStore[Any] | None:
        """Get the underlying store for a key."""
        return self._stores.get(key)

    def keys(self):
        return self._stores.keys()


# ──────────────────────────────────────────────────────────────────────
# Financial statement PIT access (income statement, balance sheet, cash flow)
# ──────────────────────────────────────────────────────────────────────

@dataclass
class FinancialStatement:
    """A single financial statement (income, balance sheet, cash flow)."""
    period_end: date
    fiscal_year: int
    fiscal_quarter: int
    line_items: dict[str, float]  # e.g., {"revenue": 1000000, "net_income": 100000}
    filing_date: date  # When this was filed (as_of_date for PIT)


class FinancialsPITStore:
    """Point-in-time access to financial statements.

    Ensures no look-ahead bias: only statements filed on or before the query date
    are visible. Restatements filed after the query date are invisible.
    """

    def __init__(self):
        # Key: (symbol, statement_type, period_end) -> list of filings sorted by filing_date
        self._filings: dict[tuple[str, str, date], list[FinancialStatement]] = {}

    def add_statement(self, statement: FinancialStatement, symbol: str, statement_type: str) -> None:
        """Add a financial statement filing.

        Args:
            statement: The financial statement
            symbol: Stock symbol
            statement_type: "income", "balance_sheet", or "cash_flow"
        """
        key = (symbol, statement_type, statement.period_end)
        if key not in self._filings:
            self._filings[key] = []
        # Insert maintaining order by filing_date
        bisect.insort(
            self._filings[key],
            statement,
            key=lambda s: s.filing_date
        )

    def get_as_of(
        self,
        symbol: str,
        statement_type: str,
        period_end: date,
        query_date: date
    ) -> FinancialStatement | None:
        """Get the statement knowable as of query_date.

        Invariant: a restatement filed after query_date is invisible.
        Returns the latest filing with filing_date <= query_date.
        """
        key = (symbol, statement_type, period_end)
        if key not in self._filings:
            return None

        filings = self._filings[key]
        # Find rightmost with filing_date <= query_date
        idx = bisect.bisect_right(filings, query_date, key=lambda s: s.filing_date)
        if idx == 0:
            return None
        return filings[idx - 1]

    def get_latest_filing(self, symbol: str, statement_type: str, period_end: date) -> FinancialStatement | None:
        """Get the most recent filing (ignoring query date)."""
        key = (symbol, statement_type, period_end)
        if key not in self._filings:
            return None
        return self._filings[key][-1]

    def get_line_item_as_of(
        self,
        symbol: str,
        statement_type: str,
        period_end: date,
        line_item: str,
        query_date: date
    ) -> float | None:
        """Get a specific line item value as of query_date."""
        stmt = self.get_as_of(symbol, statement_type, period_end, query_date)
        if stmt is None:
            return None
        return stmt.line_items.get(line_item)