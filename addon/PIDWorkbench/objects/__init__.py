"""Scripted FreeCAD object proxies for the PIDWorkbench."""
from __future__ import annotations

from .pid_project import PIDProjectProxy, make_pid_project
from .pid_component import PIDComponentProxy, make_pid_component
from .pid_port import PIDPortProxy, make_pid_port
from .pid_line import PIDLineProxy, make_pid_line
from .view_providers import (
    PIDProjectViewProvider,
    PIDComponentViewProvider,
    PIDPortViewProvider,
    PIDLineViewProvider,
)

__all__ = [
    "PIDProjectProxy",
    "PIDComponentProxy",
    "PIDPortProxy",
    "PIDLineProxy",
    "PIDProjectViewProvider",
    "PIDComponentViewProvider",
    "PIDPortViewProvider",
    "PIDLineViewProvider",
    "make_pid_project",
    "make_pid_component",
    "make_pid_port",
    "make_pid_line",
]
