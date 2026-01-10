"""Test module imports within FreeCAD environment.

These tests verify that all PIDWorkbench modules can be imported
correctly when running inside FreeCAD.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext, TestRunner


def register_import_tests(runner: "TestRunner") -> None:
    """Register all import tests."""

    def test_import_pidworkbench_package(ctx: "AssertionContext") -> None:
        """Test importing the main PIDWorkbench package."""
        import PIDWorkbench

        ctx.assert_has_attr(PIDWorkbench, "freecad_available")
        ctx.assert_has_attr(PIDWorkbench, "gui_available")
        ctx.assert_has_attr(PIDWorkbench, "vendor_available")
        ctx.assert_has_attr(PIDWorkbench, "__version__")

        # Verify functions work
        ctx.assert_true(
            PIDWorkbench.freecad_available(),
            "freecad_available() should return True in FreeCAD",
        )

    def test_import_objects_module(ctx: "AssertionContext") -> None:
        """Test importing object factories."""
        from PIDWorkbench.objects import (
            make_pid_component,
            make_pid_line,
            make_pid_port,
            make_pid_project,
        )

        ctx.assert_not_none(make_pid_project, "make_pid_project should exist")
        ctx.assert_not_none(make_pid_component, "make_pid_component should exist")
        ctx.assert_not_none(make_pid_port, "make_pid_port should exist")
        ctx.assert_not_none(make_pid_line, "make_pid_line should exist")

        ctx.assert_true(callable(make_pid_project), "make_pid_project should be callable")
        ctx.assert_true(callable(make_pid_component), "make_pid_component should be callable")
        ctx.assert_true(callable(make_pid_port), "make_pid_port should be callable")
        ctx.assert_true(callable(make_pid_line), "make_pid_line should be callable")

    def test_import_proxy_classes(ctx: "AssertionContext") -> None:
        """Test importing proxy classes for FreeCAD objects."""
        from PIDWorkbench.objects.pid_project import PIDProjectProxy
        from PIDWorkbench.objects.pid_component import PIDComponentProxy
        from PIDWorkbench.objects.pid_port import PIDPortProxy
        from PIDWorkbench.objects.pid_line import PIDLineProxy

        ctx.assert_not_none(PIDProjectProxy, "PIDProjectProxy should exist")
        ctx.assert_not_none(PIDComponentProxy, "PIDComponentProxy should exist")
        ctx.assert_not_none(PIDPortProxy, "PIDPortProxy should exist")
        ctx.assert_not_none(PIDLineProxy, "PIDLineProxy should exist")

    def test_import_view_providers(ctx: "AssertionContext") -> None:
        """Test importing view providers."""
        from PIDWorkbench.objects.view_providers import (
            PIDComponentViewProvider,
            PIDLineViewProvider,
            PIDPortViewProvider,
            PIDProjectViewProvider,
        )

        ctx.assert_not_none(PIDProjectViewProvider, "PIDProjectViewProvider should exist")
        ctx.assert_not_none(PIDComponentViewProvider, "PIDComponentViewProvider should exist")
        ctx.assert_not_none(PIDPortViewProvider, "PIDPortViewProvider should exist")
        ctx.assert_not_none(PIDLineViewProvider, "PIDLineViewProvider should exist")

    def test_import_backends(ctx: "AssertionContext") -> None:
        """Test importing backend modules."""
        from PIDWorkbench.backend import DexpiBackend, LayoutBackend, SymbolBackend

        ctx.assert_not_none(DexpiBackend, "DexpiBackend should exist")
        ctx.assert_not_none(LayoutBackend, "LayoutBackend should exist")
        ctx.assert_not_none(SymbolBackend, "SymbolBackend should exist")

        # Verify they are classes
        ctx.assert_true(callable(DexpiBackend), "DexpiBackend should be instantiable")
        ctx.assert_true(callable(LayoutBackend), "LayoutBackend should be instantiable")
        ctx.assert_true(callable(SymbolBackend), "SymbolBackend should be instantiable")

    def test_import_commands(ctx: "AssertionContext") -> None:
        """Test importing command classes."""
        from PIDWorkbench.commands import COMMAND_IDS, register_commands
        from PIDWorkbench.commands.import_cmd import DexpiImporter, PIDImportCommand
        from PIDWorkbench.commands.export_cmd import DexpiExporter, PIDExportCommand
        from PIDWorkbench.commands.add_component_cmd import PIDAddComponentCommand
        from PIDWorkbench.commands.connect_cmd import PortConnector, PIDConnectCommand
        from PIDWorkbench.commands.validate_cmd import PIDValidateCommand

        ctx.assert_equal(len(COMMAND_IDS), 5, "Should have 5 command IDs")
        ctx.assert_not_none(register_commands, "register_commands should exist")
        ctx.assert_not_none(DexpiImporter, "DexpiImporter should exist")
        ctx.assert_not_none(DexpiExporter, "DexpiExporter should exist")
        ctx.assert_not_none(PortConnector, "PortConnector should exist")
        ctx.assert_not_none(PIDImportCommand, "PIDImportCommand should exist")
        ctx.assert_not_none(PIDExportCommand, "PIDExportCommand should exist")
        ctx.assert_not_none(PIDAddComponentCommand, "PIDAddComponentCommand should exist")
        ctx.assert_not_none(PIDConnectCommand, "PIDConnectCommand should exist")
        ctx.assert_not_none(PIDValidateCommand, "PIDValidateCommand should exist")

    def test_import_exceptions(ctx: "AssertionContext") -> None:
        """Test importing exception classes."""
        from PIDWorkbench.exceptions import (
            DexpiLoadError,
            ExportError,
            FreeCADNotAvailableError,
            LayoutComputationError,
            MissingDependencyError,
            PIDWorkbenchError,
            SymbolNotFoundError,
            ValidationError,
        )

        ctx.assert_not_none(PIDWorkbenchError, "PIDWorkbenchError should exist")
        ctx.assert_not_none(MissingDependencyError, "MissingDependencyError should exist")
        ctx.assert_not_none(DexpiLoadError, "DexpiLoadError should exist")
        ctx.assert_not_none(LayoutComputationError, "LayoutComputationError should exist")
        ctx.assert_not_none(SymbolNotFoundError, "SymbolNotFoundError should exist")
        ctx.assert_not_none(ExportError, "ExportError should exist")
        ctx.assert_not_none(ValidationError, "ValidationError should exist")
        ctx.assert_not_none(FreeCADNotAvailableError, "FreeCADNotAvailableError should exist")

        # Verify inheritance
        ctx.assert_true(
            issubclass(DexpiLoadError, PIDWorkbenchError),
            "DexpiLoadError should inherit from PIDWorkbenchError",
        )

    def test_import_vendor_availability(ctx: "AssertionContext") -> None:
        """Test checking vendor module availability."""
        from PIDWorkbench import vendor_available

        result = vendor_available()
        ctx.assert_isinstance(result, bool, "vendor_available() should return bool")

        # If vendor is available, verify we can import from it
        if result:
            try:
                from vendor.core import get_component_registry

                registry = get_component_registry()
                ctx.assert_not_none(registry, "get_component_registry() should return registry")
            except ImportError as e:
                ctx.assert_true(False, f"vendor available but import failed: {e}")

    # Register tests
    runner.register_test("test_import_pidworkbench_package", test_import_pidworkbench_package, "imports")
    runner.register_test("test_import_objects_module", test_import_objects_module, "imports")
    runner.register_test("test_import_proxy_classes", test_import_proxy_classes, "imports")
    runner.register_test("test_import_view_providers", test_import_view_providers, "imports")
    runner.register_test("test_import_backends", test_import_backends, "imports")
    runner.register_test("test_import_commands", test_import_commands, "imports")
    runner.register_test("test_import_exceptions", test_import_exceptions, "imports")
    runner.register_test("test_import_vendor_availability", test_import_vendor_availability, "imports")
