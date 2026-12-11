"""Shared Qt widgets: metric tiles with the four honesty states."""
from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout

from gui.honesty import LOADING, MISSING, Provenance, empty_message, format_number, is_measured


class MetricTile(QFrame):
    """A numeric tile that cannot show a number it does not have.

    States: loading (skeleton), measured, missing (``—``), empty (cause+action).
    """

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("metricTile")
        self.setProperty("state", "loading")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("tileTitle")
        self.value_label = QLabel(LOADING)
        self.value_label.setObjectName("tileValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.detail_label = QLabel("")
        self.detail_label.setObjectName("tileDetail")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.detail_label)

    def _restyle(self, state: str) -> None:
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_loading(self) -> None:
        self.value_label.setText(LOADING)
        self.detail_label.setText("loading…")
        self._restyle("loading")

    def set_value(self, value: Any, *, provenance: Optional[Provenance] = None,
                  decimals: int = 2, suffix: str = "") -> None:
        if value is None or not is_measured(value):
            self.value_label.setText(MISSING)
            self._restyle("missing")
        else:
            self.value_label.setText(format_number(value, decimals, suffix=suffix))
            self._restyle("measured")
        self.detail_label.setText(provenance.label() if provenance else "")

    def set_text(self, text: Optional[str], *, provenance: Optional[Provenance] = None) -> None:
        self.value_label.setText(text if text else MISSING)
        self._restyle("measured" if text else "missing")
        self.detail_label.setText(provenance.label() if provenance else "")

    def set_empty(self, cause: str, action: str) -> None:
        self.value_label.setText(MISSING)
        self.detail_label.setText(empty_message(cause, action))
        self._restyle("empty")


class Section(QFrame):
    """Titled vertical section with a value column."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("section")
        layout = QVBoxLayout(self)
        self.heading = QLabel(title)
        self.heading.setObjectName("sectionTitle")
        layout.addWidget(self.heading)
        self.body = layout

    def add(self, widget) -> None:
        self.body.addWidget(widget)


class DataTable(QTableWidget):
    """Read-only table; a missing cell renders as an em dash, never 0."""

    def __init__(self, columns, parent=None) -> None:
        super().__init__(0, len(columns), parent)
        self.setHorizontalHeaderLabels(list(columns))
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.setAlternatingRowColors(True)

    def set_rows(self, rows) -> None:
        self.setRowCount(0)
        for row in rows or []:
            index = self.rowCount()
            self.insertRow(index)
            for col, value in enumerate(row):
                text = MISSING if value is None or value == "" else str(value)
                item = QTableWidgetItem(text)
                if value is None or value == "":
                    item.setForeground(Qt.GlobalColor.gray)
                self.setItem(index, col, item)
