"""FreeCAD test harness entry point.

This module provides the main interface for running tests inside FreeCAD
via the freecad-mcp execute_code tool. Tests return JSON results for
programmatic analysis, enabling automated test-debug-test loops.

Usage via freecad-mcp execute_code:
    code = '''
    import sys
    sys.path.insert(0, "/path/to/freecad-pid-workbench")
    from tests.freecad_tests import run_tests
    result = run_tests(suite="all")  # or "imports", "factories", "smoke", etc.
    print(result)
    '''

Available suites:
    - "all": Run all tests (excluding visual by default)
    - "smoke": Basic workbench loading verification
    - "imports": Module import tests
    - "factories": Object factory tests
    - "properties": Property synchronization tests
    - "backends": Backend module tests (DexpiBackend, SymbolBackend, LayoutBackend)
    - "commands": Command logic tests (ComponentAdder, PortConnector, ModelValidator)
    - "roundtrip": Import/export round-trip tests
    - "visual": Screenshot-based visual tests (requires GUI)

Pattern filtering:
    run_tests(pattern="import")  # Runs all tests with "import" in name

Visual tests:
    run_tests(suite="all", include_visual=True)  # Include screenshot tests
"""
from __future__ import annotations

from .test_runner import SuiteResult, TestResult, TestRunner
from .test_registry import get_runner, register_all_tests, reset_runner


def run_tests(
    suite: str = "all",
    pattern: str | None = None,
    include_visual: bool = False
) -> str:
    """Run tests and return JSON results.

    Args:
        suite: Suite name ("all", "smoke", "imports", "factories", "properties",
               "backends", "commands", "roundtrip", "visual")
        pattern: Optional pattern to filter test names
        include_visual: If True, include visual/screenshot tests (requires GUI)

    Returns:
        JSON string with test results
    """
    # Reset and get fresh runner
    reset_runner()
    runner = get_runner()

    # For visual suite specifically, always include visual tests
    if suite == "visual":
        include_visual = True

    register_all_tests(runner, include_visual=include_visual)

    # Determine which tests to run
    if suite != "all" and pattern is None:
        # Use suite name as pattern to filter by category
        pattern = f"{suite}::"

    result = runner.run_suite(suite_name=suite, pattern=pattern)
    return result.to_json()


def run_single_test(test_name: str) -> str:
    """Run a single test by name.

    Args:
        test_name: Full test name (e.g., "factories::test_make_pid_project")

    Returns:
        JSON string with test result
    """
    import json

    reset_runner()
    runner = get_runner()
    register_all_tests(runner)

    if test_name in runner.tests:
        result = runner.run_test(test_name, runner.tests[test_name])
        return json.dumps(result.to_dict(), indent=2, default=str)
    return json.dumps({"error": f"Test not found: {test_name}"})


def list_tests() -> str:
    """List all available tests.

    Returns:
        JSON string with list of test names
    """
    import json

    reset_runner()
    runner = get_runner()
    register_all_tests(runner)

    tests_by_category: dict[str, list[str]] = {}
    for full_name in sorted(runner.tests.keys()):
        category, name = full_name.split("::", 1)
        if category not in tests_by_category:
            tests_by_category[category] = []
        tests_by_category[category].append(name)

    return json.dumps(
        {"total": len(runner.tests), "categories": tests_by_category}, indent=2
    )


__all__ = [
    "run_tests",
    "run_single_test",
    "list_tests",
    "TestRunner",
    "TestResult",
    "SuiteResult",
]
