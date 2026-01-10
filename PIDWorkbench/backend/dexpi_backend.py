"""DEXPI model loader/saver.

This backend centralizes conversion between on-disk DEXPI models (JSON or XML)
and the in-memory representation used by FreeCAD objects.

FAIL LOUDLY PHILOSOPHY:
- When pydexpi is not installed, operations that REQUIRE it will raise
  MissingDependencyError with clear installation instructions.
- When file parsing fails, DexpiLoadError is raised with the file path
  and original error details.
- The fallback XML parser is available but logs a WARNING about reduced
  functionality.

SERIALIZER INTEGRATION:
- Uses pydexpi.JsonSerializer for JSON round-trip fidelity
- Uses pydexpi.ProteusSerializer for Proteus XML 4.2 import/export
- Layout metadata (positions, waypoints) preserved through full round-trip

VENDOR INTEGRATION:
- When available, uses vendored ProteusXMLExporter from engineering-mcp-server
- Provides enhanced Proteus XML 4.2 export with flow direction analysis,
  generic attribute serialization, and centerline geometry
- Falls back to pydexpi's built-in ProteusSerializer when vendor not available
"""
from __future__ import annotations

import json
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..exceptions import (
    DexpiLoadError,
    MissingDependencyError,
    ValidationError,
)

_logger = logging.getLogger(__name__)


@dataclass
class LayoutMetadata:
    """Layout metadata extracted from FreeCAD objects.

    Used to preserve positions and routing during export.
    """

    positions: Dict[str, Dict[str, float]] = field(default_factory=dict)
    edges: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    port_positions: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def get_position(self, component_id: str) -> Optional[Tuple[float, float]]:
        """Get position for a component."""
        pos = self.positions.get(component_id)
        if pos:
            return (pos.get("x", 0), pos.get("y", 0))
        return None

    def get_rotation(self, component_id: str) -> float:
        """Get rotation for a component."""
        pos = self.positions.get(component_id)
        if pos:
            return pos.get("rotation", 0)
        return 0

    def get_waypoints(self, edge_id: str) -> List[Dict[str, float]]:
        """Get waypoints for an edge."""
        edge = self.edges.get(edge_id)
        if edge:
            return edge.get("waypoints", [])
        return []


