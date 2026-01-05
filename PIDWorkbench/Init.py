"""FreeCAD entry point for PIDWorkbench (non-GUI context).

This module is imported by FreeCAD when the workbench is first discovered.
It should stay lightweight and avoid heavy imports so headless execution and
unit tests remain fast. GUI registration happens in `InitGui.py`.
"""
from __future__ import annotations

import logging
import os
import sys

# FreeCAD executes this file via exec() without setting __file__.
# Use FreeCAD's path APIs or fall back to __file__ for testing context.
try:
    import FreeCAD as _App
    # User addon path: ~/.local/share/FreeCAD/Mod/ or %APPDATA%/FreeCAD/Mod/
    _MOD_DIR = os.path.join(_App.getUserAppDataDir(), "Mod", "PIDWorkbench")
    if not os.path.exists(_MOD_DIR):
        # Fallback to resource dir for system-installed workbenches
        _MOD_DIR = os.path.join(_App.getResourceDir(), "Mod", "PIDWorkbench")
except ImportError:
    # Testing context - __file__ is available
    from pathlib import Path
    _MOD_DIR = str(Path(__file__).parent.parent)

# Add paths for absolute imports
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)
_PACKAGE_DIR = os.path.join(_MOD_DIR, "PIDWorkbench")
if _PACKAGE_DIR not in sys.path:
    sys.path.insert(0, _PACKAGE_DIR)

from PIDWorkbench import freecad_available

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
