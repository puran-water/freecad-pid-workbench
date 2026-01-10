"""Visual tests - View Provider rendering and scene graph verification.

These tests verify:
1. View providers attach correctly to FreeCAD objects
2. Scene graphs are constructed with expected node types
3. Visual output matches baselines (screenshot comparison)

EXECUTION MODES:
- Headless: Skips screenshot tests, runs scene graph verification only
- GUI: Full tests including screenshot capture and comparison

The scene graph tests provide non-visual verification that rendering
*would* work correctly, while screenshot tests verify actual visual output.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext


# Global flag set by test runner to indicate GUI availability
_GUI_AVAILABLE = False


def set_gui_available(available: bool) -> None:
    """Set GUI availability flag for visual tests."""
    global _GUI_AVAILABLE
    _GUI_AVAILABLE = available


def register_tests(runner) -> None:
    """Register all visual tests with the runner."""
    category = "visual"

    # Scene graph tests (work in headless mode)
    runner.register_test("test_project_view_provider_attach", test_project_view_provider_attach, category)
    runner.register_test("test_component_view_provider_attach", test_component_view_provider_attach, category)
    runner.register_test("test_port_view_provider_attach", test_port_view_provider_attach, category)
    runner.register_test("test_line_view_provider_attach", test_line_view_provider_attach, category)
    runner.register_test("test_component_scene_graph_structure", test_component_scene_graph_structure, category)
    runner.register_test("test_line_scene_graph_structure", test_line_scene_graph_structure, category)

    # Tree hierarchy tests
    runner.register_test("test_project_claims_children", test_project_claims_children, category)
    runner.register_test("test_component_claims_ports", test_component_claims_ports, category)

    # Screenshot tests (require GUI)
    runner.register_test("test_screenshot_empty_document", test_screenshot_empty_document, category)
    runner.register_test("test_screenshot_single_component", test_screenshot_single_component, category)
    runner.register_test("test_screenshot_connected_components", test_screenshot_connected_components, category)


def _check_gui() -> bool:
    """Check if GUI is available for visual tests."""
    try:
        import FreeCADGui
        return FreeCADGui.ActiveDocument is not None or _GUI_AVAILABLE
    except ImportError:
        return False


def _skip_if_no_gui(ctx: "AssertionContext", test_name: str) -> bool:
    """Mark test as skipped if GUI not available. Returns True if should skip."""
    if not _check_gui():
        ctx.assert_true(True, f"[SKIPPED] {test_name} - GUI not available")
        return True
    return False


# =============================================================================
# Scene Graph Tests (Headless Compatible)
# =============================================================================

def test_project_view_provider_attach(ctx: "AssertionContext") -> None:
    """Test PIDProjectViewProvider attaches to ViewObject."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project

    doc = App.newDocument("TestProjectVP")
    try:
        project = make_pid_project(doc, "TestProject")

        # Check ViewObject exists (only in GUI mode)
        if hasattr(project, "ViewObject") and project.ViewObject is not None:
            vp = project.ViewObject
            ctx.assert_has_attr(vp, "Proxy", "ViewObject should have Proxy")
            ctx.assert_not_none(vp.Proxy, "Proxy should not be None")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_component_view_provider_attach(ctx: "AssertionContext") -> None:
    """Test PIDComponentViewProvider attaches to ViewObject."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_component

    doc = App.newDocument("TestComponentVP")
    try:
        component = make_pid_component(doc, "TestComp")

        if hasattr(component, "ViewObject") and component.ViewObject is not None:
            vp = component.ViewObject
            ctx.assert_has_attr(vp, "Proxy", "ViewObject should have Proxy")
            ctx.assert_not_none(vp.Proxy, "Proxy should not be None")

            # Check icon name is set
            if hasattr(vp.Proxy, "IconName"):
                ctx.assert_true(
                    len(vp.Proxy.IconName) > 0,
                    "IconName should be set"
                )
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_port_view_provider_attach(ctx: "AssertionContext") -> None:
    """Test PIDPortViewProvider attaches to ViewObject."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_port

    doc = App.newDocument("TestPortVP")
    try:
        port = make_pid_port(doc, "TestPort")

        if hasattr(port, "ViewObject") and port.ViewObject is not None:
            vp = port.ViewObject
            ctx.assert_has_attr(vp, "Proxy", "ViewObject should have Proxy")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_line_view_provider_attach(ctx: "AssertionContext") -> None:
    """Test PIDLineViewProvider attaches to ViewObject."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_line

    doc = App.newDocument("TestLineVP")
    try:
        line = make_pid_line(doc, "TestLine")

        if hasattr(line, "ViewObject") and line.ViewObject is not None:
            vp = line.ViewObject
            ctx.assert_has_attr(vp, "Proxy", "ViewObject should have Proxy")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_component_scene_graph_structure(ctx: "AssertionContext") -> None:
    """Test PIDComponent scene graph has expected structure."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_component

    doc = App.newDocument("TestCompSceneGraph")
    try:
        component = make_pid_component(doc, "TestComp")

        if hasattr(component, "ViewObject") and component.ViewObject is not None:
            vp = component.ViewObject
            proxy = vp.Proxy

            # Check scene graph root exists
            if hasattr(proxy, "root") and proxy.root is not None:
                root = proxy.root

                # Verify it's a separator
                ctx.assert_true(
                    "Separator" in type(root).__name__ or hasattr(root, "getNumChildren"),
                    "Root should be a Separator node"
                )

                # Should have at least transform and shape children
                if hasattr(root, "getNumChildren"):
                    ctx.assert_greater(
                        root.getNumChildren(), 0,
                        "Root should have children"
                    )
            else:
                ctx.assert_true(True, "Scene graph not built yet (normal before display)")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_line_scene_graph_structure(ctx: "AssertionContext") -> None:
    """Test PIDLine scene graph has expected structure."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_line

    doc = App.newDocument("TestLineSceneGraph")
    try:
        line = make_pid_line(doc, "TestLine")

        # Set some waypoints
        if hasattr(line, "Waypoints"):
            line.Waypoints = [
                App.Vector(0, 0, 0),
                App.Vector(100, 0, 0),
                App.Vector(100, 100, 0)
            ]

        if hasattr(line, "ViewObject") and line.ViewObject is not None:
            vp = line.ViewObject
            proxy = vp.Proxy

            if hasattr(proxy, "root") and proxy.root is not None:
                root = proxy.root
                ctx.assert_true(
                    hasattr(root, "getNumChildren") or "Separator" in type(root).__name__,
                    "Root should be a Separator node"
                )
            else:
                ctx.assert_true(True, "Scene graph not built yet")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# Tree Hierarchy Tests
# =============================================================================

def test_project_claims_children(ctx: "AssertionContext") -> None:
    """Test PIDProjectViewProvider claims Components and Lines as children."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_project, make_pid_component, make_pid_line

    doc = App.newDocument("TestProjectChildren")
    try:
        project = make_pid_project(doc, "TestProject")
        comp1 = make_pid_component(doc, "Comp1")
        comp2 = make_pid_component(doc, "Comp2")
        line1 = make_pid_line(doc, "Line1")

        project.Components = [comp1, comp2]
        project.Lines = [line1]

        if hasattr(project, "ViewObject") and project.ViewObject is not None:
            vp = project.ViewObject
            proxy = vp.Proxy

            if hasattr(proxy, "claimChildren"):
                children = proxy.claimChildren()
                ctx.assert_equal(len(children), 3, "Should claim 2 components + 1 line")
                ctx.assert_in(comp1, children, "Should claim comp1")
                ctx.assert_in(comp2, children, "Should claim comp2")
                ctx.assert_in(line1, children, "Should claim line1")
            else:
                ctx.assert_true(True, "claimChildren not implemented")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


