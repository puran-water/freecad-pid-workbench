"""PIDPort scripted object representing a connection point on equipment."""
from __future__ import annotations

from typing import Any, Optional

from .. import freecad_available, gui_available

if freecad_available():
    import FreeCAD as App  # type: ignore
else:  # pragma: no cover - FreeCAD absent during tests
    App = None  # type: ignore

if gui_available():
    import FreeCADGui as Gui  # type: ignore
else:  # pragma: no cover
    Gui = None  # type: ignore

from .view_providers import PIDPortViewProvider


class PIDPortProxy:
    """Proxy attached to a port object (nozzle/connection point).

    Properties
    ----------
    DexpiNodeId : str
        DEXPI nozzle identifier (UUID).
    DexpiOwnerId : str
        DEXPI identifier of the parent equipment.
    PortTag : str
        Port tag name (e.g., "N1", "INLET", "OUTLET").
    PortIndex : int
        Index in the parent equipment's nozzles array.
    PortKind : str
        Flow direction kind: "inlet", "outlet", or "bidirectional".
    LocalX : float
        Local X coordinate relative to component center.
    LocalY : float
        Local Y coordinate relative to component center.
    Direction : str
        Visual direction hint (e.g., "left", "right", "up", "down").
    ConnectedTo : Link
        Link to connected port (if any).
    MetaJson : str
        JSON of additional nozzle attributes for round-trip.
    """

    Type = "PIDPort"

    def __init__(self, obj) -> None:
        self.Object = obj
        self._setup_properties(obj)
        obj.Proxy = self

    def _setup_properties(self, obj) -> None:
        """Add all required properties to the FreeCAD object."""
        if not hasattr(obj, "addProperty"):
            return

        # DEXPI identifiers
        if not hasattr(obj, "DexpiNodeId"):
            obj.addProperty(
                "App::PropertyString", "DexpiNodeId", "PID",
                "DEXPI nozzle identifier"
            )

        if not hasattr(obj, "DexpiOwnerId"):
            obj.addProperty(
                "App::PropertyString", "DexpiOwnerId", "PID",
                "DEXPI identifier of parent equipment"
            )

        # Port identification
        if not hasattr(obj, "PortTag"):
            obj.addProperty(
                "App::PropertyString", "PortTag", "PID",
                "Port tag name (e.g., N1, INLET)"
            )

        if not hasattr(obj, "PortIndex"):
            obj.addProperty(
                "App::PropertyInteger", "PortIndex", "PID",
                "Index in parent equipment nozzles array"
            )
            obj.PortIndex = 0

        if not hasattr(obj, "PortKind"):
            obj.addProperty(
                "App::PropertyString", "PortKind", "PID",
                "Flow direction: inlet, outlet, or bidirectional"
            )
            obj.PortKind = "bidirectional"

        # Position
        if not hasattr(obj, "LocalX"):
            obj.addProperty(
                "App::PropertyFloat", "LocalX", "PID",
                "Local X coordinate relative to component"
            )

        if not hasattr(obj, "LocalY"):
            obj.addProperty(
                "App::PropertyFloat", "LocalY", "PID",
                "Local Y coordinate relative to component"
            )

        if not hasattr(obj, "Direction"):
            obj.addProperty(
                "App::PropertyString", "Direction", "PID",
                "Visual direction hint"
            )

        # Connection
        if not hasattr(obj, "ConnectedTo"):
            obj.addProperty(
                "App::PropertyLink", "ConnectedTo", "PID",
                "Link to connected port"
            )

        # Extra attributes for round-trip
        if not hasattr(obj, "MetaJson"):
            obj.addProperty(
                "App::PropertyString", "MetaJson", "PID",
                "JSON of additional nozzle attributes"
            )
            obj.MetaJson = "{}"

    def onChanged(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD callback
        """Called when a property changes.

        Synchronizes property changes with the recomputation system.
        Position changes trigger visual update via ViewProvider.updateData.
        """
        if prop in ("LocalX", "LocalY"):
            # Mark object for recomputation when position changes
            obj.touch()
        elif prop == "ConnectedTo":
            # When connection changes, could update visual state
            obj.touch()

    def execute(self, obj) -> None:  # pragma: no cover - FreeCAD callback
        """Called when the object needs recomputation.

        For PIDPort, could update visual representation based on state.
        Currently a no-op; visuals handled by ViewProvider.
        """
        pass

    def onDocumentRestored(self, obj) -> None:
        """Called after a document is loaded from disk."""
        self.Object = obj
        self._setup_properties(obj)

    def __getstate__(self) -> dict:
        """Serialize proxy state for FreeCAD document save."""
        return {"Type": self.Type}

    def __setstate__(self, state: Any) -> None:
        """Restore proxy state from saved document."""
        pass


def make_pid_port(doc: Optional[object] = None, name: str = "PIDPort"):
    """Create a PIDPort object in the given document."""

    if not App:
        raise RuntimeError("FreeCAD is required to create PIDPort objects")
    if doc is None:
        doc = App.ActiveDocument
    obj = doc.addObject("App::FeaturePython", name)
    PIDPortProxy(obj)
    if Gui and hasattr(obj, "ViewObject"):
        PIDPortViewProvider(obj.ViewObject)
    return obj
