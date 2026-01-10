"""Command to add a PID component using the symbol backend.

This command:
1. Shows the component library organized by category
2. Asks for a tag name
3. Creates a PIDComponent with associated ports
4. Updates the PIDProject.DexpiJson to include the new equipment
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from .. import freecad_available, gui_available, get_icon_path
from ..backend.symbol_backend import SymbolBackend

_logger = logging.getLogger(__name__)


class ComponentAdder:
    """Add components to a P&ID project.

    Handles:
    - Symbol lookup and validation
    - DexpiJson model updates
    - FreeCAD object creation
    """

    def __init__(self) -> None:
        self.symbol_backend = SymbolBackend()

    def get_component_library(self) -> Dict[str, List[Dict[str, Any]]]:
        """Get the component library organized by category."""
        return self.symbol_backend.get_component_library()

    def add_component(
        self,
        project: Any,
        dexpi_class: str,
        tag_name: str,
        position: tuple = (0, 0),
    ) -> Optional[Any]:
        """Add a component to the project.

        Args:
            project: FreeCAD PIDProject object
            dexpi_class: DEXPI class name (e.g., 'CentrifugalPump')
            tag_name: Equipment tag (e.g., 'P-101')
            position: Initial (x, y) position

        Returns:
            Created PIDComponent object, or None if failed
        """
        if not freecad_available():
            _logger.error("FreeCAD not available")
            return None

        import FreeCAD as App

        doc = project.Document

        # Start document transaction for undo/redo support
        doc.openTransaction(f"Add Component {tag_name}")
        transaction_open = True

        try:
            result = self._do_add_component(
                project, dexpi_class, tag_name, position, doc
            )
            doc.commitTransaction()
            transaction_open = False
            return result
        except Exception:
            if transaction_open:
                doc.abortTransaction()
            raise

    def _do_add_component(
        self,
        project: Any,
        dexpi_class: str,
        tag_name: str,
        position: tuple,
        doc: Any,
    ) -> Optional[Any]:
        """Internal method that performs the actual component addition."""
        import FreeCAD as App

        # Get symbol info
        symbol_info = self.symbol_backend.get_symbol_for_class(dexpi_class)
        if not symbol_info:
            _logger.warning("No symbol found for class %s", dexpi_class)

        # Generate unique ID for new equipment
        equipment_id = str(uuid.uuid4())

        # Update DexpiJson model
        dexpi_json = getattr(project, "DexpiJson", None) or "{}"
        try:
            model = json.loads(dexpi_json)
        except json.JSONDecodeError:
            model = {"equipment": [], "connections": [], "metadata": {}}

        # Add equipment to model
        nozzle_ids = []
        ports = symbol_info.get("ports", []) if symbol_info else []
        for port in ports:
            nozzle_id = str(uuid.uuid4())
            nozzle_ids.append({
                "id": nozzle_id,
                "tag": port.get("id", ""),
                "direction": port.get("direction", "bidirectional"),
                "x": port.get("x", 0),
                "y": port.get("y", 0),
            })

        equipment_entry = {
            "id": equipment_id,
            "tag": tag_name,
            "type": dexpi_class,
            "x": position[0],
            "y": position[1],
            "nozzles": nozzle_ids,
            "attributes": {},
        }

        if "equipment" not in model:
            model["equipment"] = []
        model["equipment"].append(equipment_entry)

        # Update project DexpiJson
        project.DexpiJson = json.dumps(model, indent=2)

        # Create FreeCAD PIDComponent
        from ..objects import make_pid_component, make_pid_port

        component = make_pid_component(doc)
        component.DexpiId = equipment_id
        component.DexpiClass = dexpi_class
        component.TagName = tag_name
        component.SymbolId = symbol_info.get("id", "") if symbol_info else ""
        component.Label = tag_name

        # Set position
        component.Placement.Base.x = position[0]
        component.Placement.Base.y = position[1]

        # Create ports with full topology metadata
        created_ports = []
        for idx, nozzle in enumerate(nozzle_ids):
            port = make_pid_port(doc)
            port.DexpiNodeId = nozzle["id"]
            port.Label = f"{tag_name}.{nozzle['tag']}"
            port.LocalX = nozzle["x"]
            port.LocalY = nozzle["y"]
            port.Direction = nozzle["direction"]

            # Set port ownership and indexing for topology tracking
            if hasattr(port, "DexpiOwnerId"):
                port.DexpiOwnerId = equipment_id
            if hasattr(port, "PortIndex"):
                port.PortIndex = idx
            if hasattr(port, "PortTag"):
                port.PortTag = nozzle["tag"]

            # Set port kind based on direction
            if hasattr(port, "PortKind"):
                direction = nozzle["direction"].lower()
                if "inlet" in direction or direction == "in":
                    port.PortKind = "inlet"
                elif "outlet" in direction or direction == "out":
                    port.PortKind = "outlet"
                else:
                    port.PortKind = "bidirectional"

            created_ports.append(port)

        # Link ports to component
        if hasattr(component, "Ports"):
            component.Ports = created_ports

        # Add to project Components list
        components = list(getattr(project, "Components", []) or [])
        components.append(component)
        project.Components = components

        _logger.info(
            "Added component %s (%s) with %d ports",
            tag_name, dexpi_class, len(created_ports)
        )

        return component


class PIDAddComponentCommand:
    """FreeCAD command: Add Component"""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Add Component...",
            "ToolTip": "Insert a component from the symbol library",
            "Pixmap": get_icon_path("PIDAddComponent.svg"),
        }

    def IsActive(self):  # pragma: no cover - FreeCAD runtime hook
        if not freecad_available():
            return False
        import FreeCAD as App

        doc = App.ActiveDocument
        if not doc:
            return False
        # Check for PIDProject
        return any(hasattr(o, "DexpiJson") for o in doc.Objects)

    def Activated(self):  # pragma: no cover - FreeCAD runtime hook
        if not (freecad_available() and gui_available()):
            return

        import FreeCAD as App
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

        adder = ComponentAdder()
        library = adder.get_component_library()

        # Build category -> class list for selection
        all_items = []
        for category, items in library.items():
            for item in items:
                class_name = item.get("class", "Unknown")
                name = item.get("name", class_name)
                all_items.append(f"{category}: {name} ({class_name})")

        if not all_items:
            QtGui.QMessageBox.warning(
                None,
                "PIDWorkbench",
                "No components available in library.",
            )
            return

        # Select component type
        selected, ok = QtGui.QInputDialog.getItem(
            None,
            "Add Component",
            "Select component type:",
            all_items,
            0,
            False,
        )
        if not ok:
            return

        # Extract class name from selection
        # Format: "Category: Name (ClassName)"
        dexpi_class = selected.split("(")[-1].rstrip(")")

        # Get tag name
        tag_name, ok = QtGui.QInputDialog.getText(
            None,
            "Tag Name",
            f"Enter tag name for {dexpi_class}:",
            text=self._suggest_tag_name(dexpi_class, project),
        )
        if not ok or not tag_name.strip():
            return

        tag_name = tag_name.strip()

        # Get position (use view center or 0,0)
        position = self._get_view_center()

        # Add component
        try:
            component = adder.add_component(
                project, dexpi_class, tag_name, position
            )
            if component:
                doc.recompute()
                QtGui.QMessageBox.information(
                    None,
                    "Component Added",
                    f"Added {tag_name} ({dexpi_class})",
                )
        except Exception as e:
            _logger.exception("Failed to add component")
            QtGui.QMessageBox.critical(
                None,
                "Error",
                f"Failed to add component:\n\n{e}",
            )

    def _suggest_tag_name(self, dexpi_class: str, project: Any) -> str:
        """Suggest a tag name based on class and existing tags."""
        # Common tag prefixes
        prefix_map = {
            "CentrifugalPump": "P",
            "Pump": "P",
            "ReciprocatingPump": "P",
            "Tank": "TK",
            "Vessel": "V",
            "HeatExchanger": "E",
            "TubularHeatExchanger": "E",
            "PlateHeatExchanger": "E",
            "ProcessColumn": "C",
            "Reactor": "R",
            "Compressor": "K",
            "Filter": "F",
            "Separator": "S",
            "Mixer": "M",
            "BallValve": "XV",
            "GateValve": "XV",
            "GlobeValve": "XV",
            "CheckValve": "XV",
            "ButterflyValve": "XV",
            "ControlValve": "FV",
            "Transmitter": "IT",
        }

        prefix = prefix_map.get(dexpi_class, "EQ")

        # Find highest existing number for this prefix
        max_num = 0
        dexpi_json = getattr(project, "DexpiJson", None) or "{}"
        try:
            model = json.loads(dexpi_json)
            for equip in model.get("equipment", []):
                tag = equip.get("tag", "")
                if tag.startswith(prefix + "-"):
                    try:
                        num = int(tag.split("-")[-1])
                        max_num = max(max_num, num)
                    except ValueError:
                        pass
        except json.JSONDecodeError:
            pass

        return f"{prefix}-{max_num + 101}"

    def _get_view_center(self) -> tuple:
        """Get the center of the current view, or (0, 0)."""
        try:
            import FreeCADGui as Gui

            view = Gui.ActiveDocument.ActiveView
            if view:
                # Try to get view center
                camera = view.getCameraNode()
                if camera:
                    # Return approximate center
                    return (100, 100)
        except Exception:
            pass
        return (0, 0)
