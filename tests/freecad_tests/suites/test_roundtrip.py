"""Import/Export round-trip tests.

These tests verify that:
1. Importing a model creates correct FreeCAD objects
2. Exporting recreates the original model structure
3. Positions, topology, and metadata are preserved
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext


def register_tests(runner) -> None:
    """Register all round-trip tests with the runner."""
    category = "roundtrip"

    # Import tests
    runner.register_test("test_import_creates_project", test_import_creates_project, category)
    runner.register_test("test_import_creates_components", test_import_creates_components, category)
    runner.register_test("test_import_creates_ports", test_import_creates_ports, category)
    runner.register_test("test_import_creates_lines", test_import_creates_lines, category)
    runner.register_test("test_import_preserves_positions", test_import_preserves_positions, category)
    runner.register_test("test_import_preserves_metadata", test_import_preserves_metadata, category)

    # Export tests
    runner.register_test("test_export_json_creates_file", test_export_json_creates_file, category)
    runner.register_test("test_export_preserves_equipment", test_export_preserves_equipment, category)
    runner.register_test("test_export_preserves_connections", test_export_preserves_connections, category)
    runner.register_test("test_export_preserves_layout", test_export_preserves_layout, category)

    # Full round-trip tests
    runner.register_test("test_roundtrip_json_topology", test_roundtrip_json_topology, category)
    runner.register_test("test_roundtrip_json_positions", test_roundtrip_json_positions, category)

    # XML import tests
    runner.register_test("test_xml_import_via_backend", test_xml_import_via_backend, category)
    runner.register_test("test_xml_import_via_importer", test_xml_import_via_importer, category)
    runner.register_test("test_xml_import_preserves_connections", test_xml_import_preserves_connections, category)


# Sample DEXPI model for testing
SAMPLE_MODEL = {
    "metadata": {
        "project_name": "Test Project",
        "drawing_number": "P&ID-001",
        "revision": "A"
    },
    "equipment": [
        {
            "id": "eq-001",
            "tag": "P-101",
            "type": "CentrifugalPump",
            "x": 100.0,
            "y": 200.0,
            "nozzles": [
                {"id": "nz-001", "tag": "Suction", "x": -20, "y": 0},
                {"id": "nz-002", "tag": "Discharge", "x": 20, "y": 0}
            ],
            "attributes": {"manufacturer": "Acme Corp"}
        },
        {
            "id": "eq-002",
            "tag": "TK-101",
            "type": "Tank",
            "x": 300.0,
            "y": 200.0,
            "nozzles": [
                {"id": "nz-003", "tag": "Inlet", "x": 0, "y": 30}
            ],
            "attributes": {}
        }
    ],
    "connections": [
        {
            "id": "conn-001",
            "connection_id": "conn-001-uuid",
            "tag": "L-001",
            "source": "nz-002",
            "target": "nz-003",
            "waypoints": [
                {"x": 120.0, "y": 200.0},
                {"x": 200.0, "y": 200.0},
                {"x": 200.0, "y": 230.0},
                {"x": 300.0, "y": 230.0}
            ],
            "attributes": {"lineNumber": "L-001"}
        }
    ]
}


# =============================================================================
# Import Tests
# =============================================================================

def test_import_creates_project(ctx: "AssertionContext") -> None:
    """Test that importing creates a PIDProject object."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportProject")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        ctx.assert_not_none(project, "Project should be created")
        ctx.assert_has_attr(project, "DexpiJson", "Should have DexpiJson")
        ctx.assert_has_attr(project, "ProjectName", "Should have ProjectName")

        # Check metadata
        ctx.assert_equal(project.ProjectName, "Test Project", "Project name should match")
        ctx.assert_equal(project.DrawingNumber, "P&ID-001", "Drawing number should match")

    finally:
        App.closeDocument(doc.Name)


def test_import_creates_components(ctx: "AssertionContext") -> None:
    """Test that importing creates PIDComponent objects for equipment."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportComponents")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        components = getattr(project, "Components", []) or []
        ctx.assert_equal(len(components), 2, "Should create 2 components")

        # Find pump by tag
        pump = next((c for c in components if getattr(c, "TagName", "") == "P-101"), None)
        ctx.assert_not_none(pump, "Should have pump P-101")
        ctx.assert_equal(pump.DexpiClass, "CentrifugalPump", "Class should match")

        # Find tank by tag
        tank = next((c for c in components if getattr(c, "TagName", "") == "TK-101"), None)
        ctx.assert_not_none(tank, "Should have tank TK-101")
        ctx.assert_equal(tank.DexpiClass, "Tank", "Class should match")

    finally:
        App.closeDocument(doc.Name)


def test_import_creates_ports(ctx: "AssertionContext") -> None:
    """Test that importing creates PIDPort objects for nozzles."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportPorts")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        components = getattr(project, "Components", []) or []
        pump = next((c for c in components if getattr(c, "TagName", "") == "P-101"), None)

        ctx.assert_not_none(pump, "Should have pump")
        ports = getattr(pump, "Ports", []) or []
        ctx.assert_equal(len(ports), 2, "Pump should have 2 ports")

        # Check port properties
        port_ids = [getattr(p, "DexpiNodeId", "") for p in ports]
        ctx.assert_in("nz-001", port_ids, "Should have nz-001")
        ctx.assert_in("nz-002", port_ids, "Should have nz-002")

    finally:
        App.closeDocument(doc.Name)


