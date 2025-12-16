"""PIDProject scripted object.

Represents the P&ID document container holding the DEXPI JSON source of truth
and links to all child components and lines.
"""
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

from .view_providers import PIDProjectViewProvider

# Version constants
DEFAULT_PROTEUS_SCHEMA_VERSION = "4.2"
DEFAULT_DEXPI_FORMAT_VERSION = "1.3"


class PIDProjectProxy:
    """Proxy class attached to `App::DocumentObject` instances.

    Properties
    ----------
    DexpiJson : str
        DEXPI model serialized as JSON - the source of truth.
    ProjectName : str
        Project name/identifier from DEXPI metadata.
    DrawingNumber : str
        P&ID drawing number from DEXPI metadata.
    Revision : str
        Drawing revision letter (default "A").
    DexpiFormatVersion : str
        DEXPI specification version (e.g., "1.3").
    ProteusSchemaVersion : str
        Proteus XML schema version (e.g., "4.2").
    SymbolLibrary : str
        Symbol library identifier or path.
    UnitScale : float
        Scale factor from model units to mm.
    XmlExtras : str
        JSON string of additional XML attributes for round-trip fidelity.
    Components : list
        Links to PIDComponent objects.
    Lines : list
        Links to PIDLine objects.
    """

    Type = "PIDProject"

    def __init__(self, obj) -> None:
        self.Object = obj
        self._setup_properties(obj)
        obj.Proxy = self

    def _setup_properties(self, obj) -> None:
        """Add all required properties to the FreeCAD object."""
        if not hasattr(obj, "addProperty"):
            return

        # Core DEXPI model
        if not hasattr(obj, "DexpiJson"):
            obj.addProperty(
                "App::PropertyString", "DexpiJson", "PID",
                "DEXPI JSON payload - source of truth"
            )

        # Project metadata
        if not hasattr(obj, "ProjectName"):
            obj.addProperty(
                "App::PropertyString", "ProjectName", "PID",
                "Project name/identifier"
            )

        if not hasattr(obj, "DrawingNumber"):
            obj.addProperty(
                "App::PropertyString", "DrawingNumber", "PID",
                "P&ID drawing number"
            )

        if not hasattr(obj, "Revision"):
            obj.addProperty(
                "App::PropertyString", "Revision", "PID",
                "Drawing revision letter"
            )
            obj.Revision = "A"

        # Version tracking
        if not hasattr(obj, "DexpiFormatVersion"):
            obj.addProperty(
                "App::PropertyString", "DexpiFormatVersion", "PID",
                "DEXPI format specification version"
            )
            obj.DexpiFormatVersion = DEFAULT_DEXPI_FORMAT_VERSION

        if not hasattr(obj, "ProteusSchemaVersion"):
            obj.addProperty(
                "App::PropertyString", "ProteusSchemaVersion", "PID",
                "Proteus XML schema version"
            )
            obj.ProteusSchemaVersion = DEFAULT_PROTEUS_SCHEMA_VERSION

        # Symbol library
        if not hasattr(obj, "SymbolLibrary"):
            obj.addProperty(
                "App::PropertyString", "SymbolLibrary", "PID",
                "Symbol library identifier"
            )

        # Scale factor
        if not hasattr(obj, "UnitScale"):
            obj.addProperty(
                "App::PropertyFloat", "UnitScale", "PID",
                "Scale factor from model units to mm"
            )
            obj.UnitScale = 1.0

        # XML extras for round-trip
        if not hasattr(obj, "XmlExtras"):
            obj.addProperty(
                "App::PropertyString", "XmlExtras", "PID",
                "JSON of extra XML attributes for round-trip fidelity"
            )
            obj.XmlExtras = "{}"

        # Child object links - use PropertyLinkListChild for proper ownership scoping
        # This ensures children are deleted when parent is deleted
        if not hasattr(obj, "Components"):
            obj.addProperty(
                "App::PropertyLinkListChild", "Components", "PID",
                "Component references (child-scoped)"
            )

        if not hasattr(obj, "Lines"):
            obj.addProperty(
                "App::PropertyLinkListChild", "Lines", "PID",
                "Line references (child-scoped)"
            )

    def onChanged(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD callback
        """Called when a property changes.

        Synchronizes property changes with the recomputation system.
        For PIDProject, changes to DexpiJson should trigger child updates.
        """
        if prop == "DexpiJson":
            # Mark object for recomputation when DEXPI model changes
            obj.touch()

    def execute(self, obj) -> None:  # pragma: no cover - FreeCAD callback
        """Called when the object needs recomputation.

        For PIDProject, this could synchronize the DexpiJson with child objects.
        Currently a no-op; future versions may sync caches.
        """
        pass

    def onDocumentRestored(self, obj) -> None:
        """Called after a document is loaded from disk.

        Re-establishes the proxy reference and ensures properties exist.
        """
        self.Object = obj
        self._setup_properties(obj)

    def __getstate__(self) -> dict:
        """Serialize proxy state for FreeCAD document save."""
        return {"Type": self.Type}

    def __setstate__(self, state: Any) -> None:
        """Restore proxy state from saved document."""
        # Object reference is re-established by onDocumentRestored
        pass


def make_pid_project(doc: Optional[object] = None, name: str = "PIDProject"):
    """Create a PIDProject FreeCAD object in the given document.

    Parameters
    ----------
    doc: FreeCAD document. If omitted, uses the active document when available.
    name: Name of the created object.
    """

    if not App:
        raise RuntimeError("FreeCAD is required to create PIDProject objects")
    if doc is None:
        doc = App.ActiveDocument
    obj = doc.addObject("App::DocumentObjectGroupPython", name)
    PIDProjectProxy(obj)
    if Gui and hasattr(obj, "ViewObject"):
        PIDProjectViewProvider(obj.ViewObject)
    return obj
