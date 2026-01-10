"""Workbench command registration helpers."""
from __future__ import annotations

from typing import Dict, Type

from .. import gui_available
from .import_cmd import PIDImportCommand
from .export_cmd import PIDExportCommand
from .add_component_cmd import PIDAddComponentCommand
from .connect_cmd import PIDConnectCommand
from .validate_cmd import PIDValidateCommand
from .techdraw_cmd import PIDTechDrawCommand

COMMAND_IDS = [
    "PID_ImportDEXPI",
    "PID_ExportDEXPI",
    "PID_AddComponent",
    "PID_Connect",
    "PID_Validate",
    "PID_ExportTechDraw",
]

_COMMAND_MAP: Dict[str, Type] = {
    "PID_ImportDEXPI": PIDImportCommand,
    "PID_ExportDEXPI": PIDExportCommand,
    "PID_AddComponent": PIDAddComponentCommand,
    "PID_Connect": PIDConnectCommand,
    "PID_Validate": PIDValidateCommand,
    "PID_ExportTechDraw": PIDTechDrawCommand,
}


def register_commands() -> None:
    """Register all commands with FreeCADGui when available."""

    if not gui_available():  # pragma: no cover - GUI not available during tests
        return
    import FreeCADGui as Gui  # type: ignore

    for cmd_id, cls in _COMMAND_MAP.items():
        if not Gui.listCommands().count(cmd_id):
            Gui.addCommand(cmd_id, cls())
