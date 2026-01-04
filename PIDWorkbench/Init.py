"""FreeCAD entry point for PIDWorkbench (non-GUI context).

This module is imported by FreeCAD when the workbench is first discovered.
It should stay lightweight and avoid heavy imports so headless execution and
unit tests remain fast. GUI registration happens in `InitGui.py`.
"""
from __future__ import annotations

import logging

from . import freecad_available

_logger = logging.getLogger(__name__)

if freecad_available():
    import FreeCAD as App  # type: ignore
else:  # pragma: no cover - FreeCAD absent during tests
    App = None  # type: ignore


# Heavy module imports (objects, backend, commands) are deferred to InitGui.py
# to keep headless startup fast. FreeCAD discovers object factories when the
# workbench is activated.

if App:
    App.Console.PrintMessage("PIDWorkbench core initialized\n")
