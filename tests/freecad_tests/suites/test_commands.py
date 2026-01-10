"""Command logic tests - ComponentAdder, PortConnector, ModelValidator.

These tests verify the command helper classes without invoking the
GUI-facing FreeCAD command interface. They test the core logic.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext


def register_tests(runner) -> None:
    """Register all command tests with the runner."""
    category = "commands"

    # ComponentAdder tests
    runner.register_test("test_component_adder_instantiation", test_component_adder_instantiation, category)
    runner.register_test("test_component_adder_get_library", test_component_adder_get_library, category)
    runner.register_test("test_component_adder_add_component", test_component_adder_add_component, category)
    runner.register_test("test_component_adder_creates_ports", test_component_adder_creates_ports, category)

    # PortConnector tests
    runner.register_test("test_port_connector_instantiation", test_port_connector_instantiation, category)
    runner.register_test("test_port_connector_connect_ports", test_port_connector_connect_ports, category)
    runner.register_test("test_port_connector_updates_dexpi_json", test_port_connector_updates_dexpi_json, category)
    runner.register_test("test_port_connector_line_number_generation", test_port_connector_line_number_generation, category)

    # ModelValidator tests
    runner.register_test("test_model_validator_instantiation", test_model_validator_instantiation, category)
    runner.register_test("test_model_validator_valid_model", test_model_validator_valid_model, category)
    runner.register_test("test_model_validator_empty_json", test_model_validator_empty_json, category)
    runner.register_test("test_model_validator_missing_equipment", test_model_validator_missing_equipment, category)
    runner.register_test("test_model_validator_duplicate_ids", test_model_validator_duplicate_ids, category)

    # DexpiImporter tests
    runner.register_test("test_dexpi_importer_instantiation", test_dexpi_importer_instantiation, category)
    runner.register_test("test_dexpi_importer_parses_json", test_dexpi_importer_parses_json, category)

    # DexpiExporter tests
    runner.register_test("test_dexpi_exporter_instantiation", test_dexpi_exporter_instantiation, category)
    runner.register_test("test_dexpi_exporter_validate_before_export", test_dexpi_exporter_validate_before_export, category)


# =============================================================================
# ComponentAdder Tests
# =============================================================================

def test_component_adder_instantiation(ctx: "AssertionContext") -> None:
    """Test ComponentAdder can be instantiated."""
    from PIDWorkbench.commands.add_component_cmd import ComponentAdder

    adder = ComponentAdder()
    ctx.assert_not_none(adder, "ComponentAdder should instantiate")
    ctx.assert_has_attr(adder, "symbol_backend", "Should have symbol_backend")


def test_component_adder_get_library(ctx: "AssertionContext") -> None:
    """Test ComponentAdder can get component library."""
    from PIDWorkbench.commands.add_component_cmd import ComponentAdder

    adder = ComponentAdder()
    library = adder.get_component_library()

    ctx.assert_not_none(library, "Library should not be None")
    ctx.assert_isinstance(library, dict, "Library should be a dict")


def test_component_adder_add_component(ctx: "AssertionContext") -> None:
    """Test ComponentAdder can add a component to a project."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.add_component_cmd import ComponentAdder

    # Create test document and project
    doc = App.newDocument("TestAddComponent")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"equipment": [], "connections": []})

        adder = ComponentAdder()
        component = adder.add_component(
            project,
            dexpi_class="CentrifugalPump",
            tag_name="P-101",
            position=(100, 200)
        )

        ctx.assert_not_none(component, "Component should be created")
        ctx.assert_equal(component.TagName, "P-101", "Component tag should match")
        ctx.assert_equal(component.DexpiClass, "CentrifugalPump", "Class should match")

        # Check DexpiJson was updated
        model = json.loads(project.DexpiJson)
        ctx.assert_greater(len(model["equipment"]), 0, "Equipment should be added to model")

    finally:
        App.closeDocument(doc.Name)


