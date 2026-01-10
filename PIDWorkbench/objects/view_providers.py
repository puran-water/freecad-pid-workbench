"""View providers for PIDWorkbench scripted objects.

These view providers handle the visual representation of P&ID objects
in the FreeCAD 3D view. They use Coin3D (pivy) for 2D drawing.

REFACTORED (Phase 3): PIDComponentViewProvider now renders 2D SVG symbols
using SoLineSet instead of 3D boxes. This provides engineering-grade
P&ID drawings using the ISO 10628 symbol library.

FreeCAD Best Practices:
- attach(): Set up the scene graph root node
- updateData(): React to property changes on the model object
- onChanged(): React to view property changes
- onDocumentRestored(): Restore view provider after document load
- getDisplayModes(): Return list of available display modes
- setDisplayMode(): Set the current display mode
"""
from __future__ import annotations

import logging
from typing import Any, List, Optional, Tuple

from .. import freecad_available, gui_available

_logger = logging.getLogger(__name__)

if freecad_available():
    import FreeCAD as App  # type: ignore
else:  # pragma: no cover - FreeCAD absent during tests
    App = None  # type: ignore

if gui_available():
    import FreeCADGui as Gui  # type: ignore
    try:
        from pivy import coin  # type: ignore
    except ImportError:
        coin = None
else:  # pragma: no cover
    Gui = None  # type: ignore
    coin = None