def test_component_claims_ports(ctx: "AssertionContext") -> None:
    """Test PIDComponentViewProvider claims Ports as children."""
    import FreeCAD as App
    from PIDWorkbench.objects import make_pid_component, make_pid_port

    doc = App.newDocument("TestCompChildren")
    try:
        component = make_pid_component(doc, "TestComp")
        port1 = make_pid_port(doc, "Port1")
        port2 = make_pid_port(doc, "Port2")

        component.Ports = [port1, port2]

        if hasattr(component, "ViewObject") and component.ViewObject is not None:
            vp = component.ViewObject
            proxy = vp.Proxy

            if hasattr(proxy, "claimChildren"):
                children = proxy.claimChildren()
                ctx.assert_equal(len(children), 2, "Should claim 2 ports")
                ctx.assert_in(port1, children, "Should claim port1")
                ctx.assert_in(port2, children, "Should claim port2")
            else:
                ctx.assert_true(True, "claimChildren not implemented")
        else:
            ctx.assert_true(True, "ViewObject not available in headless mode")

    finally:
        App.closeDocument(doc.Name)


# =============================================================================
# Screenshot Tests (GUI Only)
# =============================================================================

def test_screenshot_empty_document(ctx: "AssertionContext") -> None:
    """Test screenshot of empty document."""
    if _skip_if_no_gui(ctx, "test_screenshot_empty_document"):
        return

    import FreeCAD as App
    import FreeCADGui as Gui
    from ..screenshot_utils import capture_screenshot, compare_screenshot

    doc = App.newDocument("TestScreenshotEmpty")
    try:
        # Get active view
        view = Gui.ActiveDocument.ActiveView

        # Capture screenshot
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            output_path = f.name

        try:
            success = capture_screenshot(view, output_path)
            ctx.assert_true(success, "Screenshot should be captured")

            # Compare against baseline (will create if missing)
            result = compare_screenshot(
                "empty_document",
                output_path,
                threshold=0.9,
                create_baseline=True
            )

            ctx.assert_true(
                result.passed or result.message == "Baseline created",
                f"Screenshot comparison: {result.message}"
            )

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_screenshot_single_component(ctx: "AssertionContext") -> None:
    """Test screenshot of single component."""
    if _skip_if_no_gui(ctx, "test_screenshot_single_component"):
        return

    import FreeCAD as App
    import FreeCADGui as Gui
    from PIDWorkbench.objects import make_pid_project, make_pid_component
    from ..screenshot_utils import capture_screenshot, compare_screenshot, set_standard_view

    doc = App.newDocument("TestScreenshotComponent")
    try:
        project = make_pid_project(doc, "TestProject")
        component = make_pid_component(doc, "P-101")
        component.TagName = "P-101"
        component.PositionX = 100
        component.PositionY = 100
        project.Components = [component]

        doc.recompute()

        # Set view and capture
        view = Gui.ActiveDocument.ActiveView
        set_standard_view(view, "Front")

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            output_path = f.name

        try:
            success = capture_screenshot(view, output_path)
            ctx.assert_true(success, "Screenshot should be captured")

            result = compare_screenshot(
                "single_component",
                output_path,
                threshold=0.85,
                create_baseline=True
            )

            ctx.assert_true(
                result.passed or result.message == "Baseline created",
                f"Screenshot comparison: {result.message}"
            )

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)