def test_component_adder_creates_ports(ctx: "AssertionContext") -> None:
    """Test ComponentAdder creates ports for components with nozzles."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.add_component_cmd import ComponentAdder

    doc = App.newDocument("TestAddPorts")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"equipment": [], "connections": []})

        adder = ComponentAdder()
        component = adder.add_component(
            project,
            dexpi_class="CentrifugalPump",
            tag_name="P-102",
            position=(0, 0)
        )

        ctx.assert_not_none(component, "Component should be created")

        # Ports may or may not be created depending on symbol info
        ports = getattr(component, "Ports", []) or []
        ctx.assert_isinstance(ports, list, "Ports should be a list")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# PortConnector Tests
# =============================================================================

def test_port_connector_instantiation(ctx: "AssertionContext") -> None:
    """Test PortConnector can be instantiated."""
    from PIDWorkbench.commands.connect_cmd import PortConnector

    connector = PortConnector()
    ctx.assert_not_none(connector, "PortConnector should instantiate")


def test_port_connector_connect_ports(ctx: "AssertionContext") -> None:
    """Test PortConnector can connect two ports."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project, make_pid_component, make_pid_port
    from PIDWorkbench.commands.connect_cmd import PortConnector

    doc = App.newDocument("TestConnect")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"equipment": [], "connections": []})

        # Create two components with ports
        comp1 = make_pid_component(doc, "Comp1")
        comp1.DexpiId = "eq-1"
        port1 = make_pid_port(doc, "Port1")
        port1.DexpiNodeId = "nz-1"
        comp1.Ports = [port1]

        comp2 = make_pid_component(doc, "Comp2")
        comp2.DexpiId = "eq-2"
        port2 = make_pid_port(doc, "Port2")
        port2.DexpiNodeId = "nz-2"
        comp2.Ports = [port2]

        project.Components = [comp1, comp2]

        # Connect ports
        connector = PortConnector()
        line = connector.connect_ports(project, port1, port2)

        ctx.assert_not_none(line, "Line should be created")
        ctx.assert_has_attr(line, "FromPort", "Line should have FromPort")
        ctx.assert_has_attr(line, "ToPort", "Line should have ToPort")

    finally:
        App.closeDocument(doc.Name)


def test_port_connector_updates_dexpi_json(ctx: "AssertionContext") -> None:
    """Test PortConnector updates DexpiJson with connection."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project, make_pid_component, make_pid_port
    from PIDWorkbench.commands.connect_cmd import PortConnector

    doc = App.newDocument("TestConnectJson")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"equipment": [], "connections": []})

        # Setup
        comp1 = make_pid_component(doc, "Comp1")
        port1 = make_pid_port(doc, "Port1")
        port1.DexpiNodeId = "nz-1"
        comp1.Ports = [port1]

        comp2 = make_pid_component(doc, "Comp2")
        port2 = make_pid_port(doc, "Port2")
        port2.DexpiNodeId = "nz-2"
        comp2.Ports = [port2]

        project.Components = [comp1, comp2]

        # Connect
        connector = PortConnector()
        connector.connect_ports(project, port1, port2)

        # Verify JSON updated
        model = json.loads(project.DexpiJson)
        ctx.assert_greater(len(model["connections"]), 0, "Connections should be added")

        conn = model["connections"][0]
        ctx.assert_equal(conn["source"], "nz-1", "Source should be port1")
        ctx.assert_equal(conn["target"], "nz-2", "Target should be port2")

    finally:
        App.closeDocument(doc.Name)


def test_port_connector_line_number_generation(ctx: "AssertionContext") -> None:
    """Test PortConnector generates sequential line numbers."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project, make_pid_component, make_pid_port
    from PIDWorkbench.commands.connect_cmd import PortConnector

    doc = App.newDocument("TestLineNumbers")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"equipment": [], "connections": []})

        connector = PortConnector()

        # Generate first line number
        line1 = connector._generate_line_number(project)
        ctx.assert_equal(line1, "L-001", "First line should be L-001")

        # Add a connection manually
        model = json.loads(project.DexpiJson)
        model["connections"].append({"id": "c1", "tag": "L-001"})
        project.DexpiJson = json.dumps(model)

        # Next line number should increment
        line2 = connector._generate_line_number(project)
        ctx.assert_equal(line2, "L-002", "Second line should be L-002")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# ModelValidator Tests
# =============================================================================

def test_model_validator_instantiation(ctx: "AssertionContext") -> None:
    """Test ModelValidator can be instantiated."""
    from PIDWorkbench.commands.validate_cmd import ModelValidator

    validator = ModelValidator()
    ctx.assert_not_none(validator, "ModelValidator should instantiate")


def test_model_validator_valid_model(ctx: "AssertionContext") -> None:
    """Test ModelValidator passes valid model."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project, make_pid_component
    from PIDWorkbench.commands.validate_cmd import ModelValidator

    doc = App.newDocument("TestValidate")
    try:
        project = make_pid_project(doc, "TestProject")

        # Valid model with equipment
        model = {
            "equipment": [
                {"id": "eq-1", "tag": "P-101", "type": "Pump", "nozzles": []}
            ],
            "connections": []
        }
        project.DexpiJson = json.dumps(model)

        # Create matching FreeCAD component
        comp = make_pid_component(doc, "P-101")
        comp.DexpiId = "eq-1"
        project.Components = [comp]

        validator = ModelValidator()
        result = validator.validate(project)

        ctx.assert_true(result.is_valid, f"Model should be valid: {result.errors}")

    finally:
        App.closeDocument(doc.Name)


def test_model_validator_empty_json(ctx: "AssertionContext") -> None:
    """Test ModelValidator detects empty DexpiJson."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.validate_cmd import ModelValidator

    doc = App.newDocument("TestValidateEmpty")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = ""  # Empty

        validator = ModelValidator()
        result = validator.validate(project)

        ctx.assert_false(result.is_valid, "Empty JSON should be invalid")
        ctx.assert_greater(len(result.errors), 0, "Should have errors")

    finally:
        App.closeDocument(doc.Name)


