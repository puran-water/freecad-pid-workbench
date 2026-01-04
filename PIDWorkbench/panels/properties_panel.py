"""Properties panel stub for PID objects."""
from __future__ import annotations

from typing import Optional

try:  # pragma: no cover - GUI dependency
    from PySide import QtWidgets
except Exception:  # pragma: no cover
    QtWidgets = None  # type: ignore


class PropertiesPanel:
    """Lightweight view of object properties for debugging."""

    def __init__(self, obj: Optional[object] = None) -> None:
        self.obj = obj
        self.widget_obj = self._build_widget() if QtWidgets else None

    def _build_widget(self):  # pragma: no cover - GUI dependency
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(widget)
        if self.obj is not None:
            for prop in sorted(getattr(self.obj, "PropertiesList", [])):
                value = getattr(self.obj, prop, "")
                layout.addRow(prop, QtWidgets.QLabel(str(value)))
        return widget

    def widget(self):
        return self.widget_obj

    def set_object(self, obj: object) -> None:
        """Update the panel to a new object instance."""

        self.obj = obj
        if QtWidgets:
            self.__init__(obj)
