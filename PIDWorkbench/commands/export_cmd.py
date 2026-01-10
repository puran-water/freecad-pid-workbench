"""Command for exporting the active PIDProject to DEXPI JSON or Proteus XML.

FAIL LOUDLY PHILOSOPHY:
- If no PIDProject is found, show clear error message
- If export fails, show details about what went wrong
- Proteus XML export requires pydexpi + lxml - explain if missing

LAYOUT PRESERVATION:
- Extracts LayoutMetadata from FreeCAD objects
- Passes LayoutMetadata to ProteusSerializer for CenterLines
- Connection IDs (DexpiConnectionId) key the CenterLines correctly
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .. import freecad_available, gui_available, get_icon_path
from ..backend.dexpi_backend import DexpiBackend, LayoutMetadata
from ..exceptions import ExportError, MissingDependencyError, ValidationError

_logger = logging.getLogger(__name__)


class DexpiExporter:
    """Export DEXPI models from FreeCAD PIDProject objects.

    Supports:
    - JSON export (always available)
    - Proteus XML export (requires pydexpi + lxml)
    """

    def __init__(self) -> None:
        self.backend = DexpiBackend()

    def export_to_json(
        self,
        project: Any,
        output_path: str | Path,
        include_layout: bool = True,
    ) -> Path:
        """Export PIDProject to DEXPI JSON file.

        Args:
            project: FreeCAD PIDProject object
            output_path: Destination file path
            include_layout: Whether to include FreeCAD positions in export

        Returns:
            Path to exported file

        Raises:
            ExportError: If export fails
        """
        output_path = Path(output_path)

        # Get model from project
        dexpi_json = getattr(project, "DexpiJson", None)
        if not dexpi_json:
            raise ExportError(
                "PIDProject has no DexpiJson data",
                export_format="JSON",
            )

        try:
            model = json.loads(dexpi_json)
        except json.JSONDecodeError as e:
            raise ExportError(
                f"Invalid JSON in PIDProject.DexpiJson: {e}",
                export_format="JSON",
                original_error=e,
            ) from e

        # Optionally merge layout from FreeCAD positions
        if include_layout:
            layout = self.backend.extract_layout_from_freecad(project)
            model = self.backend.merge_layout_into_model(model, layout)

        # Save to file
        try:
            self.backend.save_to_file(model, output_path)
        except Exception as e:
            raise ExportError(
                f"Failed to write JSON file: {e}",
                export_format="JSON",
                file_path=str(output_path),
                original_error=e,
            ) from e

        _logger.info("Exported DEXPI JSON to %s", output_path)
        return output_path

    def export_to_proteus_xml(
        self,
        project: Any,
        output_path: str | Path,
        validate_schema: bool = True,
    ) -> Path:
        """Export PIDProject to Proteus XML 4.2 format.

        Uses the backend's save_to_xml method which properly applies
        LayoutMetadata for CenterLines positioning.

        Args:
            project: FreeCAD PIDProject object
            output_path: Destination file path
            validate_schema: Whether to validate against XSD schema

        Returns:
            Path to exported file

        Raises:
            ExportError: If export fails
            MissingDependencyError: If pydexpi or lxml not installed
        """
        output_path = Path(output_path)

        # Get model from project
        dexpi_json = getattr(project, "DexpiJson", None)
        if not dexpi_json:
            raise ExportError(
                "PIDProject has no DexpiJson data",
                export_format="Proteus XML",
            )

        try:
            model_dict = json.loads(dexpi_json)
        except json.JSONDecodeError as e:
            raise ExportError(
                f"Invalid JSON in PIDProject.DexpiJson: {e}",
                export_format="Proteus XML",
                original_error=e,
            ) from e

        # Extract layout from FreeCAD positions as LayoutMetadata object
        layout_metadata = self.backend.extract_layout_from_freecad(
            project, return_metadata=True
        )

        # Use backend's save_to_xml which properly applies layout metadata
        try:
            result_path = self.backend.save_to_xml(
                model_dict,
                output_path,
                layout=layout_metadata if isinstance(layout_metadata, LayoutMetadata) else None,
            )
            _logger.info("Exported Proteus XML to %s", result_path)
            return result_path

        except MissingDependencyError:
            raise
        except Exception as e:
            raise ExportError(
                f"Proteus XML export failed: {e}",
                export_format="Proteus XML",
                file_path=str(output_path),
                original_error=e,
            ) from e

    def _build_layout_metadata(self, layout: Dict[str, Any]) -> Optional[Any]:
        """Build LayoutMetadata from extracted layout.

        Returns None if pydantic not available.
        """
        try:
            from vendor.models import layout_available
        except ImportError:
            _logger.warning(
                "vendor.models not available - exporting without layout metadata"
            )
            return None

        if not layout_available():
            _logger.warning(
                "pydantic not available - exporting without layout metadata"
            )
            return None

        from vendor.models import (
            LayoutMetadata,
            NodePosition,
            EdgeRoute,
            EdgeSection,
        )

        # Build positions
        positions = {}
        for node_id, pos in layout.get("positions", {}).items():
            positions[node_id] = NodePosition(x=pos["x"], y=pos["y"])

        # Build edges
        edges = {}
        for edge_id, edge_data in layout.get("edges", {}).items():
            waypoints = edge_data.get("waypoints", [])
            if len(waypoints) >= 2:
                sections = [
                    EdgeSection(
                        startPoint=(waypoints[0]["x"], waypoints[0]["y"]),
                        endPoint=(waypoints[-1]["x"], waypoints[-1]["y"]),
                        bendPoints=[
                            (wp["x"], wp["y"]) for wp in waypoints[1:-1]
                        ],
                    )
                ]
                edges[edge_id] = EdgeRoute(
                    sections=sections,
                    source_port=edge_data.get("from_port"),
                    target_port=edge_data.get("to_port"),
                )

        return LayoutMetadata(positions=positions, edges=edges)

    def validate_before_export(self, project: Any) -> Tuple[bool, list]:
        """Validate project before export.

        Args:
            project: FreeCAD PIDProject object

        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        issues = []

        # Check DexpiJson exists and parses
        dexpi_json = getattr(project, "DexpiJson", None)
        if not dexpi_json:
            issues.append("PIDProject.DexpiJson is empty")
        else:
            try:
                model = json.loads(dexpi_json)
                if not isinstance(model, dict):
                    issues.append("DexpiJson is not a JSON object")
                elif "equipment" not in model:
                    issues.append("DexpiJson missing 'equipment' field")
            except json.JSONDecodeError as e:
                issues.append(f"DexpiJson is invalid JSON: {e}")

        # Check components match model
        components = getattr(project, "Components", []) or []
        lines = getattr(project, "Lines", []) or []

        if not components and not lines:
            issues.append("No components or lines in project")

        # Count components without DexpiId
        orphan_components = sum(
            1 for c in components if not getattr(c, "DexpiId", None)
        )
        if orphan_components:
            issues.append(f"{orphan_components} components missing DexpiId")

        return len(issues) == 0, issues


