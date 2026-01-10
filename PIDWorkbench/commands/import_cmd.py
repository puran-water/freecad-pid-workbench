"""Command for importing DEXPI models into FreeCAD.

Supports both DEXPI JSON and Proteus XML 4.2 formats.
Creates FreeCAD objects (PIDProject, PIDComponent, PIDPort, PIDLine) from model data.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import freecad_available, gui_available, get_icon_path
from ..backend.dexpi_backend import DexpiBackend
from ..backend.layout_backend import LayoutBackend
from ..backend.symbol_backend import SymbolBackend
from ..objects import (
    make_pid_project,
    make_pid_component,
    make_pid_port,
    make_pid_line,
)

_logger = logging.getLogger(__name__)


class PIDImportCommand:
    """FreeCAD command: Import DEXPI model (JSON or XML)."""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Import DEXPI",
            "ToolTip": "Import a DEXPI P&ID from JSON or Proteus XML",
            "Pixmap": get_icon_path("PIDImport.svg"),
        }

    def IsActive(self):  # pragma: no cover - FreeCAD runtime hook
        return True

    def Activated(self):  # pragma: no cover - FreeCAD runtime hook
        """Execute the import command."""
        if not (freecad_available() and gui_available()):
            return
        import FreeCAD as App  # type: ignore
        import FreeCADGui as Gui  # type: ignore
        from PySide import QtGui

        # File dialog with multiple format support
        filename, _ = QtGui.QFileDialog.getOpenFileName(
            None,
            "Select DEXPI File",
            "",
            "DEXPI Files (*.json *.xml);;DEXPI JSON (*.json);;Proteus XML (*.xml);;All files (*)",
        )
        if not filename:
            return

        try:
            # Create or use active document
            doc = App.ActiveDocument or App.newDocument("PID")

            # Import the model
            importer = DexpiImporter(doc)
            project = importer.import_file(Path(filename))

            if project:
                doc.recompute()
                Gui.SendMsgToActiveView("ViewFit")
                App.Console.PrintMessage(f"Imported P&ID from {filename}\n")
            else:
                App.Console.PrintError(f"Failed to import {filename}\n")

        except Exception as exc:
            _logger.exception("Import failed")
            App.Console.PrintError(f"Import error: {exc}\n")


class DexpiImporter:
    """Orchestrates DEXPI model import into FreeCAD objects.

    Flow:
        1. Load DEXPI model from file (JSON or XML)
        2. Compute layout positions (ELK or spring fallback)
        3. Create PIDProject with DexpiJson
        4. Create PIDComponent for each equipment
        5. Create PIDPort for each nozzle
        6. Create PIDLine for each piping segment
    """

    def __init__(self, doc) -> None:
        self.doc = doc
        self.dexpi_backend = DexpiBackend()
        self.layout_backend = LayoutBackend()
        self.symbol_backend = SymbolBackend()

        # Mapping from DEXPI IDs to FreeCAD objects
        self._equipment_map: Dict[str, Any] = {}
        self._port_map: Dict[str, Any] = {}

    def import_file(self, path: Path) -> Optional[Any]:
        """Import a DEXPI file and create FreeCAD objects.

        Args:
            path: Path to DEXPI JSON or Proteus XML file

        Returns:
            PIDProject object if successful, None otherwise
        """
        # Load model based on file extension
        suffix = path.suffix.lower()
        if suffix == ".xml":
            model = self.dexpi_backend.load_from_xml(path)
        else:
            model = self.dexpi_backend.load_from_file(path)

        if not model:
            _logger.error("Failed to load DEXPI model from %s", path)
            return None

        return self._build_freecad_objects(model)

    def _build_freecad_objects(self, model: Dict[str, Any]) -> Optional[Any]:
        """Create FreeCAD objects from DEXPI model data.

        Args:
            model: DEXPI model dictionary

        Returns:
            PIDProject object
        """
        # Start document transaction for undo/redo support
        project_name = model.get("metadata", {}).get("project_name", "Import")
        self.doc.openTransaction(f"Import {project_name}")
        transaction_open = True

        try:
            result = self._do_build_freecad_objects(model)
            self.doc.commitTransaction()
            transaction_open = False
            return result
        except Exception:
            if transaction_open:
                self.doc.abortTransaction()
            raise

    def _do_build_freecad_objects(self, model: Dict[str, Any]) -> Optional[Any]:
        """Internal method that performs the actual FreeCAD object creation."""
        # Create the project container
        project = make_pid_project(self.doc)
        project.DexpiJson = json.dumps(model, indent=2)

        # Extract metadata and version info
        if "metadata" in model:
            meta = model["metadata"]
            if hasattr(project, "ProjectName") and "project_name" in meta:
                project.ProjectName = meta.get("project_name", "")
            if hasattr(project, "DrawingNumber") and "drawing_number" in meta:
                project.DrawingNumber = meta.get("drawing_number", "")
            # Store version info
            if hasattr(project, "DexpiFormatVersion"):
                project.DexpiFormatVersion = meta.get("dexpi_version", "1.3")
            if hasattr(project, "ProteusSchemaVersion"):
                project.ProteusSchemaVersion = meta.get("proteus_version", "4.2")
            if hasattr(project, "SymbolLibrary"):
                project.SymbolLibrary = meta.get("symbol_library", "")
            # Store extra attributes for round-trip
            if hasattr(project, "XmlExtras"):
                extras = {k: v for k, v in meta.items()
                          if k not in ("project_name", "drawing_number", "dexpi_version",
                                       "proteus_version", "symbol_library")}
                if extras:
                    project.XmlExtras = json.dumps(extras)

        # Compute layout positions
        layout = self.layout_backend.compute_layout(model)

        # Create equipment/components
        equipment_list = model.get("equipment", [])
        components = []
        for equip in equipment_list:
            component = self._create_component(equip, layout)
            if component:
                components.append(component)

        # Link components to project
        if hasattr(project, "Components"):
            project.Components = components

        # Create piping lines
        connections = model.get("connections", [])
        lines = []
        for conn in connections:
            line = self._create_line(conn, layout)
            if line:
                lines.append(line)

        # Link lines to project
        if hasattr(project, "Lines"):
            project.Lines = lines

        return project

    def _create_component(
        self, equip: Dict[str, Any], layout: Dict[str, Any]
    ) -> Optional[Any]:
        """Create a PIDComponent from equipment data.

        Args:
            equip: Equipment dictionary with id, tag, type, nozzles
            layout: Layout positions dictionary

        Returns:
            PIDComponent object
        """
        equip_id = equip.get("id", "")
        tag_name = equip.get("tag", equip.get("tag_name", f"EQ-{equip_id[:8]}"))
        equip_type = equip.get("type", equip.get("class", "Equipment"))

        # Create component
        component = make_pid_component(self.doc, tag_name)
        component.DexpiId = equip_id
        component.TagName = tag_name

        # Set DEXPI class (critical for round-trip fidelity)
        if hasattr(component, "DexpiClass"):
            component.DexpiClass = equip_type

        # Set symbol info (persist for rendering)
        symbol_info = self.symbol_backend.get_symbol_for_class(equip_type)
        if symbol_info:
            component.SymbolId = symbol_info.get("id", "")

        # Apply layout position - set both Placement.Base and PositionX/Y for consistency
        positions = layout.get("positions", {})
        if equip_id in positions:
            pos = positions[equip_id]
            x = float(pos.get("x", 0))
            y = float(pos.get("y", 0))
            rot = float(pos.get("rotation", 0))

            # Set individual properties for backwards compatibility
            component.PositionX = x
            component.PositionY = y
            if hasattr(component, "Rotation"):
                component.Rotation = rot

            # Also set Placement.Base for export round-trip fidelity
            if freecad_available() and hasattr(component, "Placement"):
                import FreeCAD as App
                component.Placement.Base = App.Vector(x, y, 0)
                if rot != 0:
                    # Set rotation around Z axis
                    component.Placement.Rotation = App.Rotation(App.Vector(0, 0, 1), rot)

        # Store extra DEXPI attributes for round-trip
        if hasattr(component, "MetaJson"):
            attrs = equip.get("attributes", {})
            # Include any non-standard fields
            meta = {k: v for k, v in equip.items()
                    if k not in ("id", "tag", "type", "class", "nozzles", "x", "y", "attributes")}
            meta.update(attrs)
            if meta:
                component.MetaJson = json.dumps(meta)

        # Store for port/line reference
        self._equipment_map[equip_id] = component

        # Create ports from nozzles
        nozzles = equip.get("nozzles", [])
        ports = []
        for idx, nozzle in enumerate(nozzles):
            port = self._create_port(nozzle, component, equip_id, idx, layout)
            if port:
                ports.append(port)

        if hasattr(component, "Ports"):
            component.Ports = ports

        return component

    def _create_port(
        self,
        nozzle: Dict[str, Any],
        parent_component: Any,
        owner_id: str,
        port_index: int,
        layout: Dict[str, Any],
    ) -> Optional[Any]:
        """Create a PIDPort from nozzle data.

        Args:
            nozzle: Nozzle dictionary with id, tag, position
            parent_component: Parent PIDComponent object
            owner_id: DEXPI ID of parent equipment
            port_index: Index in parent's nozzles array
            layout: Layout positions dictionary

        Returns:
            PIDPort object
        """
        nozzle_id = nozzle.get("id", "")
        tag_name = nozzle.get("tag", nozzle.get("tag_name", f"N-{nozzle_id[:8]}"))

        # Create port
        port = make_pid_port(self.doc, tag_name)
        port.DexpiNodeId = nozzle_id

        # Set owner reference (critical for topology tracking)
        if hasattr(port, "DexpiOwnerId"):
            port.DexpiOwnerId = owner_id

        # Set port tag
        if hasattr(port, "PortTag"):
            port.PortTag = tag_name

        # Set port index in parent's nozzles array
        if hasattr(port, "PortIndex"):
            port.PortIndex = port_index

        # Set port kind (flow direction)
        direction = nozzle.get("direction", nozzle.get("type", ""))
        port_kind = "bidirectional"  # default
        if direction:
            direction_lower = direction.lower()
            if "inlet" in direction_lower or "in" == direction_lower:
                port_kind = "inlet"
            elif "outlet" in direction_lower or "out" == direction_lower:
                port_kind = "outlet"
        if hasattr(port, "PortKind"):
            port.PortKind = port_kind
        if hasattr(port, "Direction"):
            port.Direction = direction

        # Set local position relative to component
        # Handle coordinate conversion based on data source:
        # - If local_x/local_y provided explicitly, use them directly
        # - If _absolute_coords flag set (from XML parser), convert to local
        # - Otherwise assume x/y are already local (from pyDEXPI)
        if "local_x" in nozzle or "local_y" in nozzle:
            # Explicit local coordinates provided
            port.LocalX = float(nozzle.get("local_x", 0))
            port.LocalY = float(nozzle.get("local_y", 0))
        elif nozzle.get("_absolute_coords", False):
            # Convert absolute coordinates to local by subtracting parent position
            parent_x = getattr(parent_component, "PositionX", 0)
            parent_y = getattr(parent_component, "PositionY", 0)
            port.LocalX = float(nozzle.get("x", 0)) - parent_x
            port.LocalY = float(nozzle.get("y", 0)) - parent_y
        else:
            # Default: assume x/y are local (e.g., from pyDEXPI model)
            port.LocalX = float(nozzle.get("x", 0))
            port.LocalY = float(nozzle.get("y", 0))

        # Store extra attributes for round-trip
        if hasattr(port, "MetaJson"):
            meta = {k: v for k, v in nozzle.items()
                    if k not in ("id", "tag", "x", "y", "local_x", "local_y",
                                 "direction", "type", "_absolute_coords")}
            if meta:
                port.MetaJson = json.dumps(meta)

        # Store for line reference
        self._port_map[nozzle_id] = port

        return port

    def _create_line(
        self, conn: Dict[str, Any], layout: Dict[str, Any]
    ) -> Optional[Any]:
        """Create a PIDLine from connection data.

        Args:
            conn: Connection dictionary with id, source, target, waypoints
            layout: Layout positions with edge routes

        Returns:
            PIDLine object
        """
        conn_id = conn.get("id", "")
        line_number = conn.get("line_number", conn.get("tag", f"L-{conn_id[:8]}"))

        # Create line
        line = make_pid_line(self.doc, line_number)
        line.SegmentId = conn_id

        # Set DexpiConnectionId (critical for CenterLines keying in export)
        if hasattr(line, "DexpiConnectionId"):
            line.DexpiConnectionId = conn_id

        if hasattr(line, "LineNumber"):
            line.LineNumber = line_number

        # Link source/target ports and store node IDs
        source_id = conn.get("source", conn.get("from", ""))
        target_id = conn.get("target", conn.get("to", ""))

        # Store node IDs directly (for topology tracking without port lookup)
        if hasattr(line, "FromNodeId"):
            line.FromNodeId = source_id
        if hasattr(line, "ToNodeId"):
            line.ToNodeId = target_id

        # Link FreeCAD port objects
        if source_id in self._port_map:
            line.FromPort = self._port_map[source_id]
        if target_id in self._port_map:
            line.ToPort = self._port_map[target_id]

        # Set piping specs if available
        attrs = conn.get("attributes", {})
        if hasattr(line, "PipeClass"):
            line.PipeClass = attrs.get("pipe_class", attrs.get("spec", ""))
        if hasattr(line, "NominalDiameter"):
            nd = attrs.get("nominal_diameter", attrs.get("diameter", 0))
            if nd:
                try:
                    line.NominalDiameter = float(nd)
                except (ValueError, TypeError):
                    pass

        # Set line style if specified
        if hasattr(line, "LineStyle"):
            line.LineStyle = attrs.get("line_style", "solid")

        # Store extra attributes for round-trip
        if hasattr(line, "MetaJson"):
            meta = {k: v for k, v in conn.items()
                    if k not in ("id", "tag", "line_number", "source", "target", "from", "to",
                                 "waypoints", "attributes")}
            meta.update({k: v for k, v in attrs.items()
                         if k not in ("pipe_class", "spec", "nominal_diameter", "diameter", "line_style")})
            if meta:
                line.MetaJson = json.dumps(meta)

        # Set waypoints from layout
        edges = layout.get("edges", {})
        if conn_id in edges:
            edge_route = edges[conn_id]
            waypoints = edge_route.get("waypoints", [])
            if waypoints and hasattr(line, "Waypoints"):
                # Convert to FreeCAD vectors if available
                if freecad_available():
                    import FreeCAD as App
                    line.Waypoints = [
                        App.Vector(wp.get("x", 0), wp.get("y", 0), 0)
                        for wp in waypoints
                    ]

        return line


# Export command class for registration
COMMAND_CLASS = PIDImportCommand