class _BaseViewProvider:
    """Base view provider with proper FreeCAD patterns.

    Implements:
    - Scene graph setup in attach()
    - Property change handling in updateData()
    - Document restoration in onDocumentRestored()
    - Proper state serialization
    """

    IconName = "PIDWorkbench.svg"

    def __init__(self, vobj) -> None:
        self.Object: Optional[Any] = None
        if vobj is not None:
            vobj.Proxy = self
            self.Object = vobj.Object if hasattr(vobj, "Object") else None

    def attach(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Set up the scene graph for this object.

        Called when the view provider is attached to a view object.
        Creates the Coin3D nodes and adds them to the active view's scene graph.

        Note: FreeCAD's addDisplayMode() doesn't properly render LineSet for
        App::FeaturePython objects. We add directly to the active view's scene
        graph and manage visibility ourselves.

        IMPORTANT: Subclasses should call super().attach() first to create the
        default_mode separator, then add their geometry children, and finally
        call self._add_to_scene() to add the complete separator to the scene graph.
        """
        self.Object = vobj.Object if hasattr(vobj, "Object") else None
        self.ViewObject = vobj
        self._in_scene = False

        # Create root separator for this object's geometry
        if coin:
            # Default display mode: separator containing all geometry
            self.default_mode = coin.SoSeparator()
            self.default_mode.setName("PID_Default")
            # NOTE: Do NOT call _add_to_scene() here - let subclasses do it
            # after they have set up their geometry children

    def _add_to_scene(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Add geometry to active view's scene graph."""
        if not coin or not Gui:
            return
        if self._in_scene:
            return
        if not hasattr(self, "default_mode"):
            return

        try:
            view = Gui.ActiveDocument.ActiveView
            if view:
                sg = view.getSceneGraph()
                if sg:
                    sg.addChild(self.default_mode)
                    self._in_scene = True
        except Exception as exc:
            _logger.warning("Failed to add to scene graph: %s", exc)

    def _remove_from_scene(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Remove geometry from active view's scene graph."""
        if not coin or not Gui:
            return
        if not self._in_scene:
            return
        if not hasattr(self, "default_mode"):
            return

        try:
            view = Gui.ActiveDocument.ActiveView
            if view:
                sg = view.getSceneGraph()
                if sg:
                    sg.removeChild(self.default_mode)
                    self._in_scene = False
        except Exception as exc:
            _logger.warning("Failed to remove from scene graph: %s", exc)

    def updateData(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """React to changes in the model object's properties.

        Called whenever a property on the associated object changes.
        Override in subclasses to update visuals based on property changes.
        """
        # Base implementation does nothing - subclasses override
        pass

    def onChanged(self, vobj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """React to changes in view properties.

        Called when a view property (like Visibility, DisplayMode) changes.
        Manages visibility by adding/removing from scene graph.
        """
        if prop == "Visibility":
            if vobj.Visibility:
                self._add_to_scene()
            else:
                self._remove_from_scene()

    def onDocumentRestored(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Restore view provider after document load.

        Re-establishes references and rebuilds the Coin3D scene graph.
        This is necessary because __getstate__ returns None to ensure
        clean re-initialization after reload.
        """
        self.Object = vobj.Object if hasattr(vobj, "Object") else None
        self.ViewObject = vobj
        # Rebuild the scene graph by calling attach()
        self.attach(vobj)

    def getDisplayModes(self, vobj) -> List[str]:  # pragma: no cover - FreeCAD runtime hook
        """Return list of available display modes."""
        return ["Default"]

    def getDefaultDisplayMode(self) -> str:  # pragma: no cover - FreeCAD runtime hook
        """Return the default display mode name."""
        return "Default"

    def setDisplayMode(self, mode: str) -> str:  # pragma: no cover - FreeCAD runtime hook
        """Set the display mode. Returns the mode actually set."""
        return mode

    def getIcon(self) -> str:  # pragma: no cover - FreeCAD runtime hook
        """Return the icon path for this object."""
        return self.IconPath

    @property
    def IconPath(self) -> str:
        """Build full path to icon file."""
        if App:
            import os
            # Look for icons in the workbench's icons directory
            base_path = os.path.dirname(os.path.dirname(__file__))
            icon_path = os.path.join(base_path, "icons", self.IconName)
            if os.path.exists(icon_path):
                return icon_path
        return self.IconName

    def __getstate__(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Return None to force fresh view provider initialization on reload.

        FreeCAD Best Practice: Returning None ensures that onDocumentRestored()
        is called and the view provider properly re-initializes its Coin3D scene
        graph. This prevents stale references after document reload.
        """
        return None

    def __setstate__(self, state: Any) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Called during document restore - nothing to restore since __getstate__ returns None."""
        # Initialize Object to None; it will be set properly in onDocumentRestored
        self.Object = None
        self._in_scene = False


class PIDProjectViewProvider(_BaseViewProvider):
    """View provider for the project container.

    Displays a folder-like icon in the tree view.
    No 3D geometry - just organizes child objects.
    """

    IconName = "PIDProject.svg"

    def claimChildren(self):  # pragma: no cover - FreeCAD runtime hook
        """Return list of child objects to display under this item."""
        if self.Object:
            children = []
            components = getattr(self.Object, "Components", []) or []
            lines = getattr(self.Object, "Lines", []) or []
            children.extend(components)
            children.extend(lines)
            return children
        return []


class PIDComponentViewProvider(_BaseViewProvider):
    """View provider for equipment/instrument components.

    REFACTORED (Phase 3): Renders 2D SVG symbols using SoLineSet.
    Falls back to a simple rectangle if no symbol found.
    """

    IconName = "PIDComponent.svg"

    # Scale factor for SVG units to FreeCAD units (mm)
    # SVG symbols are typically in normalized units (~40x40 for DEXPI symbols)
    # Scale up to make visible in P&ID layout (typical equipment ~40-60mm)
    SVG_SCALE = 2.0

    def claimChildren(self):  # pragma: no cover - FreeCAD runtime hook
        """Return list of child objects (ports) to display under this item in the tree."""
        if self.Object:
            ports = getattr(self.Object, "Ports", []) or []
            return list(ports)
        return []

    def attach(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Set up the scene graph for component visualization."""
        super().attach(vobj)

        if coin and hasattr(self, "default_mode"):
            # Transform for positioning and rotation
            self.transform = coin.SoTransform()

            # Draw style for line width
            self.draw_style = coin.SoDrawStyle()
            self.draw_style.lineWidth = 2.0  # Slightly thicker for visibility

            # Base color for lines (SoBaseColor works better than SoMaterial for lines)
            self.base_color = coin.SoBaseColor()
            self.base_color.rgb = coin.SbColor(0.1, 0.1, 0.1)  # Dark gray/black

            # Coordinates for SVG geometry
            self.coords = coin.SoCoordinate3()

            # LineSet for 2D polyline rendering (NOT FaceSet for 3D)
            self.line_set = coin.SoLineSet()

            # Build scene graph
            self.default_mode.addChild(self.transform)
            self.default_mode.addChild(self.draw_style)
            self.default_mode.addChild(self.base_color)
            self.default_mode.addChild(self.coords)
            self.default_mode.addChild(self.line_set)

            # Cache for symbol geometry
            self._symbol_geom = None
            self._symbol_id = None

            # Initial geometry
            self._update_geometry()

            # Add to scene graph AFTER geometry is set up
            self._add_to_scene()

    def updateData(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update visuals when component properties change."""
        if prop in ("Placement", "PositionX", "PositionY", "Rotation"):
            self._update_transform()
        elif prop == "DexpiClass":
            # Symbol may have changed - reload geometry
            self._symbol_geom = None
            self._symbol_id = None
            self._update_geometry()

    def _update_transform(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update position/rotation transform without reloading geometry."""
        if not coin or not hasattr(self, "transform"):
            return

        obj = self.Object
        if not obj:
            return

        # Get position
        x, y = 0.0, 0.0
        if hasattr(obj, "Placement") and obj.Placement:
            x = obj.Placement.Base.x
            y = obj.Placement.Base.y
        elif hasattr(obj, "PositionX"):
            x = getattr(obj, "PositionX", 0)
            y = getattr(obj, "PositionY", 0)

        self.transform.translation = coin.SbVec3f(x, y, 0)

        # Apply rotation
        rotation = getattr(obj, "Rotation", 0)
        if rotation:
            import math
            self.transform.rotation.setValue(
                coin.SbVec3f(0, 0, 1), rotation * math.pi / 180
            )
        else:
            self.transform.rotation.setValue(coin.SbVec3f(0, 0, 1), 0)

    def _update_geometry(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update the component's visual geometry from SVG symbol."""
        if not coin or not hasattr(self, "coords"):
            return

        obj = self.Object
        if not obj:
            return

        # Update transform first
        self._update_transform()

        # Get DEXPI class to look up symbol
        dexpi_class = getattr(obj, "DexpiClass", None)
        if not dexpi_class:
            self._render_fallback_box()
            return

        # Try to load SVG geometry
        geom = self._load_symbol_geometry(dexpi_class)
        if geom and geom.coordinates:
            self._render_svg_geometry(geom)
        else:
            self._render_fallback_box()

    def _load_symbol_geometry(self, dexpi_class: str):  # pragma: no cover - FreeCAD runtime hook
        """Load SVG geometry for a DEXPI class.

        Args:
            dexpi_class: DEXPI equipment class name

        Returns:
            CoinGeometry or None
        """
        try:
            from ..backend.svg_renderer import SVGRenderer
            from ..backend.symbol_backend import SymbolBackend

            # Get symbol ID from SymbolBackend
            backend = SymbolBackend()
            symbol = backend.get_symbol_for_class(dexpi_class, strict=False)

            if not symbol or symbol.get("_placeholder"):
                _logger.debug("No symbol for class '%s', using fallback", dexpi_class)
                return None

            symbol_id = symbol.get("id")
            if not symbol_id:
                return None

            # Check cache
            if self._symbol_id == symbol_id and self._symbol_geom:
                return self._symbol_geom

            # Load from SVGRenderer
            renderer = SVGRenderer()
            geom = renderer.get_coin_geometry(symbol_id)

            if geom:
                self._symbol_id = symbol_id
                self._symbol_geom = geom
                _logger.debug(
                    "Loaded symbol '%s' for class '%s': %d points",
                    symbol_id, dexpi_class, len(geom.coordinates)
                )

            return geom

        except Exception as exc:
            _logger.warning("Failed to load symbol for '%s': %s", dexpi_class, exc)
            return None

    def _render_svg_geometry(self, geom) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Render SVG geometry as Coin3D line set.

        Args:
            geom: CoinGeometry from SVGRenderer
        """
        if not geom.coordinates:
            self._render_fallback_box()
            return

        # Scale and center the geometry
        scale = self.SVG_SCALE
        cx, cy = geom.center

        # Transform coordinates: center and scale
        points = []
        for x, y, z in geom.coordinates:
            px = (x - cx) * scale
            py = (y - cy) * scale  # Y already flipped in SVGRenderer
            points.append((px, py, 0.0))

        # Set coordinates
        self.coords.point.setValues(0, len(points), points)

        # Set line counts for each polyline
        # line_counts contains number of vertices per polyline
        if geom.line_counts:
            self.line_set.numVertices.setValues(0, len(geom.line_counts), geom.line_counts)
        else:
            # Single polyline with all points
            self.line_set.numVertices.setValue(len(points))

    def _render_fallback_box(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Render a simple rectangle when no symbol is available."""
        size = 20.0
        # Rectangle as closed polyline (5 points)
        points = [
            (-size, -size, 0),
            (size, -size, 0),
            (size, size, 0),
            (-size, size, 0),
            (-size, -size, 0),  # Close
        ]
        self.coords.point.setValues(0, len(points), points)
        self.line_set.numVertices.setValue(5)


class PIDPortViewProvider(_BaseViewProvider):
    """View provider for connection ports (nozzles).

    Renders a small circle at the port location.
    """

    IconName = "PIDPort.svg"

    def attach(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Set up the scene graph for port visualization."""
        super().attach(vobj)

        if coin and hasattr(self, "default_mode"):
            # Transform for positioning
            self.transform = coin.SoTransform()

            # Base color (red for visibility)
            self.base_color = coin.SoBaseColor()
            self.base_color.rgb = coin.SbColor(0.8, 0.2, 0.2)  # Red

            # Use a simple sphere for now (visible as circle in 2D view)
            self.sphere = coin.SoSphere()
            self.sphere.radius = 3.0

            self.default_mode.addChild(self.transform)
            self.default_mode.addChild(self.base_color)
            self.default_mode.addChild(self.sphere)

            self._update_geometry()

            # Add to scene graph AFTER geometry is set up
            self._add_to_scene()

    def updateData(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update visuals when port properties change."""
        if prop in ("LocalX", "LocalY"):
            self._update_geometry()

    def _update_geometry(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update the port's visual geometry."""
        if not coin or not hasattr(self, "transform"):
            return

        obj = self.Object
        if not obj:
            return

        # Port position is relative to parent component
        local_x = getattr(obj, "LocalX", 0)
        local_y = getattr(obj, "LocalY", 0)

        # Get parent component position
        parent_x, parent_y = 0.0, 0.0
        # Find parent by checking Components lists
        if obj.Document:
            for doc_obj in obj.Document.Objects:
                ports = getattr(doc_obj, "Ports", []) or []
                if obj in ports:
                    if hasattr(doc_obj, "Placement"):
                        parent_x = doc_obj.Placement.Base.x
                        parent_y = doc_obj.Placement.Base.y
                    break

        self.transform.translation = coin.SbVec3f(
            parent_x + local_x,
            parent_y + local_y,
            0.1  # Slightly above component plane
        )


class PIDLineViewProvider(_BaseViewProvider):
    """View provider for piping lines.

    Renders the line as a polyline following waypoints.
    Anchors endpoints to connected ports for dynamic updates.
    """

    IconName = "PIDLine.svg"

    def attach(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Set up the scene graph for line visualization."""
        super().attach(vobj)

        if coin and hasattr(self, "default_mode"):
            # Draw style for line width
            self.draw_style = coin.SoDrawStyle()
            self.draw_style.lineWidth = 2.0

            # Base color for lines
            self.base_color = coin.SoBaseColor()
            self.base_color.rgb = coin.SbColor(0.1, 0.1, 0.1)  # Dark gray

            # Line coordinates
            self.coords = coin.SoCoordinate3()

            # Line set for polyline rendering
            self.line_set = coin.SoLineSet()

            # Build scene graph in correct order
            self.default_mode.addChild(self.draw_style)
            self.default_mode.addChild(self.base_color)
            self.default_mode.addChild(self.coords)
            self.default_mode.addChild(self.line_set)

            self._update_geometry()

            # Add to scene graph AFTER geometry is set up
            self._add_to_scene()

    def updateData(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update visuals when line properties change."""
        if prop in ("Waypoints", "FromPort", "ToPort"):
            self._update_geometry()

    def _update_geometry(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update the line's visual geometry, anchoring endpoints to ports."""
        if not coin or not hasattr(self, "coords"):
            return

        obj = self.Object
        if not obj:
            return

        waypoints = list(getattr(obj, "Waypoints", []) or [])

        # Get port world positions for endpoint anchoring
        from_port = getattr(obj, "FromPort", None)
        to_port = getattr(obj, "ToPort", None)

        start_point = self._get_port_world_position(from_port)
        end_point = self._get_port_world_position(to_port)

        # Build polyline: [start] + midpoints + [end]
        points = []

        if start_point:
            points.append(start_point)

        # Add intermediate waypoints (skip first/last if they're port positions)
        for i, wp in enumerate(waypoints):
            # Skip endpoints if we have port positions
            if i == 0 and start_point:
                continue
            if i == len(waypoints) - 1 and end_point:
                continue

            if hasattr(wp, "x"):
                points.append((wp.x, wp.y, 0))
            elif isinstance(wp, (list, tuple)) and len(wp) >= 2:
                points.append((wp[0], wp[1], 0))
            elif isinstance(wp, dict):
                points.append((wp.get("x", 0), wp.get("y", 0), 0))

        if end_point:
            points.append(end_point)

        # Fallback: if no points from anchoring, use raw waypoints
        if not points and waypoints:
            for wp in waypoints:
                if hasattr(wp, "x"):
                    points.append((wp.x, wp.y, 0))
                elif isinstance(wp, (list, tuple)) and len(wp) >= 2:
                    points.append((wp[0], wp[1], 0))
                elif isinstance(wp, dict):
                    points.append((wp.get("x", 0), wp.get("y", 0), 0))

        if len(points) >= 2:
            self.coords.point.setValues(0, len(points), points)
            self.line_set.numVertices.setValue(len(points))
        else:
            self.coords.point.setValues(0, 0, [])
            self.line_set.numVertices.setValue(0)

    def _get_port_world_position(self, port):  # pragma: no cover - FreeCAD runtime hook
        """Get port position in world coordinates.

        Args:
            port: PIDPort FreeCAD object

        Returns:
            Tuple (x, y, z) in world coordinates, or None if port invalid
        """
        if not port:
            return None

        # Get parent component by DEXPI owner ID
        owner_id = getattr(port, "DexpiOwnerId", None)
        if not owner_id:
            # No owner ID, can't calculate world position
            local_x = getattr(port, "LocalX", 0)
            local_y = getattr(port, "LocalY", 0)
            return (local_x, local_y, 0)

        # Find parent component
        parent = self._find_component_by_dexpi_id(owner_id)
        if not parent:
            local_x = getattr(port, "LocalX", 0)
            local_y = getattr(port, "LocalY", 0)
            return (local_x, local_y, 0)

        # Calculate world position: parent.Placement.Base + port.Local
        base_x, base_y = 0, 0
        if hasattr(parent, "Placement") and parent.Placement:
            base_x = parent.Placement.Base.x
            base_y = parent.Placement.Base.y
        elif hasattr(parent, "PositionX"):
            base_x = getattr(parent, "PositionX", 0)
            base_y = getattr(parent, "PositionY", 0)

        local_x = getattr(port, "LocalX", 0)
        local_y = getattr(port, "LocalY", 0)

        return (base_x + local_x, base_y + local_y, 0)

    def _find_component_by_dexpi_id(self, dexpi_id):  # pragma: no cover - FreeCAD runtime hook
        """Find a PIDComponent by its DexpiId or DexpiEquipmentId.

        Args:
            dexpi_id: DEXPI equipment ID to search for

        Returns:
            FreeCAD object if found, None otherwise
        """
        obj = self.Object
        if not obj:
            return None

        doc = obj.Document
        if not doc:
            return None

        # Search all objects in document
        for fc_obj in doc.Objects:
            if hasattr(fc_obj, "DexpiId") and fc_obj.DexpiId == dexpi_id:
                return fc_obj
            if hasattr(fc_obj, "DexpiEquipmentId") and fc_obj.DexpiEquipmentId == dexpi_id:
                return fc_obj

        return None


__all__ = [
    "PIDProjectViewProvider",
    "PIDComponentViewProvider",
    "PIDPortViewProvider",
    "PIDLineViewProvider",
]
