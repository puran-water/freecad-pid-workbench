"""PIDComponent scripted object for equipment and instruments."""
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

from .view_providers import PIDComponentViewProvider


class PIDComponentProxy:
    """Proxy attached to an equipment/instrument object.

    Properties
    ----------
    DexpiId : str
        DEXPI equipment identifier (UUID).
    DexpiClass : str
        DEXPI class name (e.g., "CentrifugalPump", "Tank").
    TagName : str
        Plant tag identifier (e.g., "P-101", "TK-201").
    SymbolId : str
        Symbol registry identifier for rendering.
    PositionX : float
        Layout X coordinate in model units.
    PositionY : float
        Layout Y coordinate in model units.
    Rotation : float
        Rotation angle in degrees.
    MetaJson : str
        JSON of additional DEXPI attributes for round-trip fidelity.
    Ports : list
        Links to PIDPort objects.
    """

    Type = "PIDComponent"

    def __init__(self, obj) -> None:
        self.Object = obj
        self._setup_properties(obj)
        obj.Proxy = self

    def _setup_properties(self, obj) -> None:
        """Add all required properties to the FreeCAD object."""
        if not hasattr(obj, "addProperty"):
            return

        # DEXPI identifiers
        if not hasattr(obj, "DexpiId"):
            obj.addProperty(
                "App::PropertyString", "DexpiId", "PID",
                "DEXPI Equipment identifier"
            )

        if not hasattr(obj, "DexpiClass"):
            obj.addProperty(
                "App::PropertyString", "DexpiClass", "PID",
                "DEXPI class name (e.g., CentrifugalPump)"
            )

        # Tag
        if not hasattr(obj, "TagName"):
            obj.addProperty(
                "App::PropertyString", "TagName", "PID",
                "Plant tag identifier"
            )

        # Symbol
        if not hasattr(obj, "SymbolId"):
            obj.addProperty(
                "App::PropertyString", "SymbolId", "PID",
                "Symbol registry identifier"
            )

        # Layout
        if not hasattr(obj, "PositionX"):
            obj.addProperty(
                "App::PropertyFloat", "PositionX", "PID",
                "Layout X coordinate"
            )

        if not hasattr(obj, "PositionY"):
            obj.addProperty(
                "App::PropertyFloat", "PositionY", "PID",
                "Layout Y coordinate"
            )

        if not hasattr(obj, "Rotation"):
            obj.addProperty(
                "App::PropertyFloat", "Rotation", "PID",
                "Rotation angle in degrees"
            )
            obj.Rotation = 0.0

        # Placement for visual positioning (synced with PositionX/Y)
        if not hasattr(obj, "Placement"):
            obj.addProperty(
                "App::PropertyPlacement", "Placement", "PID",
                "Component placement (position and rotation)"
            )
            if App:
                obj.Placement = App.Placement()

        # Extra DEXPI attributes for round-trip
        if not hasattr(obj, "MetaJson"):
            obj.addProperty(
                "App::PropertyString", "MetaJson", "PID",
                "JSON of additional DEXPI attributes"
            )
            obj.MetaJson = "{}"

        # Ports - use PropertyLinkListChild for proper ownership scoping
        if not hasattr(obj, "Ports"):
            obj.addProperty(
                "App::PropertyLinkListChild", "Ports", "PID",
                "Port links (child-scoped)"
            )

    def onChanged(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD callback
        """Called when a property changes.

        Synchronizes property changes with the recomputation system.
        Position/rotation changes update Placement for visual sync.

        Note: FreeCAD Placement sub-properties (Base, Rotation) cannot be modified
        directly - you must assign a whole new Placement object.
        """
        if not App:
            return

        if prop in ("PositionX", "PositionY") and hasattr(obj, "Placement"):
            # Sync individual position properties with Placement
            # Must create new Placement - can't modify Base directly
            x = getattr(obj, "PositionX", 0)
            y = getattr(obj, "PositionY", 0)
            old_rot = obj.Placement.Rotation
            obj.Placement = App.Placement(App.Vector(x, y, 0), old_rot)
        elif prop == "Rotation" and hasattr(obj, "Placement"):
            rot = getattr(obj, "Rotation", 0)
            if rot != 0:
                old_base = obj.Placement.Base
                obj.Placement = App.Placement(old_base, App.Rotation(App.Vector(0, 0, 1), rot))
        elif prop == "Placement":
            # Sync Placement back to individual properties
            # Guard against recursion by checking if values actually changed
            new_x = obj.Placement.Base.x
            new_y = obj.Placement.Base.y
            if hasattr(obj, "PositionX") and obj.PositionX != new_x:
                obj.PositionX = new_x
            if hasattr(obj, "PositionY") and obj.PositionY != new_y:
                obj.PositionY = new_y

    def execute(self, obj) -> None:  # pragma: no cover - FreeCAD callback
        """Called when the object needs recomputation.

        Geometry is handled by the symbol backend; this syncs position properties.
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


def make_pid_component(doc: Optional[object] = None, name: str = "PIDComponent"):
    """Create a PIDComponent object in the given document."""

    if not App:
        raise RuntimeError("FreeCAD is required to create PIDComponent objects")
    if doc is None:
        doc = App.ActiveDocument
    obj = doc.addObject("App::FeaturePython", name)
    PIDComponentProxy(obj)
    if Gui and hasattr(obj, "ViewObject"):
        PIDComponentViewProvider(obj.ViewObject)
    return obj