class DexpiBackend:
    """Interact with DEXPI models with optional pydexpi integration.

    When pydexpi is installed:
        - Full DEXPI schema validation
        - Rich model manipulation API
        - Proper Proteus XML serialization

    When pydexpi is NOT installed:
        - Basic JSON pass-through (no validation)
        - Lightweight XML parsing (reduced features)
        - WARNING logged about missing functionality
    """

    def __init__(self, require_pydexpi: bool = False) -> None:
        """Initialize the DEXPI backend.

        Args:
            require_pydexpi: If True, raise MissingDependencyError immediately
                            if pydexpi is not installed. Default False allows
                            fallback behavior with warnings.
        """
        self._pydexpi = None
        self._pydexpi_available = False
        self._init_error: Optional[Exception] = None
        self._vendor_exporter_available = False
        self._json_serializer = None

        try:
            import pydexpi  # type: ignore
            self._pydexpi = pydexpi
            self._pydexpi_available = True
            _logger.debug("pydexpi loaded successfully")
        except ImportError as e:
            self._init_error = e
            if require_pydexpi:
                raise MissingDependencyError(
                    "pydexpi",
                    install_command="pip install pydexpi",
                    required_for="full DEXPI model support (validation, XML export)",
                ) from e
            _logger.warning(
                "pydexpi not installed. Using fallback parsers with reduced functionality.\n"
                "Install pydexpi for full DEXPI support: pip install pydexpi"
            )

        # Check for vendored ProteusXMLExporter (enhanced export capabilities)
        self._check_vendor_exporter()

    @property
    def pydexpi_available(self) -> bool:
        """Check if pydexpi is available."""
        return self._pydexpi_available

    @property
    def vendor_exporter_available(self) -> bool:
        """Check if the vendored ProteusXMLExporter is available."""
        return self._vendor_exporter_available

    @property
    def json_serializer(self):
        """Lazy-loaded JsonSerializer for dict <-> model conversion.

        Per pyDEXPI API, DexpiBaseModel does NOT have from_dict()/to_dict() methods.
        Use JsonSerializer.dict_to_model() and model_to_dict() instead.
        """
        if self._json_serializer is None and self._pydexpi_available:
            try:
                from pydexpi.loaders import JsonSerializer
                self._json_serializer = JsonSerializer()
            except ImportError:
                _logger.warning("JsonSerializer not available from pydexpi.loaders")
        return self._json_serializer

    def _check_vendor_exporter(self) -> None:
        """Check if the vendored ProteusXMLExporter is available."""
        try:
            from vendor.exporters import exporter_available
            self._vendor_exporter_available = exporter_available()
            if self._vendor_exporter_available:
                _logger.debug("Vendored ProteusXMLExporter is available")
            else:
                _logger.debug(
                    "Vendored ProteusXMLExporter not available (missing pydexpi or lxml)"
                )
        except ImportError as e:
            self._vendor_exporter_available = False
            _logger.debug("Vendor package not available: %s", e)

    def require_pydexpi(self, operation: str) -> Any:
        """Get pydexpi module or raise MissingDependencyError.

        Use this when an operation REQUIRES pydexpi and cannot fall back.

        Args:
            operation: Description of what operation needs pydexpi

        Returns:
            The pydexpi module

        Raises:
            MissingDependencyError: If pydexpi is not installed
        """
        if not self._pydexpi_available:
            raise MissingDependencyError(
                "pydexpi",
                install_command="pip install pydexpi",
                required_for=operation,
            )
        return self._pydexpi

    # -------------------------------------------------------------------------
    # JSON Loading
    # -------------------------------------------------------------------------
    def load_from_file(self, path: str | Path) -> Dict[str, Any]:
        """Load a DEXPI JSON file and return a dictionary representation.

        Args:
            path: Path to DEXPI JSON file

        Returns:
            Dictionary representation of DEXPI model

        Raises:
            DexpiLoadError: If file cannot be read or parsed
        """
        path = Path(path)

        if not path.exists():
            raise DexpiLoadError(
                f"File not found: {path}",
                file_path=str(path),
            )

        if not path.is_file():
            raise DexpiLoadError(
                f"Path is not a file: {path}",
                file_path=str(path),
            )

        try:
            with path.open("r", encoding="utf-8") as handle:
                payload = handle.read()
        except OSError as e:
            raise DexpiLoadError(
                f"Failed to read file: {e}",
                file_path=str(path),
                original_error=e,
            ) from e

        return self.load_from_string(payload, source_path=str(path))

    def load_from_string(
        self, data: str, source_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """Parse DEXPI JSON string into a Python dictionary.

        Args:
            data: JSON string
            source_path: Optional source path for error messages

        Returns:
            Dictionary representation

        Raises:
            DexpiLoadError: If JSON parsing fails
        """
        # Try pydexpi first for validation
        if self._pydexpi_available and self.json_serializer:
            try:
                doc = self._pydexpi.loads(data)
                # Use JsonSerializer.model_to_dict() - DexpiBaseModel does NOT have to_dict()
                return self.json_serializer.model_to_dict(doc)
            except Exception as e:
                _logger.warning(
                    "pydexpi failed to parse DEXPI JSON, falling back to raw JSON: %s", e
                )

        # Fallback to raw JSON parsing
        try:
            return json.loads(data)
        except json.JSONDecodeError as e:
            raise DexpiLoadError(
                f"Invalid JSON: {e.msg} at line {e.lineno}, column {e.colno}",
                file_path=source_path,
                original_error=e,
            ) from e

    # -------------------------------------------------------------------------
    # XML Loading (Proteus XML 4.2)
    # -------------------------------------------------------------------------
    def load_from_xml(self, path: str | Path) -> Dict[str, Any]:
        """Load a Proteus XML file and convert to dictionary representation.

        Args:
            path: Path to Proteus XML 4.2 file

        Returns:
            Dictionary with equipment, connections, metadata

        Raises:
            DexpiLoadError: If file cannot be read or parsed
        """
        path = Path(path)

        if not path.exists():
            raise DexpiLoadError(
                f"XML file not found: {path}",
                file_path=str(path),
            )

        # Try pydexpi first if available
        if self._pydexpi_available:
            try:
                from pydexpi.loaders.proteus_serializer import ProteusSerializer
                serializer = ProteusSerializer()
                # ProteusSerializer.load() takes (directory_path, filename) not (file_path)
                model = serializer.load(str(path.parent), path.name)
                _logger.info("Loaded DEXPI model via pydexpi from %s", path)
                return self._model_to_dict(model)
            except Exception as e:
                _logger.warning(
                    "pydexpi XML load failed for %s: %s\n"
                    "Falling back to lightweight XML parser (reduced features).",
                    path, e
                )

        # Fallback: Simple XML parsing with WARNING
        _logger.warning(
            "Using fallback XML parser for %s.\n"
            "For full DEXPI support, install pydexpi: pip install pydexpi",
            path
        )
        return self._parse_proteus_xml(path)

    def _parse_proteus_xml(self, path: Path) -> Dict[str, Any]:
        """Parse Proteus XML into a simplified dictionary structure.

        This is a lightweight fallback when pydexpi is not available.
        LIMITATIONS:
            - No schema validation
            - No DEXPI class hierarchy support
            - Basic attribute extraction only
        """
        try:
            tree = ET.parse(path)
        except ET.ParseError as e:
            raise DexpiLoadError(
                f"Invalid XML syntax: {e}",
                file_path=str(path),
                original_error=e,
            ) from e

        root = tree.getroot()

        # Handle namespace - detect from root element's tag
        # ElementTree represents namespaced tags as {namespace}localname
        ns_uri = ""
        if root.tag.startswith("{"):
            ns_uri = root.tag[1:root.tag.index("}")]

        # Build namespace dict for prefixed queries (use "d" as prefix)
        ns = {"d": ns_uri} if ns_uri else {}

        # Helper to find elements in either namespaced or non-namespaced form
        def find_elements(parent, local_name):
            """Find elements by local name, handling namespace."""
            results = []
            if ns_uri:
                # Try with namespace prefix
                results = parent.findall(f".//d:{local_name}", ns)
            if not results:
                # Try without namespace (for non-namespaced XML)
                results = parent.findall(f".//{local_name}")
            if not results:
                # Try with explicit namespace URI in tag
                results = parent.findall(f".//{{{ns_uri}}}{local_name}")
            return results

        def find_element(parent, local_name):
            """Find single element by local name, handling namespace."""
            if ns_uri:
                elem = parent.find(f".//d:{local_name}", ns)
                if elem is not None:
                    return elem
            elem = parent.find(f".//{local_name}")
            if elem is not None:
                return elem
            if ns_uri:
                elem = parent.find(f".//{{{ns_uri}}}{local_name}")
            return elem

        def find_child(parent, local_name):
            """Find direct child element by local name, handling namespace."""
            if ns_uri:
                elem = parent.find(f"d:{local_name}", ns)
                if elem is not None:
                    return elem
            elem = parent.find(local_name)
            if elem is not None:
                return elem
            if ns_uri:
                elem = parent.find(f"{{{ns_uri}}}{local_name}")
            return elem

        result: Dict[str, Any] = {
            "metadata": {},
            "equipment": [],
            "connections": [],
        }

        # Extract plant information
        plant_info = find_element(root, "PlantInformation")
        if plant_info is not None:
            result["metadata"] = {
                "project_name": self._get_text_ns(plant_info, "UniversalID", ns, ns_uri),
                "description": self._get_text_ns(plant_info, "Description", ns, ns_uri),
                "date": self._get_text_ns(plant_info, "Date", ns, ns_uri),
            }

        # Extract equipment - search from root since Drawing might not exist
        drawing = find_element(root, "Drawing")
        search_root = drawing if drawing is not None else root

        for equip_elem in find_elements(search_root, "Equipment"):
            equip = self._parse_equipment_ns(equip_elem, ns, ns_uri)
            if equip:
                result["equipment"].append(equip)

        # Extract piping segments
        for seg_elem in find_elements(search_root, "PipingNetworkSegment"):
            conn = self._parse_piping_segment_ns(seg_elem, ns, ns_uri)
            if conn:
                result["connections"].append(conn)

        if not result["equipment"]:
            _logger.warning(
                "No equipment found in %s. "
                "Check that the file is valid Proteus XML 4.2 format.",
                path
            )

        return result

    def _parse_equipment(self, elem: ET.Element, ns: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """Parse an Equipment element into a dictionary."""
        equip_id = elem.get("ID", "")
        if not equip_id:
            _logger.warning("Equipment element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")
        equip_class = elem.get("ComponentClass", "Equipment")

        # Get position
        pos_elem = elem.find("Position", ns) or elem.find("Position")
        x, y = 0.0, 0.0
        if pos_elem is not None:
            try:
                x = float(pos_elem.get("X", 0))
                y = float(pos_elem.get("Y", 0))
            except ValueError as e:
                _logger.warning("Invalid position values for %s: %s", equip_id, e)

        # Get nozzles
        nozzles = []
        for nozzle_elem in elem.findall(".//Nozzle", ns) + elem.findall(".//Nozzle"):
            nozzle = self._parse_nozzle(nozzle_elem, ns)
            if nozzle:
                nozzles.append(nozzle)

        # Get generic attributes
        attributes = self._parse_generic_attributes(elem, ns)

        return {
            "id": equip_id,
            "tag": tag_name,
            "type": equip_class,
            "x": x,
            "y": y,
            "nozzles": nozzles,
            "attributes": attributes,
        }

    def _parse_nozzle(self, elem: ET.Element, ns: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """Parse a Nozzle element into a dictionary."""
        nozzle_id = elem.get("ID", "")
        if not nozzle_id:
            _logger.warning("Nozzle element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")

        pos_elem = elem.find("Position", ns) or elem.find("Position")
        x, y = 0.0, 0.0
        if pos_elem is not None:
            try:
                x = float(pos_elem.get("X", 0))
                y = float(pos_elem.get("Y", 0))
            except ValueError:
                pass

        return {
            "id": nozzle_id,
            "tag": tag_name,
            "x": x,  # Absolute X from XML Position element
            "y": y,  # Absolute Y from XML Position element
            "_absolute_coords": True,  # Flag for importer to convert to local
        }

    def _parse_piping_segment(self, elem: ET.Element, ns: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """Parse a PipingNetworkSegment element into a dictionary."""
        seg_id = elem.get("ID", "")
        if not seg_id:
            _logger.warning("PipingNetworkSegment element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")

        # Get connection
        conn_elem = elem.find("Connection", ns) or elem.find("Connection")
        source_id, target_id = "", ""
        if conn_elem is not None:
            source_id = conn_elem.get("SourceID", "")
            target_id = conn_elem.get("TargetID", "")

        # Get centerline waypoints
        waypoints = []
        centerline = elem.find("CenterLine", ns) or elem.find("CenterLine")
        if centerline is not None:
            for coord in centerline.findall("Coordinate", ns) + centerline.findall("Coordinate"):
                try:
                    waypoints.append({
                        "x": float(coord.get("X", 0)),
                        "y": float(coord.get("Y", 0)),
                    })
                except ValueError:
                    pass

        attributes = self._parse_generic_attributes(elem, ns)

        return {
            "id": seg_id,
            "tag": tag_name,
            "source": source_id,
            "target": target_id,
            "waypoints": waypoints,
            "attributes": attributes,
        }

    def _parse_generic_attributes(self, elem: ET.Element, ns: Dict[str, str]) -> Dict[str, str]:
        """Extract GenericAttributes from an element."""
        attrs = {}
        container = elem.find("GenericAttributes", ns) or elem.find("GenericAttributes")
        if container is not None:
            for attr in container.findall("GenericAttribute", ns) + container.findall("GenericAttribute"):
                name = attr.get("Name", "")
                value = attr.get("Value", "")
                if name:
                    attrs[name] = value
        return attrs

    def _get_text(self, parent: ET.Element, tag: str, ns: Dict[str, str]) -> str:
        """Get text content of a child element."""
        elem = parent.find(tag, ns) or parent.find(tag)
        return elem.text if elem is not None and elem.text else ""

    def _get_text_ns(self, parent: ET.Element, tag: str, ns: Dict[str, str], ns_uri: str) -> str:
        """Get text content of a child element, handling namespaces."""
        elem = None
        if ns_uri:
            elem = parent.find(f"d:{tag}", ns)
            if elem is None:
                elem = parent.find(f"{{{ns_uri}}}{tag}")
        if elem is None:
            elem = parent.find(tag)
        return elem.text if elem is not None and elem.text else ""

    def _find_child_ns(self, parent: ET.Element, tag: str, ns: Dict[str, str], ns_uri: str) -> Optional[ET.Element]:
        """Find direct child element, handling namespaces."""
        elem = None
        if ns_uri:
            elem = parent.find(f"d:{tag}", ns)
            if elem is None:
                elem = parent.find(f"{{{ns_uri}}}{tag}")
        if elem is None:
            elem = parent.find(tag)
        return elem

    def _find_children_ns(self, parent: ET.Element, tag: str, ns: Dict[str, str], ns_uri: str) -> List[ET.Element]:
        """Find all child elements with given tag, handling namespaces."""
        results = []
        if ns_uri:
            results = parent.findall(f"d:{tag}", ns)
            if not results:
                results = parent.findall(f"{{{ns_uri}}}{tag}")
        if not results:
            results = parent.findall(tag)
        return results

    def _parse_equipment_ns(self, elem: ET.Element, ns: Dict[str, str], ns_uri: str) -> Optional[Dict[str, Any]]:
        """Parse an Equipment element into a dictionary (namespace-aware)."""
        equip_id = elem.get("ID", "")
        if not equip_id:
            _logger.warning("Equipment element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")
        equip_class = elem.get("ComponentClass", "Equipment")

        # Get position
        pos_elem = self._find_child_ns(elem, "Position", ns, ns_uri)
        x, y = 0.0, 0.0
        if pos_elem is not None:
            try:
                x = float(pos_elem.get("X", 0))
                y = float(pos_elem.get("Y", 0))
            except ValueError as e:
                _logger.warning("Invalid position values for %s: %s", equip_id, e)

        # Get nozzles
        nozzles = []
        for nozzle_elem in self._find_children_ns(elem, "Nozzle", ns, ns_uri):
            nozzle = self._parse_nozzle_ns(nozzle_elem, ns, ns_uri)
            if nozzle:
                nozzles.append(nozzle)

        # Get generic attributes
        attributes = self._parse_generic_attributes_ns(elem, ns, ns_uri)

        return {
            "id": equip_id,
            "tag": tag_name,
            "type": equip_class,
            "x": x,
            "y": y,
            "nozzles": nozzles,
            "attributes": attributes,
        }

    def _parse_nozzle_ns(self, elem: ET.Element, ns: Dict[str, str], ns_uri: str) -> Optional[Dict[str, Any]]:
        """Parse a Nozzle element into a dictionary (namespace-aware)."""
        nozzle_id = elem.get("ID", "")
        if not nozzle_id:
            _logger.warning("Nozzle element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")

        pos_elem = self._find_child_ns(elem, "Position", ns, ns_uri)
        x, y = 0.0, 0.0
        if pos_elem is not None:
            try:
                x = float(pos_elem.get("X", 0))
                y = float(pos_elem.get("Y", 0))
            except ValueError:
                pass

        return {
            "id": nozzle_id,
            "tag": tag_name,
            "x": x,
            "y": y,
            "_absolute_coords": True,
        }

    def _parse_piping_segment_ns(self, elem: ET.Element, ns: Dict[str, str], ns_uri: str) -> Optional[Dict[str, Any]]:
        """Parse a PipingNetworkSegment element into a dictionary (namespace-aware)."""
        seg_id = elem.get("ID", "")
        if not seg_id:
            _logger.warning("PipingNetworkSegment element missing required ID attribute")
            return None

        tag_name = elem.get("TagName", "")

        # Get connection
        conn_elem = self._find_child_ns(elem, "Connection", ns, ns_uri)
        source_id, target_id = "", ""
        if conn_elem is not None:
            source_id = conn_elem.get("SourceID", "")
            target_id = conn_elem.get("TargetID", "")

        # Get centerline waypoints
        waypoints = []
        centerline = self._find_child_ns(elem, "CenterLine", ns, ns_uri)
        if centerline is not None:
            for coord in self._find_children_ns(centerline, "Coordinate", ns, ns_uri):
                try:
                    waypoints.append({
                        "x": float(coord.get("X", 0)),
                        "y": float(coord.get("Y", 0)),
                    })
                except ValueError:
                    pass

        attributes = self._parse_generic_attributes_ns(elem, ns, ns_uri)

        return {
            "id": seg_id,
            "tag": tag_name,
            "source": source_id,
            "target": target_id,
            "waypoints": waypoints,
            "attributes": attributes,
        }

    def _parse_generic_attributes_ns(self, elem: ET.Element, ns: Dict[str, str], ns_uri: str) -> Dict[str, str]:
        """Extract GenericAttributes from an element (namespace-aware)."""
        attrs = {}
        container = self._find_child_ns(elem, "GenericAttributes", ns, ns_uri)
        if container is not None:
            for attr in self._find_children_ns(container, "GenericAttribute", ns, ns_uri):
                name = attr.get("Name", "")
                value = attr.get("Value", "")
                if name:
                    attrs[name] = value
        return attrs

    def _model_to_dict(self, model) -> Dict[str, Any]:
        """Convert a pydexpi model to dictionary format.

        Per pyDEXPI API, DexpiBaseModel does NOT have to_dict() method.
        Use JsonSerializer.model_to_dict() instead.
        """
        if self.json_serializer:
            try:
                return self.json_serializer.model_to_dict(model)
            except Exception as e:
                _logger.warning("JsonSerializer.model_to_dict() failed: %s", e)
        return {"equipment": [], "connections": [], "metadata": {}}

    # -------------------------------------------------------------------------
    # Saving
    # -------------------------------------------------------------------------
    def save_to_file(self, model: Dict[str, Any], path: str | Path) -> Path:
        """Serialize a DEXPI model to disk as JSON.

        Args:
            model: DEXPI model dictionary
            path: Target file path

        Returns:
            Path to saved file

        Raises:
            DexpiLoadError: If file cannot be written
        """
        path = Path(path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = self.dump_to_string(model)
            with path.open("w", encoding="utf-8") as handle:
                handle.write(data)
            return path
        except OSError as e:
            raise DexpiLoadError(
                f"Failed to write file: {e}",
                file_path=str(path),
                original_error=e,
            ) from e

    def dump_to_string(self, model: Dict[str, Any]) -> str:
        """Serialize model to JSON string, using pydexpi JsonSerializer when possible.

        Per pyDEXPI API, DexpiBaseModel does NOT have from_dict() method.
        Use JsonSerializer.dict_to_model() instead.
        """
        if self._pydexpi_available and self.json_serializer:
            try:
                # Convert dict to pydexpi model using JsonSerializer
                dexpi_model = self.json_serializer.dict_to_model(model)
                # Note: JsonSerializer doesn't have dumps() - use model_to_dict() and json.dumps()
                # or save to string buffer. For now, fall through to raw JSON since
                # we're just serializing back to the same dict format.
                model_dict = self.json_serializer.model_to_dict(dexpi_model)
                return json.dumps(model_dict, indent=2, sort_keys=True)
            except Exception as e:
                _logger.warning("pydexpi serialization failed, using raw JSON: %s", e)
        return json.dumps(model, indent=2, sort_keys=True)

    # -------------------------------------------------------------------------
    # XML Export (Proteus XML 4.2)
    # -------------------------------------------------------------------------
    def save_to_xml(
        self,
        model: Dict[str, Any],
        path: str | Path,
        layout: Optional[LayoutMetadata] = None,
        validate: bool = False,
    ) -> Path:
        """Export a DEXPI model to Proteus XML 4.2 format.

        Uses the vendored ProteusXMLExporter when available, which provides:
        - Flow direction analysis for FlowIn/FlowOut indices
        - Generic attribute serialization
        - CenterLine geometry export
        - Enhanced validation

        Falls back to pydexpi's built-in ProteusSerializer when vendor not available.

        Args:
            model: DEXPI model dictionary
            path: Target file path
            layout: Optional layout metadata for positioning
            validate: Whether to validate against XSD schema (default: False)

        Returns:
            Path to saved file

        Raises:
            MissingDependencyError: If pydexpi is not installed
            DexpiLoadError: If file cannot be written
        """
        pydexpi = self.require_pydexpi("Proteus XML export")
        path = Path(path)

        # Try vendored exporter first (enhanced capabilities)
        if self._vendor_exporter_available:
            return self._export_with_vendor_exporter(model, path, layout, validate)

        # Fall back to pydexpi's ProteusSerializer
        return self._export_with_pydexpi(pydexpi, model, path, layout)

    def _export_with_vendor_exporter(
        self,
        model: Dict[str, Any],
        path: Path,
        layout: Optional[LayoutMetadata] = None,
        validate: bool = False,
    ) -> Path:
        """Export using the vendored ProteusXMLExporter (enhanced).

        The vendor exporter provides flow direction analysis, generic
        attribute serialization, and centerline geometry export.
        """
        try:
            from vendor.exporters import get_proteus_exporter
            from vendor.models.layout_metadata import (
                LayoutMetadata as VendorLayoutMetadata,
                NodePosition,
                EdgeRoute,
                EdgeSection,
            )

            # Convert dict to pydexpi model using JsonSerializer
            # Per pyDEXPI API, Model does NOT have from_dict() method
            dexpi_model = self.json_serializer.dict_to_model(model)

            # Apply layout metadata (positions AND centerlines) to the model
            # This ensures centerlines are propagated to piping segments
            if layout:
                dexpi_model = self._apply_layout_to_model(dexpi_model, layout)

            # Convert our LayoutMetadata to vendor format if provided
            vendor_layout = None
            if layout:
                # Convert positions
                positions = {}
                for comp_id, pos_data in layout.positions.items():
                    positions[comp_id] = NodePosition(
                        x=pos_data.get("x", 0),
                        y=pos_data.get("y", 0),
                    )

                # Convert edges (centerlines/waypoints)
                edges = {}
                for edge_id, edge_route in layout.edges.items():
                    waypoints = layout.get_waypoints(edge_id)
                    if waypoints and len(waypoints) >= 2:
                        # Build EdgeRoute with EdgeSection for the vendor exporter
                        sections = [
                            EdgeSection(
                                startPoint=(waypoints[0].get("x", 0), waypoints[0].get("y", 0)),
                                endPoint=(waypoints[-1].get("x", 0), waypoints[-1].get("y", 0)),
                                bendPoints=[
                                    (wp.get("x", 0), wp.get("y", 0))
                                    for wp in waypoints[1:-1]
                                ],
                            )
                        ]
                        edges[edge_id] = EdgeRoute(sections=sections)

                vendor_layout = VendorLayoutMetadata(
                    algorithm="freecad",
                    positions=positions,
                    edges=edges,
                    rotation={
                        k: v.get("rotation", 0) for k, v in layout.positions.items()
                    },
                )

            # Get exporter and export
            exporter = get_proteus_exporter()
            path.parent.mkdir(parents=True, exist_ok=True)
            exporter.export(
                dexpi_model,
                path,
                validate=validate,
                layout_metadata=vendor_layout,
            )

            _logger.info(
                "Exported DEXPI model to Proteus XML (vendored exporter): %s", path
            )
            return path

        except ImportError as e:
            # Vendor exporter failed, fall back to pydexpi
            _logger.warning(
                "Vendored exporter import failed, falling back to pydexpi: %s", e
            )
            return self._export_with_pydexpi(self._pydexpi, model, path, layout)
        except Exception as e:
            raise DexpiLoadError(
                f"Failed to export Proteus XML: {e}",
                file_path=str(path),
                original_error=e,
            ) from e

    def _export_with_pydexpi(
        self,
        pydexpi: Any,
        model: Dict[str, Any],
        path: Path,
        layout: Optional[LayoutMetadata] = None,
    ) -> Path:
        """Export using pydexpi's built-in ProteusSerializer.

        NOTE: ProteusSerializer.save() is NOT IMPLEMENTED in pyDEXPI.
        This method falls back to JSON export with a warning.
        For XML export, use the vendor exporter (_export_with_vendor_exporter).
        """
        try:
            # Convert dict to pydexpi model using JsonSerializer
            # Per pyDEXPI API, Model does NOT have from_dict() method
            if not self.json_serializer:
                raise MissingDependencyError(
                    "pydexpi",
                    "JsonSerializer not available for model conversion",
                )
            dexpi_model = self.json_serializer.dict_to_model(model)

            # Apply layout metadata if provided
            if layout:
                dexpi_model = self._apply_layout_to_model(dexpi_model, layout)

            # ProteusSerializer.save() is NOT IMPLEMENTED in pyDEXPI
            # Fall back to JSON export with warning
            _logger.warning(
                "ProteusSerializer.save() not implemented in pyDEXPI. "
                "Saving as JSON instead. Use vendor exporter for XML output."
            )
            json_path = path.with_suffix(".json")
            json_path.parent.mkdir(parents=True, exist_ok=True)

            # Serialize using JsonSerializer
            model_dict = self.json_serializer.model_to_dict(dexpi_model)
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(model_dict, f, indent=2, sort_keys=True)

            _logger.info("Exported DEXPI model to JSON (pydexpi fallback): %s", json_path)
            return json_path

        except MissingDependencyError:
            raise
        except Exception as e:
            raise DexpiLoadError(
                f"Failed to export DEXPI model: {e}",
                file_path=str(path),
                original_error=e,
            ) from e

    def _apply_layout_to_model(self, model: Any, layout: LayoutMetadata) -> Any:
        """Apply layout metadata to a pydexpi model.

        Updates equipment positions and piping waypoints (centerlines) in the model.
        Handles both simplified model structure and full DEXPI conceptualModel.
        """
        try:
            # Apply equipment positions
            self._apply_equipment_positions(model, layout)

            # Apply centerlines to piping segments
            self._apply_centerlines(model, layout)

        except Exception as e:
            _logger.warning("Failed to apply layout to model: %s", e)

        return model

    def _apply_equipment_positions(self, model: Any, layout: LayoutMetadata) -> None:
        """Apply equipment positions from layout to model."""
        # Try simplified model structure first
        if hasattr(model, "equipment"):
            for equip in model.equipment:
                equip_id = getattr(equip, "id", None)
                if equip_id and equip_id in layout.positions:
                    pos = layout.positions[equip_id]
                    if hasattr(equip, "position"):
                        equip.position.x = pos.get("x", 0)
                        equip.position.y = pos.get("y", 0)
                    if hasattr(equip, "rotation") and "rotation" in pos:
                        equip.rotation = pos["rotation"]

        # Try DEXPI conceptualModel structure
        if hasattr(model, "conceptualModel"):
            cm = model.conceptualModel
            if hasattr(cm, "taggedPlantItems"):
                for item in cm.taggedPlantItems:
                    item_id = getattr(item, "id", None)
                    if item_id and item_id in layout.positions:
                        pos = layout.positions[item_id]
                        if hasattr(item, "position"):
                            item.position.x = pos.get("x", 0)
                            item.position.y = pos.get("y", 0)

    def _apply_centerlines(self, model: Any, layout: LayoutMetadata) -> None:
        """Apply centerline waypoints to piping segments."""
        # Try simplified model structure
        if hasattr(model, "piping_segments"):
            for segment in model.piping_segments:
                seg_id = getattr(segment, "id", None)
                if seg_id and seg_id in layout.edges:
                    waypoints = layout.get_waypoints(seg_id)
                    if waypoints:
                        self._set_segment_centerline(segment, waypoints)

        # Try DEXPI conceptualModel.pipingNetworkSystems structure
        if hasattr(model, "conceptualModel"):
            cm = model.conceptualModel
            if hasattr(cm, "pipingNetworkSystems"):
                for pns in cm.pipingNetworkSystems:
                    if hasattr(pns, "pipingNetworkSegments"):
                        for segment in pns.pipingNetworkSegments:
                            seg_id = getattr(segment, "id", None)
                            if seg_id and seg_id in layout.edges:
                                waypoints = layout.get_waypoints(seg_id)
                                if waypoints:
                                    self._set_segment_centerline(segment, waypoints)

    def _set_segment_centerline(self, segment: Any, waypoints: List[Dict]) -> None:
        """Set centerline coordinates on a piping segment.

        Args:
            segment: pyDEXPI PipingNetworkSegment object
            waypoints: List of waypoint dicts with 'x', 'y' keys
        """
        # Try DEXPI CenterLine structure (list of Coordinate objects)
        if hasattr(segment, "centerLine"):
            try:
                # Build coordinate list for Proteus XML export
                # Format: CenterLine -> Coordinate (X, Y, Z)
                coords = []
                for wp in waypoints:
                    coord = {"X": wp.get("x", 0), "Y": wp.get("y", 0), "Z": 0}
                    coords.append(coord)
                segment.centerLine = coords
                return
            except Exception:
                pass

        # Try centerLinePoints attribute (alternative naming)
        if hasattr(segment, "centerLinePoints"):
            segment.centerLinePoints = [
                {"X": wp.get("x", 0), "Y": wp.get("y", 0), "Z": 0}
                for wp in waypoints
            ]
            return

        # Try simple centerline attribute
        if hasattr(segment, "centerline"):
            segment.centerline = waypoints

    # -------------------------------------------------------------------------
    # Layout Extraction from FreeCAD Objects
    # -------------------------------------------------------------------------
    def extract_layout_from_freecad(
        self, project_object: Any, return_metadata: bool = False
    ) -> LayoutMetadata | Dict[str, Any]:
        """Extract layout positions from FreeCAD objects.

        Reads positions from PIDComponent and PIDLine objects to build
        layout metadata that can be used for Proteus XML export.

        Args:
            project_object: FreeCAD PIDProject object with Components/Lines
            return_metadata: If True, return LayoutMetadata object.
                           If False, return dict for backwards compatibility.

        Returns:
            LayoutMetadata object (if return_metadata=True) or
            Layout dictionary with 'positions' (component_id -> {x, y}) and
            'edges' (line_id -> {waypoints})
        """
        layout = LayoutMetadata()

        # Extract component positions
        components = getattr(project_object, "Components", []) or []
        for comp in components:
            dexpi_id = getattr(comp, "DexpiId", None)
            if not dexpi_id:
                continue

            placement = getattr(comp, "Placement", None)
            if placement:
                # FreeCAD Placement has Base (Vector) property
                base = getattr(placement, "Base", None)
                if base:
                    layout.positions[dexpi_id] = {
                        "x": float(base.x),
                        "y": float(base.y),
                    }
                    # Include rotation if available
                    rotation = getattr(placement, "Rotation", None)
                    if rotation:
                        angle = rotation.Angle if hasattr(rotation, "Angle") else 0
                        layout.positions[dexpi_id]["rotation"] = float(angle)
            else:
                # Fallback to individual X/Y properties
                x = getattr(comp, "PositionX", getattr(comp, "X", 0))
                y = getattr(comp, "PositionY", getattr(comp, "Y", 0))
                rot = getattr(comp, "Rotation", 0)
                layout.positions[dexpi_id] = {
                    "x": float(x),
                    "y": float(y),
                    "rotation": float(rot),
                }

            # Extract port positions from component's ports
            ports = getattr(comp, "Ports", []) or []
            for port in ports:
                port_id = getattr(port, "DexpiNodeId", None)
                if port_id:
                    layout.port_positions[port_id] = {
                        "x": float(getattr(port, "LocalX", 0)),
                        "y": float(getattr(port, "LocalY", 0)),
                    }

        # Extract line waypoints - keyed by DexpiConnectionId for CenterLines
        lines = getattr(project_object, "Lines", []) or []
        for line in lines:
            # Use DexpiConnectionId for keying (preferred) or SegmentId as fallback
            connection_id = getattr(line, "DexpiConnectionId", None)
            segment_id = getattr(line, "SegmentId", None)
            edge_key = connection_id or segment_id
            if not edge_key:
                continue

            waypoints_prop = getattr(line, "Waypoints", None)
            waypoints = []
            if waypoints_prop:
                # Convert FreeCAD VectorList to list of dicts
                for point in waypoints_prop:
                    waypoints.append({"x": float(point.x), "y": float(point.y)})

            layout.edges[edge_key] = {
                "waypoints": waypoints,
                "from_node_id": getattr(line, "FromNodeId", None),
                "to_node_id": getattr(line, "ToNodeId", None),
                "segment_id": segment_id,
            }

        _logger.info(
            "Extracted layout: %d positions, %d edges, %d ports",
            len(layout.positions), len(layout.edges), len(layout.port_positions)
        )

        if return_metadata:
            return layout

        # Return dict for backwards compatibility
        return {"positions": layout.positions, "edges": layout.edges}

    def merge_layout_into_model(
        self, model: Dict[str, Any], layout: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Merge layout positions into a DEXPI model.

        Updates equipment positions in the model based on layout data.

        Args:
            model: DEXPI model dictionary
            layout: Layout dictionary from extract_layout_from_freecad()

        Returns:
            Updated model with positions merged
        """
        positions = layout.get("positions", {})

        equipment_list = model.get("equipment", [])
        for equip in equipment_list:
            equip_id = equip.get("id", "")
            if equip_id in positions:
                pos = positions[equip_id]
                equip["x"] = pos.get("x", equip.get("x", 0))
                equip["y"] = pos.get("y", equip.get("y", 0))
                if "rotation" in pos:
                    equip["rotation"] = pos["rotation"]

        # Merge edge waypoints
        edges = layout.get("edges", {})
        connections = model.get("connections", [])
        for conn in connections:
            conn_id = conn.get("id", "")
            if conn_id in edges:
                conn["waypoints"] = edges[conn_id].get("waypoints", [])

        return model

    # -------------------------------------------------------------------------
    # Validation
    # -------------------------------------------------------------------------
    def validate(self, model: Dict[str, Any], strict: bool = False) -> bool:
        """Validate a DEXPI model.

        Args:
            model: DEXPI model dictionary
            strict: If True, raise ValidationError on failure. If False, return bool.

        Returns:
            True if valid

        Raises:
            ValidationError: If strict=True and validation fails
            MissingDependencyError: If strict validation requires pydexpi
        """
        violations: List[str] = []

        # Basic structure validation
        if not isinstance(model, dict):
            violations.append("Model must be a dictionary")
        else:
            if "equipment" not in model:
                violations.append("Model missing required 'equipment' field")

        # Use pydexpi for full validation if available
        # Per pyDEXPI API, use JsonSerializer.dict_to_model() for conversion
        # Skip pydexpi validation for minimal/empty models - it requires full DEXPI structure
        has_content = (
            model.get("equipment") or model.get("piping_network_segments") or model.get("instrumentation")
        )
        if self._pydexpi_available and self.json_serializer and has_content:
            try:
                self.json_serializer.dict_to_model(model)
            except Exception as e:
                violations.append(f"pydexpi schema validation failed: {e}")
        elif strict:
            # Strict validation requires pydexpi
            raise MissingDependencyError(
                "pydexpi",
                required_for="strict DEXPI model validation",
            )

        if violations:
            if strict:
                raise ValidationError(
                    "DEXPI model validation failed",
                    violations=violations,
                )
            return False

        return True
