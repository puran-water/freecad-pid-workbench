"""Smoke tests for basic workbench loading verification.

These tests verify that the workbench can be loaded and initialized
correctly in FreeCAD. They are designed to catch issues like the
'register_commands not defined' error that can occur on cold starts.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext, TestRunner


def register_smoke_tests(runner: "TestRunner") -> None:
    """Register smoke tests for workbench loading."""

    def test_freecad_available(ctx: "AssertionContext") -> None:
        """Test that FreeCAD is available."""
        try:
            import FreeCAD as App

            ctx.assert_true(App is not None, "FreeCAD should be importable")
            ctx.assert_has_attr(App, "Version", "FreeCAD should have Version")
            version = App.Version()
            ctx.assert_true(len(version) > 0, "FreeCAD version should not be empty")
        except ImportError as e:
            ctx.assert_true(False, f"FreeCAD import failed: {e}")

    def test_freecadgui_available(ctx: "AssertionContext") -> None:
        """Test that FreeCADGui is available."""
        try:
            import FreeCADGui as Gui

            ctx.assert_true(Gui is not None, "FreeCADGui should be importable")
            ctx.assert_has_attr(Gui, "listWorkbenches", "Gui should have listWorkbenches")
        except ImportError as e:
            ctx.assert_true(False, f"FreeCADGui import failed: {e}")

    def test_workbench_registered(ctx: "AssertionContext") -> None:
        """Test that PIDWorkbench is registered with FreeCAD."""
        import FreeCADGui as Gui

        workbenches = Gui.listWorkbenches()
        ctx.assert_in(
            "PIDWorkbench",
            workbenches,
            "PIDWorkbench should be in registered workbenches",
        )

    def test_workbench_activation(ctx: "AssertionContext") -> None:
        """Test that PIDWorkbench can be activated."""
        import FreeCADGui as Gui

        try:
            Gui.activateWorkbench("PIDWorkbench")
            ctx.assert_true(True, "Workbench activation succeeded")
        except Exception as e:
            ctx.assert_true(False, f"Workbench activation failed: {e}")

    def test_commands_registered(ctx: "AssertionContext") -> None:
        """Test that PID commands are registered after workbench activation."""
        import FreeCADGui as Gui

        # Ensure workbench is activated
        Gui.activateWorkbench("PIDWorkbench")

        # Import command registration function and ensure it's called
        from PIDWorkbench.commands import COMMAND_IDS, register_commands

        register_commands()

        # Check all expected commands are registered
        all_commands = Gui.listCommands()
        for cmd_id in COMMAND_IDS:
            ctx.assert_in(
                cmd_id, all_commands, f"Command {cmd_id} should be registered"
            )

    def test_register_commands_importable(ctx: "AssertionContext") -> None:
        """Test that register_commands can be imported (catches the original bug)."""
        try:
            from PIDWorkbench.commands import register_commands

            ctx.assert_not_none(
                register_commands, "register_commands should be importable"
            )
            ctx.assert_true(
                callable(register_commands), "register_commands should be callable"
            )
        except NameError as e:
            ctx.assert_true(False, f"NameError importing register_commands: {e}")
        except ImportError as e:
            ctx.assert_true(False, f"ImportError importing register_commands: {e}")

    # Register all smoke tests
    runner.register_test("test_freecad_available", test_freecad_available, "smoke")
    runner.register_test("test_freecadgui_available", test_freecadgui_available, "smoke")
    runner.register_test("test_workbench_registered", test_workbench_registered, "smoke")
    runner.register_test("test_workbench_activation", test_workbench_activation, "smoke")
    runner.register_test("test_commands_registered", test_commands_registered, "smoke")
    runner.register_test(
        "test_register_commands_importable", test_register_commands_importable, "smoke"
    )
