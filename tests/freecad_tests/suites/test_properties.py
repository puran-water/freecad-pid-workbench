"""Test property synchronization between FreeCAD objects.

These tests verify that property changes synchronize correctly,
particularly the bidirectional sync between PositionX/Y and Placement.Base.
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


def register_property_tests(runner: "TestRunner") -> None:
    """Register property synchronization tests."""

    runner.register_setup(_setup_test_document)
    runner.register_teardown(_teardown_test_document)

    def test_position_to_placement_sync(ctx: "AssertionContext") -> None:
        """Test PositionX/Y changes update Placement.Base."""
        from PIDWorkbench.objects import make_pid_component

        doc = App.ActiveDocument
        comp = make_pid_component(doc, "TestComp")

        # Set position via properties
        comp.PositionX = 100.0
        comp.PositionY = 200.0
        doc.recompute()

        # Verify Placement.Base was updated
        ctx.assert_equal(
            comp.Placement.Base.x,
            100.0,
            "Placement.Base.x should match PositionX",
        )
        ctx.assert_equal(
            comp.Placement.Base.y,
            200.0,
            "Placement.Base.y should match PositionY",
        )

    def test_placement_to_position_sync(ctx: "AssertionContext") -> None:
        """Test Placement.Base changes update PositionX/Y."""
        from PIDWorkbench.objects import make_pid_component

        doc = App.ActiveDocument
        comp = make_pid_component(doc, "TestComp")

        # Set position via Placement
        comp.Placement = App.Placement(
            App.Vector(150.0, 250.0, 0),
            App.Rotation(App.Vector(0, 0, 1), 0),
        )
        doc.recompute()

        # Verify individual properties were updated
        ctx.assert_equal(
            comp.PositionX,
            150.0,
            "PositionX should match Placement.Base.x",
        )
        ctx.assert_equal(
            comp.PositionY,
            250.0,
            "PositionY should match Placement.Base.y",
        )

    def test_rotation_property(ctx: "AssertionContext") -> None:
        """Test Rotation property stores correctly."""
        from PIDWorkbench.objects import make_pid_component

        doc = App.ActiveDocument
        comp = make_pid_component(doc, "TestComp")

        comp.Rotation = 90.0
        doc.recompute()

        ctx.assert_equal(comp.Rotation, 90.0, "Rotation should be 90.0")
        ctx.assert_has_attr(comp.Placement, "Rotation", "Placement should have Rotation")

    def test_line_from_port_updates_node_id(ctx: "AssertionContext") -> None:
        """Test that setting FromPort updates FromNodeId."""
        from PIDWorkbench.objects import make_pid_line, make_pid_port

        doc = App.ActiveDocument
        port = make_pid_port(doc, "Port1")
        port.DexpiNodeId = "node-001"

        line = make_pid_line(doc, "L-001")
        line.FromPort = port
        doc.recompute()

        ctx.assert_equal(
            line.FromNodeId,
            "node-001",
            "FromNodeId should match FromPort.DexpiNodeId",
        )

    def test_line_to_port_updates_node_id(ctx: "AssertionContext") -> None:
        """Test that setting ToPort updates ToNodeId."""
        from PIDWorkbench.objects import make_pid_line, make_pid_port

        doc = App.ActiveDocument
        port = make_pid_port(doc, "Port2")
        port.DexpiNodeId = "node-002"

        line = make_pid_line(doc, "L-001")
        line.ToPort = port
        doc.recompute()

        ctx.assert_equal(
            line.ToNodeId,
            "node-002",
            "ToNodeId should match ToPort.DexpiNodeId",
        )

    def test_port_local_position(ctx: "AssertionContext") -> None:
        """Test port local position properties."""
        from PIDWorkbench.objects import make_pid_port

        doc = App.ActiveDocument
        port = make_pid_port(doc, "TestPort")

        port.LocalX = 10.0
        port.LocalY = -20.0
        doc.recompute()

        ctx.assert_equal(port.LocalX, 10.0, "LocalX should be 10.0")
        ctx.assert_equal(port.LocalY, -20.0, "LocalY should be -20.0")

    def test_port_direction_property(ctx: "AssertionContext") -> None:
        """Test port direction property."""
        from PIDWorkbench.objects import make_pid_port

        doc = App.ActiveDocument
        port = make_pid_port(doc, "TestPort")

        # Direction is a string property (left, right, up, down)
        port.Direction = "right"
        doc.recompute()

        ctx.assert_equal(port.Direction, "right", "Direction should be 'right'")

    def test_component_metajson(ctx: "AssertionContext") -> None:
        """Test MetaJson property stores JSON correctly."""
        from PIDWorkbench.objects import make_pid_component
        import json

        doc = App.ActiveDocument
        comp = make_pid_component(doc, "TestComp")

        test_meta = {"custom_attr": "value", "number": 42}
        comp.MetaJson = json.dumps(test_meta)
        doc.recompute()

        stored = json.loads(comp.MetaJson)
        ctx.assert_equal(stored["custom_attr"], "value", "custom_attr should be preserved")
        ctx.assert_equal(stored["number"], 42, "number should be preserved")

    def test_line_waypoints_property(ctx: "AssertionContext") -> None:
        """Test Waypoints property stores vector list."""
        from PIDWorkbench.objects import make_pid_line

        doc = App.ActiveDocument
        line = make_pid_line(doc, "L-001")

        waypoints = [
            App.Vector(0, 0, 0),
            App.Vector(100, 0, 0),
            App.Vector(100, 100, 0),
        ]
        line.Waypoints = waypoints
        doc.recompute()

        ctx.assert_equal(len(line.Waypoints), 3, "Should have 3 waypoints")
        ctx.assert_equal(line.Waypoints[0].x, 0.0, "First waypoint x should be 0")
        ctx.assert_equal(line.Waypoints[1].x, 100.0, "Second waypoint x should be 100")
        ctx.assert_equal(line.Waypoints[2].y, 100.0, "Third waypoint y should be 100")

    def test_project_dexpi_json(ctx: "AssertionContext") -> None:
        """Test DexpiJson property stores JSON correctly."""
        from PIDWorkbench.objects import make_pid_project
        import json

        doc = App.ActiveDocument
        project = make_pid_project(doc, "TestProject")

        test_model = {
            "equipment": [{"id": "eq-001", "tag": "P-101"}],
            "connections": [],
        }
        project.DexpiJson = json.dumps(test_model)
        doc.recompute()

        stored = json.loads(project.DexpiJson)
        ctx.assert_equal(len(stored["equipment"]), 1, "Should have 1 equipment")
        ctx.assert_equal(stored["equipment"][0]["tag"], "P-101", "Tag should match")

    # Register tests
    runner.register_test("test_position_to_placement_sync", test_position_to_placement_sync, "properties")
    runner.register_test("test_placement_to_position_sync", test_placement_to_position_sync, "properties")
    runner.register_test("test_rotation_property", test_rotation_property, "properties")
    runner.register_test("test_line_from_port_updates_node_id", test_line_from_port_updates_node_id, "properties")
    runner.register_test("test_line_to_port_updates_node_id", test_line_to_port_updates_node_id, "properties")
    runner.register_test("test_port_local_position", test_port_local_position, "properties")
    runner.register_test("test_port_direction_property", test_port_direction_property, "properties")
    runner.register_test("test_component_metajson", test_component_metajson, "properties")
    runner.register_test("test_line_waypoints_property", test_line_waypoints_property, "properties")
    runner.register_test("test_project_dexpi_json", test_project_dexpi_json, "properties")