class PIDExportCommand:
    """FreeCAD command: Export DEXPI"""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Export DEXPI...",
            "ToolTip": "Export the active PIDProject to DEXPI JSON or Proteus XML",
            "Pixmap": get_icon_path("PIDExport.svg"),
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
                "No PIDProject found in the active document.\n\n"
                "Create or import a P&ID project first.",
            )
            return

        # Ask for export format
        format_choice, ok = QtGui.QInputDialog.getItem(
            None,
            "Export Format",
            "Select export format:",
            ["DEXPI JSON (*.json)", "Proteus XML 4.2 (*.xml)"],
            0,
            False,
        )
        if not ok:
            return

        is_xml = "XML" in format_choice

        # Get output filename
        if is_xml:
            filename, _ = QtGui.QFileDialog.getSaveFileName(
                None,
                "Export Proteus XML",
                "pid_export.xml",
                "Proteus XML (*.xml);;All files (*)",
            )
        else:
            filename, _ = QtGui.QFileDialog.getSaveFileName(
                None,
                "Export DEXPI JSON",
                "pid_export.json",
                "DEXPI JSON (*.json);;All files (*)",
            )

        if not filename:
            return

        # Validate before export
        exporter = DexpiExporter()
        is_valid, issues = exporter.validate_before_export(project)

        if not is_valid:
            issue_text = "\n".join(f"• {issue}" for issue in issues)
            reply = QtGui.QMessageBox.question(
                None,
                "Validation Issues",
                f"The following issues were found:\n\n{issue_text}\n\n"
                "Export anyway?",
                QtGui.QMessageBox.Yes | QtGui.QMessageBox.No,
                QtGui.QMessageBox.No,
            )
            if reply != QtGui.QMessageBox.Yes:
                return

        # Export
        try:
            if is_xml:
                exporter.export_to_proteus_xml(project, filename)
            else:
                exporter.export_to_json(project, filename)

            QtGui.QMessageBox.information(
                None,
                "Export Complete",
                f"Successfully exported to:\n{filename}",
            )
        except MissingDependencyError as e:
            QtGui.QMessageBox.critical(
                None,
                "Missing Dependencies",
                str(e),
            )
        except ExportError as e:
            QtGui.QMessageBox.critical(
                None,
                "Export Failed",
                str(e),
            )
        except Exception as e:
            _logger.exception("Unexpected export error")
            QtGui.QMessageBox.critical(
                None,
                "Export Failed",
                f"Unexpected error during export:\n\n{type(e).__name__}: {e}",
            )