def test_import_creates_lines(ctx: "AssertionContext") -> None:
    """Test that importing creates PIDLine objects for connections."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportLines")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        lines = getattr(project, "Lines", []) or []
        ctx.assert_equal(len(lines), 1, "Should create 1 line")

        line = lines[0]
        ctx.assert_equal(line.LineNumber, "L-001", "Line number should match")
        ctx.assert_equal(line.FromNodeId, "nz-002", "Source should be pump discharge")
        ctx.assert_equal(line.ToNodeId, "nz-003", "Target should be tank inlet")

    finally:
        App.closeDocument(doc.Name)


def test_import_preserves_positions(ctx: "AssertionContext") -> None:
    """Test that importing preserves equipment positions."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportPositions")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        components = getattr(project, "Components", []) or []
        pump = next((c for c in components if getattr(c, "TagName", "") == "P-101"), None)

        ctx.assert_not_none(pump, "Should have pump")

        # Check position (may be in Placement or PositionX/Y)
        x = getattr(pump, "PositionX", None)
        if x is None and hasattr(pump, "Placement"):
            x = pump.Placement.Base.x

        ctx.assert_equal(x, 100.0, "X position should be preserved")

    finally:
        App.closeDocument(doc.Name)


def test_import_preserves_metadata(ctx: "AssertionContext") -> None:
    """Test that importing preserves metadata attributes."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImportMetadata")
    try:
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Check DexpiJson contains original model
        dexpi_json = getattr(project, "DexpiJson", "")
        ctx.assert_true(len(dexpi_json) > 0, "DexpiJson should not be empty")

        model = json.loads(dexpi_json)
        ctx.assert_in("equipment", model, "Model should have equipment")
        ctx.assert_equal(len(model["equipment"]), 2, "Should have 2 equipment")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# Export Tests
# =============================================================================

def test_export_json_creates_file(ctx: "AssertionContext") -> None:
    """Test that exporting creates a JSON file."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestExportFile")
    try:
        # Import first
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Export
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            result_path = exporter.export_to_json(project, output_path)
            ctx.assert_true(Path(result_path).exists(), "Export file should exist")

            # Read and verify
            with open(result_path) as f:
                exported = json.load(f)

            ctx.assert_in("equipment", exported, "Export should have equipment")

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_export_preserves_equipment(ctx: "AssertionContext") -> None:
    """Test that export preserves all equipment."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestExportEquipment")
    try:
        # Import
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Export
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            exporter.export_to_json(project, output_path)

            with open(output_path) as f:
                exported = json.load(f)

            ctx.assert_equal(
                len(exported["equipment"]),
                len(SAMPLE_MODEL["equipment"]),
                "Equipment count should match"
            )

            # Verify equipment IDs
            exported_ids = {e["id"] for e in exported["equipment"]}
            original_ids = {e["id"] for e in SAMPLE_MODEL["equipment"]}
            ctx.assert_equal(exported_ids, original_ids, "Equipment IDs should match")

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_export_preserves_connections(ctx: "AssertionContext") -> None:
    """Test that export preserves all connections."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestExportConnections")
    try:
        # Import
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Export
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            exporter.export_to_json(project, output_path)

            with open(output_path) as f:
                exported = json.load(f)

            ctx.assert_equal(
                len(exported.get("connections", [])),
                len(SAMPLE_MODEL["connections"]),
                "Connection count should match"
            )

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_export_preserves_layout(ctx: "AssertionContext") -> None:
    """Test that export preserves layout positions."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestExportLayout")
    try:
        # Import
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Export with layout
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            exporter.export_to_json(project, output_path, include_layout=True)

            with open(output_path) as f:
                exported = json.load(f)

            # Find pump in exported data
            pump = next((e for e in exported["equipment"] if e["tag"] == "P-101"), None)
            ctx.assert_not_none(pump, "Export should have pump")

            # Position should be present
            ctx.assert_in("x", pump, "Pump should have x position")
            ctx.assert_in("y", pump, "Pump should have y position")

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# Full Round-Trip Tests
# =============================================================================

def test_roundtrip_json_topology(ctx: "AssertionContext") -> None:
    """Test full import -> export round-trip preserves topology."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestRoundtripTopology")
    try:
        # Import
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Export
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            exporter.export_to_json(project, output_path)

            with open(output_path) as f:
                exported = json.load(f)

            # Verify equipment count
            ctx.assert_equal(
                len(exported["equipment"]),
                len(SAMPLE_MODEL["equipment"]),
                "Equipment count should match after round-trip"
            )

            # Verify connection topology
            if exported.get("connections") and SAMPLE_MODEL.get("connections"):
                exp_conn = exported["connections"][0]
                orig_conn = SAMPLE_MODEL["connections"][0]
                ctx.assert_equal(exp_conn["source"], orig_conn["source"], "Connection source preserved")
                ctx.assert_equal(exp_conn["target"], orig_conn["target"], "Connection target preserved")

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_roundtrip_json_positions(ctx: "AssertionContext") -> None:
    """Test full round-trip preserves equipment positions."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestRoundtripPositions")
    try:
        # Import
        importer = DexpiImporter(doc)
        project = importer._build_freecad_objects(SAMPLE_MODEL)

        # Modify position in FreeCAD
        components = getattr(project, "Components", []) or []
        pump = next((c for c in components if getattr(c, "TagName", "") == "P-101"), None)
        if pump:
            pump.PositionX = 150.0  # Changed from 100.0
            pump.PositionY = 250.0  # Changed from 200.0

        # Export
        exporter = DexpiExporter()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            output_path = f.name

        try:
            exporter.export_to_json(project, output_path, include_layout=True)

            with open(output_path) as f:
                exported = json.load(f)

            # Find pump
            exp_pump = next((e for e in exported["equipment"] if e["tag"] == "P-101"), None)
            ctx.assert_not_none(exp_pump, "Export should have pump")

            # Position should reflect FreeCAD changes
            # Note: tolerance for floating point
            x = exp_pump.get("x", 0)
            y = exp_pump.get("y", 0)
            ctx.assert_true(abs(x - 150.0) < 0.1, f"X should be ~150.0, got {x}")
            ctx.assert_true(abs(y - 250.0) < 0.1, f"Y should be ~250.0, got {y}")

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# XML Import Tests
# =============================================================================

# Path to sample XML fixture
import os
SAMPLE_XML_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
    "fixtures", "sample_pid.xml"
)


def test_xml_import_via_backend(ctx: "AssertionContext") -> None:
    """Test loading DEXPI XML via DexpiBackend."""
    from PIDWorkbench.backend.dexpi_backend import DexpiBackend

    backend = DexpiBackend()

    if not os.path.exists(SAMPLE_XML_PATH):
        ctx.assert_true(True, f"[SKIPPED] XML fixture not found: {SAMPLE_XML_PATH}")
        return

    # Load XML via backend
    model = backend.load_from_xml(SAMPLE_XML_PATH)

    ctx.assert_not_none(model, "Model should be loaded")
    ctx.assert_in("equipment", model, "Model should have equipment")

    # Check equipment count
    equipment = model.get("equipment", [])
    ctx.assert_greater_equal(len(equipment), 2, "Should have at least 2 equipment items")


def test_xml_import_via_importer(ctx: "AssertionContext") -> None:
    """Test importing DEXPI XML via DexpiImporter.import_file()."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    if not os.path.exists(SAMPLE_XML_PATH):
        ctx.assert_true(True, f"[SKIPPED] XML fixture not found: {SAMPLE_XML_PATH}")
        return

    doc = App.newDocument("TestXmlImport")
    try:
        importer = DexpiImporter(doc)
        project = importer.import_file(Path(SAMPLE_XML_PATH))

        ctx.assert_not_none(project, "Project should be created from XML")
        ctx.assert_has_attr(project, "DexpiJson", "Should have DexpiJson")

        # Check components were created
        components = getattr(project, "Components", []) or []
        ctx.assert_greater_equal(len(components), 2, "Should have at least 2 components")

        # Check for expected tags from fixture
        tags = [getattr(c, "TagName", "") for c in components]
        ctx.assert_in("TK-101", tags, "Should have TK-101")
        ctx.assert_in("P-101", tags, "Should have P-101")

    finally:
        App.closeDocument(doc.Name)


def test_xml_import_preserves_connections(ctx: "AssertionContext") -> None:
    """Test that XML import preserves piping connections."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    if not os.path.exists(SAMPLE_XML_PATH):
        ctx.assert_true(True, f"[SKIPPED] XML fixture not found: {SAMPLE_XML_PATH}")
        return

    doc = App.newDocument("TestXmlConnections")
    try:
        importer = DexpiImporter(doc)
        project = importer.import_file(Path(SAMPLE_XML_PATH))

        ctx.assert_not_none(project, "Project should be created")

        # Check lines were created
        lines = getattr(project, "Lines", []) or []
        ctx.assert_greater_equal(len(lines), 1, "Should have at least 1 line")

        # Check line has endpoints
        line = lines[0]
        ctx.assert_has_attr(line, "FromNodeId", "Line should have FromNodeId")
        ctx.assert_has_attr(line, "ToNodeId", "Line should have ToNodeId")

    finally:
        App.closeDocument(doc.Name)