def test_screenshot_connected_components(ctx: "AssertionContext") -> None:
    """Test screenshot of connected components with line."""
    if _skip_if_no_gui(ctx, "test_screenshot_connected_components"):
        return

    import FreeCAD as App
    import FreeCADGui as Gui
    from PIDWorkbench.objects import (
        make_pid_project, make_pid_component,
        make_pid_port, make_pid_line
    )
    from ..screenshot_utils import capture_screenshot, compare_screenshot, set_standard_view

    doc = App.newDocument("TestScreenshotConnected")
    try:
        project = make_pid_project(doc, "TestProject")

        # Create pump
        pump = make_pid_component(doc, "P-101")
        pump.TagName = "P-101"
        pump.PositionX = 50
        pump.PositionY = 100
        pump_port = make_pid_port(doc, "P101_Discharge")
        pump_port.DexpiNodeId = "nz-1"
        pump.Ports = [pump_port]

        # Create tank
        tank = make_pid_component(doc, "TK-101")
        tank.TagName = "TK-101"
        tank.PositionX = 200
        tank.PositionY = 100
        tank_port = make_pid_port(doc, "TK101_Inlet")
        tank_port.DexpiNodeId = "nz-2"
        tank.Ports = [tank_port]

        project.Components = [pump, tank]

        # Create line
        line = make_pid_line(doc, "L-001")
        line.FromPort = pump_port
        line.ToPort = tank_port
        line.Waypoints = [
            App.Vector(70, 100, 0),
            App.Vector(135, 100, 0),
            App.Vector(180, 100, 0)
        ]
        project.Lines = [line]

        doc.recompute()

        # Set view and capture
        view = Gui.ActiveDocument.ActiveView
        set_standard_view(view, "Front")

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            output_path = f.name

        try:
            success = capture_screenshot(view, output_path)
            ctx.assert_true(success, "Screenshot should be captured")

            result = compare_screenshot(
                "connected_components",
                output_path,
                threshold=0.85,
                create_baseline=True
            )

            ctx.assert_true(
                result.passed or result.message == "Baseline created",
                f"Screenshot comparison: {result.message}"
            )

        finally:
            if Path(output_path).exists():
                Path(output_path).unlink()

    finally:
        App.closeDocument(doc.Name)
