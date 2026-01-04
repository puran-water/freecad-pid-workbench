"""GUI entry point for PIDWorkbench.

Defines the FreeCAD workbench class, registers commands, and wires toolbars.
"""
from __future__ import annotations

import os

from . import freecad_available, gui_available

if freecad_available():
    import FreeCAD as App  # type: ignore
else:  # pragma: no cover - FreeCAD absent during tests
    App = None  # type: ignore

if gui_available():
    import FreeCADGui as Gui  # type: ignore
else:  # pragma: no cover - headless
    Gui = None  # type: ignore

from .commands import COMMAND_IDS, register_commands


class PIDWorkbench(Gui.Workbench if Gui else object):
    """FreeCAD GUI workbench definition for P&ID workflows."""

    def __init__(self) -> None:
        icon_dir = os.path.join(os.path.dirname(__file__), "resources", "icons")
        # Icons can be dropped into the directory later without code changes
        self.__class__.Icon = os.path.join(icon_dir, "PIDWorkbench.svg")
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
