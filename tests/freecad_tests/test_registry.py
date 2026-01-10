"""Test registration and discovery.

This module provides a central registry for all test suites and handles
test discovery and registration.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .test_runner import TestRunner

_runner_instance: "TestRunner | None" = None


def get_runner() -> "TestRunner":
    """Get or create the test runner singleton."""
    global _runner_instance
    if _runner_instance is None:
        from .test_runner import TestRunner

        _runner_instance = TestRunner()
    return _runner_instance


def reset_runner() -> None:
    """Reset the test runner singleton (for fresh test runs)."""
    global _runner_instance
    _runner_instance = None


def register_all_tests(runner: "TestRunner", include_visual: bool = False) -> None:
    """Register all test suites with the runner.

    Args:
        runner: The TestRunner instance to register tests with.
        include_visual: If True, include visual/screenshot tests (requires GUI).
    """
    # Clear any existing hooks from previous registrations
    runner.clear_hooks()

    # Import and register core test suites (always available)
    from .suites.test_imports import register_import_tests
    from .suites.test_factories import register_factory_tests
    from .suites.test_properties import register_property_tests
    from .suites.test_smoke import register_smoke_tests

    # Import new test suites
    from .suites.test_backends import register_tests as register_backend_tests
    from .suites.test_commands import register_tests as register_command_tests
    from .suites.test_roundtrip import register_tests as register_roundtrip_tests
    from .suites.test_visual import register_tests as register_visual_tests

    # Register in order of dependency (basic → advanced)
    # Core tests
    register_smoke_tests(runner)
    register_import_tests(runner)
    register_factory_tests(runner)
    register_property_tests(runner)

    # Backend and command tests
    register_backend_tests(runner)
    register_command_tests(runner)

    # Round-trip tests (import/export)
    register_roundtrip_tests(runner)

    # Visual tests (optional - requires GUI)
    if include_visual:
        register_visual_tests(runner)


# Available test suites for selective execution
AVAILABLE_SUITES = [
    "smoke",
    "imports",
    "factories",
    "properties",
    "backends",
    "commands",
    "roundtrip",
    "visual",
]


def register_suite(runner: "TestRunner", suite_name: str) -> bool:
    """Register a specific test suite.

    Args:
        runner: The TestRunner instance.
        suite_name: Name of the suite to register.

    Returns:
        True if suite was registered successfully.
    """
    suite_map = {
        "smoke": ("test_smoke", "register_smoke_tests"),
        "imports": ("test_imports", "register_import_tests"),
        "factories": ("test_factories", "register_factory_tests"),
        "properties": ("test_properties", "register_property_tests"),
        "backends": ("test_backends", "register_tests"),
        "commands": ("test_commands", "register_tests"),
        "roundtrip": ("test_roundtrip", "register_tests"),
        "visual": ("test_visual", "register_tests"),
    }

    if suite_name not in suite_map:
        return False

    module_name, func_name = suite_map[suite_name]
    try:
        module = __import__(f".suites.{module_name}", globals(), locals(), [func_name], 1)
        register_func = getattr(module, func_name)
        register_func(runner)
        return True
    except Exception as e:
        print(f"Failed to register suite {suite_name}: {e}")
        return False
