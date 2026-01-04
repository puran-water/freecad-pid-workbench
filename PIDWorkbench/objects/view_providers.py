"""View providers for PIDWorkbench scripted objects.

These view providers handle the visual representation of P&ID objects
in the FreeCAD 3D view. They use Coin3D (pivy) for 2D drawing.

FreeCAD Best Practices:
- attach(): Set up the scene graph root node
- updateData(): React to property changes on the model object
- onChanged(): React to view property changes
- onDocumentRestored(): Restore view provider after document load
- getDisplayModes(): Return list of available display modes
- setDisplayMode(): Set the current display mode
"""
from __future__ import annotations

from typing import Any, List, Optional

from .. import freecad_available, gui_available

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
        Creates the Coin3D root node and display modes.
        """
        self.Object = vobj.Object if hasattr(vobj, "Object") else None
        self.ViewObject = vobj

        # Create root separator for this object's geometry
        if coin:
            self.switch = coin.SoSwitch()
            self.switch.whichChild = coin.SO_SWITCH_ALL

            # Default display mode: simple geometry
            self.default_mode = coin.SoSeparator()
            self.switch.addChild(self.default_mode)

            # Add to view object's root
            vobj.RootNode.addChild(self.switch)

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
        """
        pass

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

    Renders a simple 2D symbol representation in the 3D view.
    """

    IconName = "PIDComponent.svg"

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
            # Create a simple box representation for the component
            self.coords = coin.SoCoordinate3()
            self.face_set = coin.SoFaceSet()

            # Material for coloring
            self.material = coin.SoMaterial()
            self.material.diffuseColor = coin.SbColor(0.2, 0.6, 0.8)  # Light blue

            # Transform for positioning
            self.transform = coin.SoTransform()

            # Build scene graph
            self.default_mode.addChild(self.transform)
            self.default_mode.addChild(self.material)
            self.default_mode.addChild(self.coords)
            self.default_mode.addChild(self.face_set)

            # Initial geometry
            self._update_geometry()

    def updateData(self, obj, prop: str) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update visuals when component properties change."""
        if prop in ("Placement", "PositionX", "PositionY", "Rotation"):
            self._update_geometry()

    def _update_geometry(self) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Update the component's visual geometry."""
        if not coin or not hasattr(self, "coords"):
            return

        obj = self.Object
        if not obj:
            return

        # Get position from Placement or individual properties
        x, y = 0.0, 0.0
        if hasattr(obj, "Placement"):
            x = obj.Placement.Base.x
            y = obj.Placement.Base.y
        elif hasattr(obj, "PositionX"):
            x = getattr(obj, "PositionX", 0)
            y = getattr(obj, "PositionY", 0)

        # Update transform
        self.transform.translation = coin.SbVec3f(x, y, 0)

        rotation = getattr(obj, "Rotation", 0)
        if rotation:
            self.transform.rotation.setValue(coin.SbVec3f(0, 0, 1), rotation * 3.14159 / 180)

        # Create a simple rectangle (40x40 units) centered at origin
        size = 20.0
        points = [
            (-size, -size, 0),
            (size, -size, 0),
            (size, size, 0),
            (-size, size, 0),
        ]
        self.coords.point.setValues(0, len(points), points)
        self.face_set.numVertices.setValue(4)


class PIDPortViewProvider(_BaseViewProvider):
    """View provider for connection ports (nozzles).

    Renders a small circle at the port location.
    """

    IconName = "PIDPort.svg"

    def attach(self, vobj) -> None:  # pragma: no cover - FreeCAD runtime hook
        """Set up the scene graph for port visualization."""
        super().attach(vobj)

        if coin and hasattr(self, "default_mode"):
            # Create a small circle for the port
            self.transform = coin.SoTransform()
            self.material = coin.SoMaterial()
            self.material.diffuseColor = coin.SbColor(0.8, 0.2, 0.2)  # Red

            # Use a simple sphere for now (visible as circle in 2D view)
            self.sphere = coin.SoSphere()
            self.sphere.radius = 3.0

            self.default_mode.addChild(self.transform)
            self.default_mode.addChild(self.material)
            self.default_mode.addChild(self.sphere)

            self._update_geometry()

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
            # Line coordinates
            self.coords = coin.SoCoordinate3()

            # Line set for polyline rendering
            self.line_set = coin.SoLineSet()

            # Material and style
            self.material = coin.SoMaterial()
            self.material.diffuseColor = coin.SbColor(0.1, 0.1, 0.1)  # Dark gray

            self.draw_style = coin.SoDrawStyle()
            self.draw_style.lineWidth = 2.0

            self.default_mode.addChild(self.material)
            self.default_mode.addChild(self.draw_style)
            self.default_mode.addChild(self.coords)
            self.default_mode.addChild(self.line_set)

            self._update_geometry()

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
