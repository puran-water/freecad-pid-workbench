"""PIDLine scripted object representing a piping segment."""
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

from .view_providers import PIDLineViewProvider


class PIDLineProxy:
    """Proxy attached to a pipeline/piping segment object.

    Properties
    ----------
    SegmentId : str
        DEXPI piping segment identifier (UUID).
    DexpiConnectionId : str
        DEXPI connection identifier (for keying CenterLines).
    LineNumber : str
        Line number tag (e.g., "L-001", "10-W-001").
    FromPort : Link
        Link to the source PIDPort.
    ToPort : Link
        Link to the target PIDPort.
    FromNodeId : str
        DEXPI node ID of the source port.
    ToNodeId : str
        DEXPI node ID of the target port.
    Waypoints : list
        Intermediate layout points as FreeCAD Vectors.
    LineStyle : str
        Visual line style (e.g., "solid", "dashed", "dotted").
    PipeClass : str
        Piping specification class (e.g., "CS150").
    NominalDiameter : float
        Nominal pipe diameter in mm.
    MetaJson : str
        JSON of additional DEXPI attributes for round-trip.
    """

    Type = "PIDLine"

    def __init__(self, obj) -> None:
        self.Object = obj
        self._setup_properties(obj)
        obj.Proxy = self

    def _setup_properties(self, obj) -> None:
        """Add all required properties to the FreeCAD object."""
        if not hasattr(obj, "addProperty"):
            return

        # DEXPI identifiers
        if not hasattr(obj, "SegmentId"):
            obj.addProperty(
                "App::PropertyString", "SegmentId", "PID",
                "DEXPI segment identifier"
            )

        if not hasattr(obj, "DexpiConnectionId"):
            obj.addProperty(
                "App::PropertyString", "DexpiConnectionId", "PID",
                "DEXPI connection identifier for CenterLines keying"
            )

        if not hasattr(obj, "LineNumber"):
            obj.addProperty(
                "App::PropertyString", "LineNumber", "PID",
                "Line number tag"
            )

        # Port links
        if not hasattr(obj, "FromPort"):
            obj.addProperty(
                "App::PropertyLink", "FromPort", "PID",
                "Starting port link"
            )

        if not hasattr(obj, "ToPort"):
            obj.addProperty(
                "App::PropertyLink", "ToPort", "PID",
                "Ending port link"
            )

        # Node IDs for topology tracking
        if not hasattr(obj, "FromNodeId"):
            obj.addProperty(
                "App::PropertyString", "FromNodeId", "PID",
                "DEXPI node ID of source port"
            )

        if not hasattr(obj, "ToNodeId"):
            obj.addProperty(
                "App::PropertyString", "ToNodeId", "PID",
                "DEXPI node ID of target port"
            )

        # Layout
        if not hasattr(obj, "Waypoints"):
            obj.addProperty(
                "App::PropertyVectorList", "Waypoints", "PID",
                "Intermediate layout points"
            )

        # Visual style
        if not hasattr(obj, "LineStyle"):
            obj.addProperty(
                "App::PropertyString", "LineStyle", "PID",
                "Line style: solid, dashed, dotted"
            )
            obj.LineStyle = "solid"

        # Piping specs
        if not hasattr(obj, "PipeClass"):
            obj.addProperty(
                "App::PropertyString", "PipeClass", "PID",
                "Piping specification class"
            )

        if not hasattr(obj, "NominalDiameter"):
            obj.addProperty(
                "App::PropertyFloat", "NominalDiameter", "PID",
                "Nominal pipe diameter in mm"
            )

        # Extra attributes for round-trip
        if not hasattr(obj, "MetaJson"):
            obj.addProperty(
                "App::PropertyString", "MetaJson", "PID",
                "JSON of additional DEXPI attributes"
            )
            obj.MetaJson = "{}"

    def onChanged(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD callback
        """Called when a property changes.

        Synchronizes property changes with the recomputation system.
        Waypoint changes trigger visual update via ViewProvider.updateData.
        """
        if prop == "Waypoints":
            # Mark object for recomputation when route changes
            obj.touch()
        elif prop in ("FromPort", "ToPort"):
            # When port links change, update node IDs
            if prop == "FromPort" and obj.FromPort:
                node_id = getattr(obj.FromPort, "DexpiNodeId", "")
                if node_id and hasattr(obj, "FromNodeId"):
                    obj.FromNodeId = node_id
            elif prop == "ToPort" and obj.ToPort:
                node_id = getattr(obj.ToPort, "DexpiNodeId", "")
                if node_id and hasattr(obj, "ToNodeId"):
                    obj.ToNodeId = node_id

    def execute(self, obj) -> None:  # pragma: no cover - FreeCAD callback
        """Called when the object needs recomputation.

        For PIDLine, could recalculate waypoints based on connected ports.
        Currently a no-op; routing is handled by layout backend.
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


def make_pid_line(doc: Optional[object] = None, name: str = "PIDLine"):
    """Create a PIDLine object in the given document."""

    if not App:
        raise RuntimeError("FreeCAD is required to create PIDLine objects")
    if doc is None:
        doc = App.ActiveDocument
    obj = doc.addObject("App::FeaturePython", name)
    PIDLineProxy(obj)
    if Gui and hasattr(obj, "ViewObject"):
        PIDLineViewProvider(obj.ViewObject)
    return obj
