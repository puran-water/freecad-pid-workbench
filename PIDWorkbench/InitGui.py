"""GUI entry point for PIDWorkbench.

Defines the FreeCAD workbench class, registers commands, and wires toolbars.
"""
from __future__ import annotations

import os
import sys

# FreeCAD executes this file via exec() without setting __file__.
# Use FreeCAD's path APIs to locate the workbench.
import FreeCAD as _App

# User addon path: ~/.local/share/FreeCAD/Mod/ or %APPDATA%/FreeCAD/Mod/
_MOD_DIR = os.path.join(_App.getUserAppDataDir(), "Mod", "PIDWorkbench")
if not os.path.exists(_MOD_DIR):
    # Fallback to resource dir for system-installed workbenches
    _MOD_DIR = os.path.join(_App.getResourceDir(), "Mod", "PIDWorkbench")

# Add paths for absolute imports
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)
_PACKAGE_DIR = os.path.join(_MOD_DIR, "PIDWorkbench")
if _PACKAGE_DIR not in sys.path:
    sys.path.insert(0, _PACKAGE_DIR)

# Now import from PIDWorkbench package (absolute imports)
from PIDWorkbench import freecad_available, gui_available

if freecad_available():
    import FreeCAD as App  # type: ignore
else:  # pragma: no cover - FreeCAD absent during tests
    App = None  # type: ignore

if gui_available():
    import FreeCADGui as Gui  # type: ignore
else:  # pragma: no cover - headless
    Gui = None  # type: ignore

from PIDWorkbench.commands import COMMAND_IDS, register_commands


class PIDWorkbench(Gui.Workbench if Gui else object):
    """FreeCAD GUI workbench definition for P&ID workflows."""

    def __init__(self) -> None:
        # Compute icon path using FreeCAD's APIs (exec() context loses module variables)
        # Structure: Mod/PIDWorkbench (symlink) -> repo root containing PIDWorkbench/ package
        import FreeCAD
        mod_dir = os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "PIDWorkbench")
        if not os.path.exists(mod_dir):
            mod_dir = os.path.join(FreeCAD.getResourceDir(), "Mod", "PIDWorkbench")
        # Icons are at: mod_dir/PIDWorkbench/resources/icons/
        icon_path = os.path.join(mod_dir, "PIDWorkbench", "resources", "icons", "PIDWorkbench.svg")
        self.__class__.Icon = icon_path
        self.__class__.MenuText = "P&ID"
        self.__class__.ToolTip = "Process & Instrumentation Diagram Workbench"

    def Initialize(self) -> None:
        """Load commands and populate default toolbars/menus."""

        register_commands()
        if Gui:
            self.appendToolbar("P&ID", COMMAND_IDS)
            self.appendMenu("P&ID", COMMAND_IDS)
        if App:
            App.Console.PrintMessage("PIDWorkbench GUI initialized\n")

    def Activated(self) -> None:  # pragma: no cover - runtime hook
        if App:
            App.Console.PrintMessage("PIDWorkbench activated\n")

    def Deactivated(self) -> None:  # pragma: no cover - runtime hook
        if App:
            App.Console.PrintMessage("PIDWorkbench deactivated\n")

    def ContextMenu(self, recipient):  # pragma: no cover - runtime hook
        if Gui:
            return COMMAND_IDS
        return []

    def GetClassName(self) -> str:
        return "Gui::PythonWorkbench"


if Gui:  # pragma: no cover - requires FreeCAD runtime
    Gui.addWorkbench(PIDWorkbench())
