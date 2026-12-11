"""Native operator GUI.

Entry points::

    python -m gui.main --api-url http://localhost:8000
    python -m gui.main --qss gui/theme.qss

The GUI consumes the existing FastAPI backend; it adds NO routes and bypasses
no gate. Credentials come from ``QNA_API_TOKEN`` only.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import QThreadPool
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QListWidget,
    QMainWindow,
    QSplitter,
    QStackedWidget,
    QWidget,
)

from gui.client import QnaApiClient

THEME_PATH = Path(__file__).resolve().parent / "theme.qss"

#: (label, module, class) in navigation order.
SCREEN_SPECS = (
    ("Today", "gui.screens.today", "TodayScreen"),
    ("Portfolio", "gui.screens.portfolio", "PortfolioScreen"),
    ("Risk", "gui.screens.risk", "RiskScreen"),
    ("Activity", "gui.screens.activity", "ActivityScreen"),
    ("Intelligence", "gui.screens.intelligence", "IntelligenceScreen"),
    ("Operations", "gui.screens.operations", "OperationsScreen"),
)


def build_screens(client):
    """Import screens lazily so a missing Qt dependency fails at launch only."""
    import importlib

    screens = []
    for label, module_name, class_name in SCREEN_SPECS:
        module = importlib.import_module(module_name)
        screens.append((label, getattr(module, class_name)(client)))
    return screens


class MainWindow(QMainWindow):
    def __init__(self, client=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("QNA — Quant Nanggroe Algorithmics")
        self.resize(1400, 860)
        self.client = client or QnaApiClient()

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(200)

        self.pages = QStackedWidget()
        self.splitter = QSplitter()
        self.splitter.addWidget(self.nav)
        self.splitter.addWidget(self.pages)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setHandleWidth(1)
        layout.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        self.screens = build_screens(self.client)
        for label, screen in self.screens:
            self.nav.addItem(label)
            self.pages.addWidget(screen)
        self.nav.currentRowChanged.connect(self._select)
        self.nav.setCurrentRow(0)

        self._setup_shortcuts()

    def _select(self, row: int) -> None:
        if row < 0:
            return
        self.pages.setCurrentIndex(row)
        self.screens[row][1].refresh()

    def _setup_shortcuts(self) -> None:
        from PyQt6.QtGui import QKeySequence, QShortcut
        for i in range(min(6, len(self.screens))):
            QShortcut(QKeySequence(f"Ctrl+{i+1}"), self).activated.connect(
                lambda i=i: self.nav.setCurrentRow(i))
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(
            lambda: self.pages.currentWidget().refresh())
        QShortcut(QKeySequence("Alt+Left"), self).activated.connect(
            lambda: self.nav.setCurrentRow(max(0, self.nav.currentRow() - 1)))
        QShortcut(QKeySequence("Alt+Right"), self).activated.connect(
            lambda: self.nav.setCurrentRow(min(self.nav.count() - 1, self.nav.currentRow() + 1)))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        # In-flight screen loads must finish (or observe their deleted signal)
        # before the client closes, otherwise a worker outlives the window.
        if not QThreadPool.globalInstance().waitForDone(5000):
            self.statusBar().showMessage("background loads still running")
        close = getattr(self.client, "close", None)
        if close:
            close()
        super().closeEvent(event)


def load_stylesheet(path: Path = THEME_PATH) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="QNA native operator GUI")
    parser.add_argument("--api-url", default=None, help="FastAPI base URL (default: QNA_API_URL or localhost:8000)")
    parser.add_argument("--qss", default=str(THEME_PATH), help="QSS theme path")
    args = parser.parse_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyleSheet(load_stylesheet(Path(args.qss)))
    client = QnaApiClient(base_url=args.api_url)
    window = MainWindow(client=client)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
