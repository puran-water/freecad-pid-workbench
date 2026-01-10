"""Command to validate the DEXPI model stored in the active PIDProject.

This command performs comprehensive validation:
1. JSON syntax validation
2. Model structure validation
3. FreeCAD objects match DEXPI model
4. Port connections match topology
5. Optional pydexpi schema validation
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .. import freecad_available, gui_available, get_icon_path
from ..backend.dexpi_backend import DexpiBackend
from ..exceptions import ValidationError

_logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of model validation."""

    is_valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: List[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        """Add an error (makes result invalid)."""
        self.errors.append(message)
        self.is_valid = False

    def add_warning(self, message: str) -> None:
        """Add a warning (doesn't invalidate result)."""
        self.warnings.append(message)

    def add_info(self, message: str) -> None:
        """Add informational message."""
        self.info.append(message)

    def summary(self) -> str:
        """Get a summary of the validation result."""
        if self.is_valid:
            if self.warnings:
                return f"Valid with {len(self.warnings)} warning(s)"
            return "Valid"
        return f"Invalid: {len(self.errors)} error(s)"


class ModelValidator:
    """Validate PIDProject models.

    Validates:
    - DexpiJson syntax and structure
    - Equipment and connection consistency
    - FreeCAD objects match model
    - Port connections match topology
    """

    def __init__(self) -> None:
        self.backend = DexpiBackend()

    def validate(self, project: Any) -> ValidationResult:
        """Perform comprehensive validation.

        Args:
            project: FreeCAD PIDProject object

        Returns:
            ValidationResult with errors, warnings, and info
        """
        result = ValidationResult()

        # 1. Validate DexpiJson exists and parses
        model = self._validate_json(project, result)
        if model is None:
            return result

        # 2. Validate model structure
        self._validate_structure(model, result)

        # 3. Validate FreeCAD objects match model
        self._validate_freecad_objects(project, model, result)

        # 4. Validate topology consistency
        self._validate_topology(model, result)

        # 5. Optional: pydexpi schema validation
        self._validate_schema(model, result)

        # Add summary info
        equipment_count = len(model.get("equipment", []))
        connection_count = len(model.get("connections", []))
        result.add_info(f"Model contains {equipment_count} equipment, {connection_count} connections")

        return result

    def _validate_json(
        self, project: Any, result: ValidationResult
    ) -> Optional[Dict[str, Any]]:
        """Validate DexpiJson exists and parses."""
        dexpi_json = getattr(project, "DexpiJson", None)

        if not dexpi_json:
            result.add_error("PIDProject.DexpiJson is empty")
            return None

        try:
            model = json.loads(dexpi_json)
        except json.JSONDecodeError as e:
            result.add_error(f"DexpiJson is invalid JSON: {e}")
            return None

        if not isinstance(model, dict):
            result.add_error("DexpiJson must be a JSON object (dictionary)")
            return None

        return model

    def _validate_structure(
        self, model: Dict[str, Any], result: ValidationResult
    ) -> None:
        """Validate model structure."""
        # Check required fields
        if "equipment" not in model:
            result.add_error("Model missing 'equipment' field")
        elif not isinstance(model["equipment"], list):
            result.add_error("'equipment' must be a list")

        if "connections" not in model:
            result.add_warning("Model missing 'connections' field")
        elif not isinstance(model["connections"], list):
            result.add_error("'connections' must be a list")

        # Validate equipment entries
        for i, equip in enumerate(model.get("equipment", [])):
            if not isinstance(equip, dict):
                result.add_error(f"equipment[{i}] is not a dictionary")
                continue
            if "id" not in equip:
                result.add_error(f"equipment[{i}] missing 'id' field")
            if "tag" not in equip:
                result.add_warning(f"equipment[{i}] missing 'tag' field")
            if "type" not in equip:
                result.add_warning(f"equipment[{i}] missing 'type' field")

        # Validate connection entries
        for i, conn in enumerate(model.get("connections", [])):
            if not isinstance(conn, dict):
                result.add_error(f"connections[{i}] is not a dictionary")
                continue
            if "id" not in conn:
                result.add_error(f"connections[{i}] missing 'id' field")
            if "source" not in conn:
                result.add_error(f"connections[{i}] missing 'source' field")
            if "target" not in conn:
                result.add_error(f"connections[{i}] missing 'target' field")

    def _validate_freecad_objects(
        self, project: Any, model: Dict[str, Any], result: ValidationResult
    ) -> None:
        """Validate FreeCAD objects match model."""
        components = getattr(project, "Components", []) or []
        lines = getattr(project, "Lines", []) or []

        # Build sets of IDs
        model_equip_ids = {e.get("id") for e in model.get("equipment", [])}
        model_conn_ids = {c.get("id") for c in model.get("connections", [])}

        fc_equip_ids = {
            getattr(c, "DexpiId", None) for c in components
        }
        fc_conn_ids = {
            getattr(l, "SegmentId", None) for l in lines
        }

        # Check for orphan FreeCAD objects
        orphan_components = fc_equip_ids - model_equip_ids - {None}
        if orphan_components:
            result.add_warning(
                f"{len(orphan_components)} FreeCAD components not in model"
            )

        orphan_lines = fc_conn_ids - model_conn_ids - {None}
        if orphan_lines:
            result.add_warning(
                f"{len(orphan_lines)} FreeCAD lines not in model"
            )

        # Check for missing FreeCAD objects
        missing_components = model_equip_ids - fc_equip_ids
        if missing_components:
            result.add_warning(
                f"{len(missing_components)} model equipment missing FreeCAD objects"
            )

        missing_lines = model_conn_ids - fc_conn_ids
        if missing_lines:
            result.add_warning(
                f"{len(missing_lines)} model connections missing FreeCAD lines"
            )

        # Check components without DexpiId
        no_id_count = sum(
            1 for c in components if not getattr(c, "DexpiId", None)
        )
        if no_id_count:
            result.add_warning(f"{no_id_count} components missing DexpiId")

    def _validate_topology(
        self, model: Dict[str, Any], result: ValidationResult
    ) -> None:
        """Validate topology consistency."""
        # Build node ID set from equipment nozzles
        node_ids = set()
        for equip in model.get("equipment", []):
            for nozzle in equip.get("nozzles", []):
                nozzle_id = nozzle.get("id")
                if nozzle_id:
                    node_ids.add(nozzle_id)

        # Validate connection endpoints
        for conn in model.get("connections", []):
            source = conn.get("source")
            target = conn.get("target")
            tag = conn.get("tag", conn.get("id", "unknown"))

            if source and source not in node_ids:
                result.add_warning(
                    f"Connection '{tag}' source '{source}' not found in nozzles"
                )
            if target and target not in node_ids:
                result.add_warning(
                    f"Connection '{tag}' target '{target}' not found in nozzles"
                )

        # Check for duplicate IDs
        equip_ids = [e.get("id") for e in model.get("equipment", [])]
        if len(equip_ids) != len(set(equip_ids)):
            result.add_error("Duplicate equipment IDs found")

        conn_ids = [c.get("id") for c in model.get("connections", [])]
        if len(conn_ids) != len(set(conn_ids)):
            result.add_error("Duplicate connection IDs found")

    def _validate_schema(
        self, model: Dict[str, Any], result: ValidationResult
    ) -> None:
        """Optional pydexpi schema validation."""
        if not self.backend.pydexpi_available:
            result.add_info("pydexpi not available - skipping schema validation")
            return

        try:
            is_valid = self.backend.validate(model, strict=False)
            if is_valid:
                result.add_info("pydexpi schema validation passed")
            else:
                result.add_warning("pydexpi schema validation failed (non-strict)")
        except Exception as e:
            result.add_warning(f"pydexpi validation error: {e}")


class PIDValidateCommand:
    """FreeCAD command: Validate"""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Validate Model...",
            "ToolTip": "Validate the current DEXPI model and FreeCAD objects",
            "Pixmap": get_icon_path("PIDValidate.svg"),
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
                "No PIDProject found to validate.",
            )
            return

        # Run validation
        validator = ModelValidator()
        result = validator.validate(project)

        # Build result message
        lines = [f"Validation Result: {result.summary()}", ""]

        if result.errors:
            lines.append("ERRORS:")
            for err in result.errors:
                lines.append(f"  ✗ {err}")
            lines.append("")

        if result.warnings:
            lines.append("WARNINGS:")
            for warn in result.warnings:
                lines.append(f"  ⚠ {warn}")
            lines.append("")

        if result.info:
            lines.append("INFO:")
            for info in result.info:
                lines.append(f"  ℹ {info}")

        message = "\n".join(lines)

        # Show appropriate dialog
        if result.is_valid:
            if result.warnings:
                QtGui.QMessageBox.warning(
                    None,
                    "Validation Complete",
                    message,
                )
            else:
                QtGui.QMessageBox.information(
                    None,
                    "Validation Complete",
                    message,
                )
        else:
            QtGui.QMessageBox.critical(
                None,
                "Validation Failed",
                message,
            )
