"""Test FreeCAD object factory functions.

These tests verify that the factory functions correctly create
FreeCAD objects with all expected properties.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext, TestRunner

import FreeCAD as App


def _setup_test_document() -> None:
    """Create a fresh document for testing."""
    if App.ActiveDocument:
        App.closeDocument(App.ActiveDocument.Name)
    App.newDocument("TestDoc")


def _teardown_test_document() -> None:
    """Close the test document."""
    if App.ActiveDocument:
        App.closeDocument(App.ActiveDocument.Name)


def register_factory_tests(runner: "TestRunner") -> None:
    """Register all factory tests."""

    # Setup and teardown for document management
    runner.register_setup(_setup_test_document)
    runner.register_teardown(_teardown_test_document)

    def test_make_pid_project(ctx: "AssertionContext") -> None:
        """Test creating a PIDProject object."""
        from PIDWorkbench.objects import make_pid_project

        doc = App.ActiveDocument
        project = make_pid_project(doc, "TestProject")

        ctx.assert_not_none(project, "make_pid_project should return object")
        ctx.assert_equal(project.Name, "TestProject", "Object name should match")

        # Check required properties exist
        ctx.assert_has_attr(project, "DexpiJson", "Should have DexpiJson property")
        ctx.assert_has_attr(project, "ProjectName", "Should have ProjectName property")
        ctx.assert_has_attr(project, "DrawingNumber", "Should have DrawingNumber property")
        ctx.assert_has_attr(project, "Revision", "Should have Revision property")
        ctx.assert_has_attr(project, "Components", "Should have Components property")
        ctx.assert_has_attr(project, "Lines", "Should have Lines property")

        # Check default values
        ctx.assert_equal(project.Revision, "A", "Default revision should be 'A'")
        ctx.assert_equal(len(project.Components), 0, "Components should be empty initially")
        ctx.assert_equal(len(project.Lines), 0, "Lines should be empty initially")

    def test_make_pid_component(ctx: "AssertionContext") -> None:
        """Test creating a PIDComponent object."""
        from PIDWorkbench.objects import make_pid_component

        doc = App.ActiveDocument
        component = make_pid_component(doc, "TestComponent")

        ctx.assert_not_none(component, "make_pid_component should return object")

        # Check required properties
        ctx.assert_has_attr(component, "DexpiId", "Should have DexpiId")
        ctx.assert_has_attr(component, "DexpiClass", "Should have DexpiClass")
        ctx.assert_has_attr(component, "TagName", "Should have TagName")
        ctx.assert_has_attr(component, "PositionX", "Should have PositionX")
        ctx.assert_has_attr(component, "PositionY", "Should have PositionY")
        ctx.assert_has_attr(component, "Rotation", "Should have Rotation")
        ctx.assert_has_attr(component, "Ports", "Should have Ports")
        ctx.assert_has_attr(component, "Placement", "Should have Placement")
        ctx.assert_has_attr(component, "SymbolId", "Should have SymbolId")
        ctx.assert_has_attr(component, "MetaJson", "Should have MetaJson")

        # Check initial values
        ctx.assert_equal(component.PositionX, 0.0, "Initial PositionX should be 0")
        ctx.assert_equal(component.PositionY, 0.0, "Initial PositionY should be 0")
        ctx.assert_equal(component.Rotation, 0.0, "Initial Rotation should be 0")
        ctx.assert_equal(len(component.Ports), 0, "Ports should be empty initially")

    def test_make_pid_port(ctx: "AssertionContext") -> None:
        """Test creating a PIDPort object."""
        from PIDWorkbench.objects import make_pid_port

        doc = App.ActiveDocument
        port = make_pid_port(doc, "TestPort")

        ctx.assert_not_none(port, "make_pid_port should return object")

        # Check required properties
        ctx.assert_has_attr(port, "DexpiNodeId", "Should have DexpiNodeId")
        ctx.assert_has_attr(port, "DexpiOwnerId", "Should have DexpiOwnerId")
        ctx.assert_has_attr(port, "PortTag", "Should have PortTag")
        ctx.assert_has_attr(port, "PortIndex", "Should have PortIndex")
        ctx.assert_has_attr(port, "PortKind", "Should have PortKind")
        ctx.assert_has_attr(port, "LocalX", "Should have LocalX")
        ctx.assert_has_attr(port, "LocalY", "Should have LocalY")
        ctx.assert_has_attr(port, "Direction", "Should have Direction")
        ctx.assert_has_attr(port, "ConnectedTo", "Should have ConnectedTo")
        ctx.assert_has_attr(port, "MetaJson", "Should have MetaJson")

        # Check default values
        ctx.assert_equal(port.PortKind, "bidirectional", "Default PortKind should be 'bidirectional'")
        ctx.assert_equal(port.LocalX, 0.0, "Initial LocalX should be 0")
        ctx.assert_equal(port.LocalY, 0.0, "Initial LocalY should be 0")

    def test_make_pid_line(ctx: "AssertionContext") -> None:
        """Test creating a PIDLine object."""
        from PIDWorkbench.objects import make_pid_line

        doc = App.ActiveDocument
        line = make_pid_line(doc, "TestLine")

        ctx.assert_not_none(line, "make_pid_line should return object")

        # Check required properties
        ctx.assert_has_attr(line, "SegmentId", "Should have SegmentId")
        ctx.assert_has_attr(line, "DexpiConnectionId", "Should have DexpiConnectionId")
        ctx.assert_has_attr(line, "LineNumber", "Should have LineNumber")
        ctx.assert_has_attr(line, "FromPort", "Should have FromPort")
        ctx.assert_has_attr(line, "ToPort", "Should have ToPort")
        ctx.assert_has_attr(line, "FromNodeId", "Should have FromNodeId")
        ctx.assert_has_attr(line, "ToNodeId", "Should have ToNodeId")
        ctx.assert_has_attr(line, "Waypoints", "Should have Waypoints")
        ctx.assert_has_attr(line, "LineStyle", "Should have LineStyle")
        ctx.assert_has_attr(line, "PipeClass", "Should have PipeClass")
        ctx.assert_has_attr(line, "NominalDiameter", "Should have NominalDiameter")
        ctx.assert_has_attr(line, "MetaJson", "Should have MetaJson")

        # Check default values
        ctx.assert_equal(line.LineStyle, "solid", "Default LineStyle should be 'solid'")

    def test_project_component_linking(ctx: "AssertionContext") -> None:
        """Test linking components to a project."""
        from PIDWorkbench.objects import make_pid_project, make_pid_component

        doc = App.ActiveDocument
        project = make_pid_project(doc, "TestProject")
        comp1 = make_pid_component(doc, "P-101")
        comp2 = make_pid_component(doc, "TK-201")

        # Link components to project
        project.Components = [comp1, comp2]
        doc.recompute()

        ctx.assert_equal(len(project.Components), 2, "Should have 2 components")
        ctx.assert_in(comp1, project.Components, "comp1 should be in Components")
        ctx.assert_in(comp2, project.Components, "comp2 should be in Components")

    def test_project_line_linking(ctx: "AssertionContext") -> None:
        """Test linking lines to a project."""
        from PIDWorkbench.objects import make_pid_project, make_pid_line

        doc = App.ActiveDocument
        project = make_pid_project(doc, "TestProject")
        line1 = make_pid_line(doc, "L-001")
        line2 = make_pid_line(doc, "L-002")

        # Link lines to project
        project.Lines = [line1, line2]
        doc.recompute()

        ctx.assert_equal(len(project.Lines), 2, "Should have 2 lines")
        ctx.assert_in(line1, project.Lines, "line1 should be in Lines")
        ctx.assert_in(line2, project.Lines, "line2 should be in Lines")

    def test_component_port_linking(ctx: "AssertionContext") -> None:
        """Test linking ports to a component."""
        from PIDWorkbench.objects import make_pid_component, make_pid_port

        doc = App.ActiveDocument
        component = make_pid_component(doc, "P-101")
        port1 = make_pid_port(doc, "N1")
        port2 = make_pid_port(doc, "N2")

        # Link ports to component
        component.Ports = [port1, port2]
        doc.recompute()

        ctx.assert_equal(len(component.Ports), 2, "Should have 2 ports")
        ctx.assert_in(port1, component.Ports, "port1 should be in Ports")
        ctx.assert_in(port2, component.Ports, "port2 should be in Ports")

    def test_line_port_linking(ctx: "AssertionContext") -> None:
        """Test linking ports to a line."""
        from PIDWorkbench.objects import make_pid_line, make_pid_port

        doc = App.ActiveDocument
        port1 = make_pid_port(doc, "Port1")
        port1.DexpiNodeId = "node-001"
        port2 = make_pid_port(doc, "Port2")
        port2.DexpiNodeId = "node-002"

        line = make_pid_line(doc, "L-001")
        line.FromPort = port1
        line.ToPort = port2
        doc.recompute()

        ctx.assert_equal(line.FromPort, port1, "FromPort should be port1")
        ctx.assert_equal(line.ToPort, port2, "ToPort should be port2")

    def test_component_property_assignment(ctx: "AssertionContext") -> None:
        """Test assigning properties to a component."""
        from PIDWorkbench.objects import make_pid_component

        doc = App.ActiveDocument
        component = make_pid_component(doc, "TestComp")

        # Assign properties
        component.DexpiId = "eq-001"
        component.DexpiClass = "CentrifugalPump"
        component.TagName = "P-101"
        component.SymbolId = "pump_centrifugal"
        doc.recompute()

        ctx.assert_equal(component.DexpiId, "eq-001", "DexpiId should match")
        ctx.assert_equal(component.DexpiClass, "CentrifugalPump", "DexpiClass should match")
        ctx.assert_equal(component.TagName, "P-101", "TagName should match")
        ctx.assert_equal(component.SymbolId, "pump_centrifugal", "SymbolId should match")

    def test_project_metadata_assignment(ctx: "AssertionContext") -> None:
        """Test assigning metadata to a project."""
        from PIDWorkbench.objects import make_pid_project

        doc = App.ActiveDocument
        project = make_pid_project(doc, "TestProject")

        # Assign metadata
        project.ProjectName = "Test WWTP"
        project.DrawingNumber = "P&ID-001"
        project.Revision = "B"
        doc.recompute()

        ctx.assert_equal(project.ProjectName, "Test WWTP", "ProjectName should match")
        ctx.assert_equal(project.DrawingNumber, "P&ID-001", "DrawingNumber should match")
        ctx.assert_equal(project.Revision, "B", "Revision should match")

    # Register tests
    runner.register_test("test_make_pid_project", test_make_pid_project, "factories")
    runner.register_test("test_make_pid_component", test_make_pid_component, "factories")
    runner.register_test("test_make_pid_port", test_make_pid_port, "factories")
    runner.register_test("test_make_pid_line", test_make_pid_line, "factories")
    runner.register_test("test_project_component_linking", test_project_component_linking, "factories")
    runner.register_test("test_project_line_linking", test_project_line_linking, "factories")
    runner.register_test("test_component_port_linking", test_component_port_linking, "factories")
    runner.register_test("test_line_port_linking", test_line_port_linking, "factories")
    runner.register_test("test_component_property_assignment", test_component_property_assignment, "factories")
    runner.register_test("test_project_metadata_assignment", test_project_metadata_assignment, "factories")