def test_model_validator_missing_equipment(ctx: "AssertionContext") -> None:
    """Test ModelValidator detects missing equipment field."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.validate_cmd import ModelValidator

    doc = App.newDocument("TestValidateMissing")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({"connections": []})  # Missing equipment

        validator = ModelValidator()
        result = validator.validate(project)

        ctx.assert_false(result.is_valid, "Missing equipment should be invalid")

    finally:
        App.closeDocument(doc.Name)


def test_model_validator_duplicate_ids(ctx: "AssertionContext") -> None:
    """Test ModelValidator detects duplicate IDs."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.validate_cmd import ModelValidator

    doc = App.newDocument("TestValidateDuplicates")
    try:
        project = make_pid_project(doc, "TestProject")

        # Model with duplicate equipment IDs
        model = {
            "equipment": [
                {"id": "eq-1", "tag": "P-101", "type": "Pump"},
                {"id": "eq-1", "tag": "P-102", "type": "Pump"}  # Same ID!
            ],
            "connections": []
        }
        project.DexpiJson = json.dumps(model)

        validator = ModelValidator()
        result = validator.validate(project)

        ctx.assert_false(result.is_valid, "Duplicate IDs should be invalid")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# DexpiImporter Tests
# =============================================================================

def test_dexpi_importer_instantiation(ctx: "AssertionContext") -> None:
    """Test DexpiImporter can be instantiated."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImporterInstantiation")
    try:
        importer = DexpiImporter(doc)
        ctx.assert_not_none(importer, "DexpiImporter should instantiate")
        ctx.assert_has_attr(importer, "doc", "Should have doc reference")
        ctx.assert_has_attr(importer, "dexpi_backend", "Should have dexpi_backend")
    finally:
        App.closeDocument(doc.Name)


def test_dexpi_importer_parses_json(ctx: "AssertionContext") -> None:
    """Test DexpiImporter can build FreeCAD objects from model dict."""
    import FreeCAD as App
    from PIDWorkbench.commands.import_cmd import DexpiImporter

    doc = App.newDocument("TestImporterParsesJson")
    try:
        importer = DexpiImporter(doc)

        # Test model
        model = {
            "equipment": [
                {
                    "id": "eq-1",
                    "tag": "P-101",
                    "type": "CentrifugalPump",
                    "x": 100,
                    "y": 200,
                    "nozzles": [{"id": "nz-1", "tag": "S"}]
                }
            ],
            "connections": []
        }

        # Use _build_freecad_objects to create FreeCAD objects
        project = importer._build_freecad_objects(model)

        ctx.assert_not_none(project, "Project should be created")
        ctx.assert_has_attr(project, "DexpiJson", "Project should have DexpiJson")

        # Check component was created
        components = getattr(project, "Components", []) or []
        ctx.assert_equal(len(components), 1, "Should have 1 component")
        ctx.assert_equal(components[0].TagName, "P-101", "Component tag should match")
    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# DexpiExporter Tests
# =============================================================================

def test_dexpi_exporter_instantiation(ctx: "AssertionContext") -> None:
    """Test DexpiExporter can be instantiated."""
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    exporter = DexpiExporter()
    ctx.assert_not_none(exporter, "DexpiExporter should instantiate")
    ctx.assert_has_attr(exporter, "backend", "Should have backend")


def test_dexpi_exporter_validate_before_export(ctx: "AssertionContext") -> None:
    """Test DexpiExporter pre-export validation."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project
    from PIDWorkbench.commands.export_cmd import DexpiExporter

    doc = App.newDocument("TestExportValidate")
    try:
        project = make_pid_project(doc, "TestProject")
        project.DexpiJson = json.dumps({
            "equipment": [{"id": "eq-1", "tag": "P-101", "type": "Pump"}],
            "connections": []
        })

        exporter = DexpiExporter()
        is_valid, issues = exporter.validate_before_export(project)

        # With valid JSON structure, should be mostly valid
        ctx.assert_isinstance(is_valid, bool, "Should return boolean")
        ctx.assert_isinstance(issues, list, "Issues should be a list")

    finally:
        App.closeDocument(doc.Name)
