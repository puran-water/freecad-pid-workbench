"""Command to connect two PID ports with a piping line.

This command:
1. Takes two selected ports
2. Creates a piping connection in DexpiJson
3. Creates a PIDLine linking the ports
4. Generates initial waypoints (straight line)
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Dict, List, Optional, Tuple

from .. import freecad_available, gui_available, get_icon_path

_logger = logging.getLogger(__name__)


class PortConnector:
    """Connect ports with piping lines.

    Handles:
    - DexpiJson topology updates
    - PIDLine creation
    - Waypoint generation
    """

    def connect_ports(
        self,
        project: Any,
        from_port: Any,
        to_port: Any,
        line_number: Optional[str] = None,
    ) -> Optional[Any]:
        """Connect two ports with a piping line.

        Args:
            project: FreeCAD PIDProject object
            from_port: Source PIDPort object
            to_port: Target PIDPort object
            line_number: Optional line number (auto-generated if not provided)

        Returns:
            Created PIDLine object, or None if failed
        """
        if not freecad_available():
            _logger.error("FreeCAD not available")
            return None

        import FreeCAD as App

        doc = project.Document

        # Start document transaction for undo/redo support
        doc.openTransaction("Connect Ports")
        transaction_open = True

        try:
            result = self._do_connect_ports(
                project, from_port, to_port, line_number, doc
            )
            doc.commitTransaction()
            transaction_open = False
            return result
        except Exception:
            if transaction_open:
                doc.abortTransaction()
            raise

    def _do_connect_ports(
        self,
        project: Any,
        from_port: Any,
        to_port: Any,
        line_number: str,
        doc: Any,
    ) -> Optional[Any]:
        """Internal method that performs the actual connection."""
        import FreeCAD as App

        # Get port node IDs
        from_node_id = getattr(from_port, "DexpiNodeId", None)
        to_node_id = getattr(to_port, "DexpiNodeId", None)

        if not from_node_id or not to_node_id:
            _logger.error("Ports missing DexpiNodeId")
            return None

        # Generate IDs
        segment_id = str(uuid.uuid4())
        connection_id = str(uuid.uuid4())

        # Generate line number if not provided
        if not line_number:
            line_number = self._generate_line_number(project)

        # Update DexpiJson model
        dexpi_json = getattr(project, "DexpiJson", None) or "{}"
        try:
            model = json.loads(dexpi_json)
        except json.JSONDecodeError:
            model = {"equipment": [], "connections": [], "metadata": {}}

        # Create connection entry - include both segment_id and connection_id
        connection_entry = {
            "id": segment_id,
            "connection_id": connection_id,  # Unique connection identifier for CenterLines keying
            "tag": line_number,
            "source": from_node_id,
            "target": to_node_id,
            "waypoints": [],
            "attributes": {
                "lineNumber": line_number,
            },
        }

        if "connections" not in model:
            model["connections"] = []
        model["connections"].append(connection_entry)

        # Update project DexpiJson
        project.DexpiJson = json.dumps(model, indent=2)

        # Calculate waypoints
        waypoints = self._calculate_waypoints(from_port, to_port)

        # Create FreeCAD PIDLine
        from ..objects import make_pid_line

        line = make_pid_line(doc)
        line.SegmentId = segment_id
        line.LineNumber = line_number
        line.FromPort = from_port
        line.ToPort = to_port
        line.Label = f"{line_number}: {from_port.Label} → {to_port.Label}"

        # Set topology IDs for round-trip fidelity
        if hasattr(line, "DexpiConnectionId"):
            line.DexpiConnectionId = connection_id
        if hasattr(line, "FromNodeId"):
            line.FromNodeId = from_node_id
        if hasattr(line, "ToNodeId"):
            line.ToNodeId = to_node_id

        # Set waypoints if property exists
        if hasattr(line, "Waypoints"):
            line.Waypoints = waypoints

        # Mark ports as connected
        if hasattr(from_port, "ConnectedTo"):
            from_port.ConnectedTo = to_port
        if hasattr(to_port, "ConnectedTo"):
            to_port.ConnectedTo = from_port

        # Add to project Lines list
        lines = list(getattr(project, "Lines", []) or [])
        lines.append(line)
        project.Lines = lines

        _logger.info(
            "Connected %s to %s with line %s",
            from_port.Label, to_port.Label, line_number
        )

        return line

    def _generate_line_number(self, project: Any) -> str:
        """Generate a unique line number."""
        max_num = 0
        dexpi_json = getattr(project, "DexpiJson", None) or "{}"
        try:
            model = json.loads(dexpi_json)
            for conn in model.get("connections", []):
                tag = conn.get("tag", "")
                if tag.startswith("L-"):
                    try:
                        num = int(tag.split("-")[-1])
                        max_num = max(max_num, num)
                    except ValueError:
                        pass
        except json.JSONDecodeError:
            pass

        return f"L-{max_num + 1:03d}"

    def _calculate_waypoints(
        self, from_port: Any, to_port: Any
    ) -> List[Any]:
        """Calculate waypoints for a connection.

        For now, creates a simple straight line or L-shaped route.
        """
        try:
            import FreeCAD as App

            # Get port world positions
            from_pos = self._get_port_world_position(from_port)
            to_pos = self._get_port_world_position(to_port)

            # Create waypoints as FreeCAD Vectors
            waypoints = [
                App.Vector(from_pos[0], from_pos[1], 0),
                App.Vector(to_pos[0], to_pos[1], 0),
            ]

            # If ports are not aligned, add a bend point for orthogonal routing
            dx = abs(to_pos[0] - from_pos[0])
            dy = abs(to_pos[1] - from_pos[1])

            if dx > 10 and dy > 10:
                # Add midpoint for L-shaped route
                mid_x = from_pos[0] + (to_pos[0] - from_pos[0]) / 2
                waypoints = [
                    App.Vector(from_pos[0], from_pos[1], 0),
                    App.Vector(mid_x, from_pos[1], 0),
                    App.Vector(mid_x, to_pos[1], 0),
                    App.Vector(to_pos[0], to_pos[1], 0),
                ]

            return waypoints

        except Exception as e:
            _logger.warning("Failed to calculate waypoints: %s", e)
            return []

    def _get_port_world_position(self, port: Any) -> Tuple[float, float]:
        """Get the world position of a port."""
        local_x = getattr(port, "LocalX", 0)
        local_y = getattr(port, "LocalY", 0)

        # Find parent component
        parent = None
        for obj in port.Document.Objects:
            if hasattr(obj, "Ports"):
                ports = getattr(obj, "Ports", []) or []
                if port in ports:
                    parent = obj
                    break

        if parent and hasattr(parent, "Placement"):
            base = parent.Placement.Base
            return (base.x + local_x, base.y + local_y)

        return (local_x, local_y)


class PIDConnectCommand:
    """FreeCAD command: Connect Ports"""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Connect Ports",
            "ToolTip": "Create a piping line between two selected ports",
            "Pixmap": get_icon_path("PIDConnect.svg"),
        }

    def IsActive(self):  # pragma: no cover - FreeCAD runtime hook
        """Return True only if exactly 2 valid ports are selected.

        FreeCAD Best Practice: Commands should only be active when they can
        meaningfully execute. For Connect, that means having exactly 2 ports
        selected that have DexpiNodeId properties.
        """
        if not (freecad_available() and gui_available()):
            return False
        import FreeCAD as App
        import FreeCADGui as Gui

        doc = App.ActiveDocument
        if not doc:
            return False

        # Check for PIDProject
        if not any(hasattr(o, "DexpiJson") for o in doc.Objects):
            return False

        # Require exactly 2 ports selected
        sel = Gui.Selection.getSelection()
        ports = [o for o in sel if hasattr(o, "DexpiNodeId")]
        return len(ports) == 2

    def Activated(self):  # pragma: no cover - FreeCAD runtime hook
        if not (freecad_available() and gui_available()):
            return

        import FreeCAD as App
        import FreeCADGui as Gui
        from PySide import QtGui

        doc = App.ActiveDocument
        if not doc:
            return

        # Find PIDProject
        project = next(
            (o for o in doc.Objects if hasattr(o, "DexpiJson")), None
        )
        if not project:
            QtGui.QMessageBox.warning(
                None,
                "PIDWorkbench",
                "No PIDProject found.\n\n"
                "Create or import a P&ID project first.",
            )
            return

        # Get selected objects
        sel = Gui.Selection.getSelection()
        ports = [o for o in sel if hasattr(o, "DexpiNodeId")]

        if len(ports) != 2:
            QtGui.QMessageBox.warning(
                None,
                "PIDWorkbench",
                "Select exactly two ports to connect.\n\n"
                "Ports are the connection points on equipment.\n"
                "They have a DexpiNodeId property.",
            )
            return

        from_port, to_port = ports[0], ports[1]

        # Check if already connected
        existing_to = getattr(from_port, "ConnectedTo", None)
        if existing_to == to_port:
            QtGui.QMessageBox.warning(
                None,
                "PIDWorkbench",
                f"These ports are already connected.",
            )
            return

        # Ask for line number
        suggested_line = PortConnector()._generate_line_number(project)
        line_number, ok = QtGui.QInputDialog.getText(
            None,
            "Line Number",
            f"Enter line number for connection\n"
            f"{from_port.Label} → {to_port.Label}:",
            text=suggested_line,
        )
        if not ok:
            return

        line_number = line_number.strip() or suggested_line

        # Connect
        try:
            connector = PortConnector()
            line = connector.connect_ports(
                project, from_port, to_port, line_number
            )
            if line:
                doc.recompute()
                QtGui.QMessageBox.information(
                    None,
                    "Connected",
                    f"Created connection {line_number}",
                )
        except Exception as e:
            _logger.exception("Failed to connect ports")
            QtGui.QMessageBox.critical(
                None,
                "Error",
                f"Failed to connect ports:\n\n{e}",
            )
