"""Shared screen scaffold: loading, error, empty, and content states.

Every screen exposes ``refresh()`` (background thread) and
``refresh(sync=True)`` (used by tests and by the first paint if a caller wants
it). A 503 is rendered as STOP — the backend being unavailable is not a
degraded badge.
"""
from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.client import ApiError
from gui.honesty import LOADING, empty_message

logger = logging.getLogger(__name__)


_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="qna-gui")


class BaseScreen(QWidget):
    TITLE = "Screen"

    def __init__(self, client, parent=None) -> None:
        super().__init__(parent)
        self.client = client
        self._future: Future | None = None
        self._poll = QTimer(self)
        self._poll.setInterval(100)
        self._poll.timeout.connect(self._poll_result)

        outer = QVBoxLayout(self)
        header = QHBoxLayout()
        self.title_label = QLabel(self.TITLE)
        self.title_label.setObjectName("screenTitle")
        self.provenance_label = QLabel("provenance: not reported")
        self.provenance_label.setObjectName("provenance")
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(lambda: self.refresh())
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.provenance_label)
        header.addWidget(self.refresh_button)
        outer.addLayout(header)

        self.stack = QStackedWidget()
        self.loading = QLabel(LOADING + " loading")
        self.loading.setObjectName("loadingState")
        self.status_page = QLabel("")
        self.status_page.setObjectName("statusState")
        self.status_page.setWordWrap(True)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setAlignment(
            self.content_layout.alignment() | Qt.AlignmentFlag.AlignTop
        )
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.content)

        self.stack.addWidget(self.loading)
        self.stack.addWidget(self.status_page)
        self.stack.addWidget(scroll)
        outer.addWidget(self.stack, 1)
        self.show_loading()

    # ── state transitions ──────────────────────────────────────────
    def show_loading(self) -> None:
        self.loading.setText(LOADING + " loading")
        self.stack.setCurrentWidget(self.loading)

    def show_empty(self, cause: str, action: str) -> None:
        self.status_page.setText(empty_message(cause, action))
        self.stack.setCurrentWidget(self.status_page)

    def show_stopped(self, reason: str) -> None:
        self.status_page.setText(f"STOP — backend unavailable\n{reason}")
        self.stack.setCurrentWidget(self.status_page)

    def show_error(self, message: str) -> None:
        self.status_page.setText(
            empty_message(f"Request failed: {message}", "retry with Refresh; if it persists, run /api/system/doctor")
        )
        self.stack.setCurrentWidget(self.status_page)

    def set_provenance(self, label: str) -> None:
        self.provenance_label.setText(f"provenance: {label}")

    # ── loading ────────────────────────────────────────────────────
    def fetch(self) -> Any:
        raise NotImplementedError

    def render(self, payload: Any) -> None:
        raise NotImplementedError

    def refresh(self, *, sync: bool = False) -> None:
        self.show_loading()
        if sync:
            self._finish_future(_ImmediateFuture(self.fetch))
            return
        # A main-thread QTimer polls the worker future. Qt cross-thread
        # signals from a QRunnable proved undeliverable here; polling a Future
        # is boring, deterministic, and testable with qtbot.waitUntil.
        self._future = _EXECUTOR.submit(self.fetch)
        self._poll.start()

    def _poll_result(self) -> None:
        future = self._future
        if future is None or not future.done():
            return
        self._future = None
        self._poll.stop()
        self._finish_future(future)

    def _finish_future(self, future) -> None:
        try:
            payload = future.result()
        except ApiError as exc:
            self._on_failed(exc.message, exc.status)
            return
        except Exception as exc:  # a GUI worker must not kill the process
            logger.exception("screen load failed")
            self._on_failed(str(exc), 0)
            return
        self._on_loaded(payload)

    def _on_loaded(self, payload: Any) -> None:
        self.stack.setCurrentIndex(2)
        self.render(payload)

    def _on_failed(self, message: str, status: int) -> None:
        if status == 503 or status == 0:
            self.show_stopped(message)
        else:
            self.show_error(message)

    def clear_content(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()


class _ImmediateFuture:
    """Adapter so the synchronous path shares the async error handling."""

    def __init__(self, fn) -> None:
        self._fn = fn

    def result(self):
        return self._fn()
