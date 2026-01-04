"""Symbol library panel stub.

The panel intentionally avoids heavy UI code so the module can be imported in
headless test environments. When PySide is present a minimal widget is shown.
"""
from __future__ import annotations

from typing import Optional

from ..backend.symbol_backend import SymbolBackend

try:  # pragma: no cover - GUI dependency
    from PySide import QtWidgets
except Exception:  # pragma: no cover - headless fallback
    QtWidgets = None  # type: ignore


class LibraryPanel:
    """Provides a simple list of available symbols."""

    def __init__(self, backend: Optional[SymbolBackend] = None) -> None:
        self.backend = backend or SymbolBackend()
        self.widget_obj = self._build_widget() if QtWidgets else None

    def _build_widget(self):  # pragma: no cover - GUI dependency
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(widget)
        self.list_widget = QtWidgets.QListWidget()
        for symbol in self.backend.list_symbols():
            self.list_widget.addItem(symbol)
        layout.addWidget(self.list_widget)
        return widget

    def widget(self):
        """Return the underlying Qt widget when available."""

        return self.widget_obj

    def refresh(self) -> None:
        """Refresh list contents from the backend."""

        if not QtWidgets or not hasattr(self, "list_widget"):
            return
        self.list_widget.clear()
        for symbol in self.backend.list_symbols():
            self.list_widget.addItem(symbol)
