"""Test runner that executes tests and returns JSON results.

This module provides a lightweight test framework designed to run inside
FreeCAD via the execute_code MCP tool. Results are returned as JSON for
programmatic analysis, enabling automated test-debug-test loops.
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional


@dataclass
class TestResult:
    """Result of a single test execution."""

    name: str
    status: str  # "passed", "failed", "error", "skipped"
    duration_ms: float = 0.0
    message: str = ""
    traceback: str = ""
    assertions: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SuiteResult:
    """Result of a test suite execution."""

    suite_name: str
    timestamp: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_ms: float = 0.0
    tests: List[TestResult] = field(default_factory=list)
    environment: Dict[str, Any] = field(default_factory=dict)

    def to_json(self, indent: int = 2) -> str:
        data = asdict(self)
        # Convert TestResult objects to dicts
        data["tests"] = [t.to_dict() if hasattr(t, "to_dict") else t for t in self.tests]
        return json.dumps(data, indent=indent, default=str)


class SkipTest(Exception):
    """Raised to skip a test."""

    pass


class AssertionContext:
    """Context for capturing test assertions."""

    def __init__(self) -> None:
        self.assertions: List[Dict[str, Any]] = []
        self.failures: List[str] = []

    def assert_true(self, condition: bool, message: str = "") -> None:
        """Assert condition is True."""
        result = {"type": "assert_true", "passed": bool(condition), "message": message}
        self.assertions.append(result)
        if not condition:
            self.failures.append(message or "assert_true failed")

    def assert_false(self, condition: bool, message: str = "") -> None:
        """Assert condition is False."""
        result = {"type": "assert_false", "passed": not bool(condition), "message": message}
        self.assertions.append(result)
        if condition:
            self.failures.append(message or "assert_false failed")

    def assert_equal(self, actual: Any, expected: Any, message: str = "") -> None:
        """Assert actual equals expected."""
        passed = actual == expected
        result = {
            "type": "assert_equal",
            "passed": passed,
            "actual": repr(actual),
            "expected": repr(expected),
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"Expected {expected!r}, got {actual!r}")

    def assert_not_equal(self, actual: Any, expected: Any, message: str = "") -> None:
        """Assert actual does not equal expected."""
        passed = actual != expected
        result = {
            "type": "assert_not_equal",
            "passed": passed,
            "actual": repr(actual),
            "expected": repr(expected),
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"Values should not be equal: {actual!r}")

    def assert_none(self, value: Any, message: str = "") -> None:
        """Assert value is None."""
        passed = value is None
        result = {
            "type": "assert_none",
            "passed": passed,
            "value": repr(value),
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"Expected None, got {value!r}")

    def assert_not_none(self, value: Any, message: str = "") -> None:
        """Assert value is not None."""
        passed = value is not None
        result = {
            "type": "assert_not_none",
            "passed": passed,
            "value": repr(value) if value is not None else "None",
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or "Value was None")

    def assert_has_attr(self, obj: Any, attr: str, message: str = "") -> None:
        """Assert object has attribute."""
        passed = hasattr(obj, attr)
        result = {
            "type": "assert_has_attr",
            "passed": passed,
            "object_type": type(obj).__name__,
            "attribute": attr,
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"{type(obj).__name__} missing attribute '{attr}'")

    def assert_isinstance(self, obj: Any, cls: type, message: str = "") -> None:
        """Assert object is instance of class."""
        passed = isinstance(obj, cls)
        cls_name = cls.__name__ if hasattr(cls, "__name__") else str(cls)
        result = {
            "type": "assert_isinstance",
            "passed": passed,
            "actual_type": type(obj).__name__,
            "expected_type": cls_name,
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"Expected {cls_name}, got {type(obj).__name__}")

    def assert_in(self, item: Any, container: Any, message: str = "") -> None:
        """Assert item is in container."""
        passed = item in container
        result = {
            "type": "assert_in",
            "passed": passed,
            "item": repr(item),
            "container_type": type(container).__name__,
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"{item!r} not in container")

    def assert_greater(self, a: Any, b: Any, message: str = "") -> None:
        """Assert a > b."""
        passed = a > b
        result = {
            "type": "assert_greater",
            "passed": passed,
            "actual": repr(a),
            "expected": repr(b),
            "message": message,
        }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"{a!r} is not greater than {b!r}")

    def assert_raises(self, exc_type: type, func: Callable, *args: Any, **kwargs: Any) -> None:
        """Assert that calling func raises exc_type."""
        message = kwargs.pop("message", "")
        try:
            func(*args, **kwargs)
            passed = False
            result = {
                "type": "assert_raises",
                "passed": False,
                "expected_exception": exc_type.__name__,
                "actual_exception": "None",
                "message": message,
            }
        except exc_type:
            passed = True
            result = {
                "type": "assert_raises",
                "passed": True,
                "expected_exception": exc_type.__name__,
                "actual_exception": exc_type.__name__,
                "message": message,
            }
        except Exception as e:
            passed = False
            result = {
                "type": "assert_raises",
                "passed": False,
                "expected_exception": exc_type.__name__,
                "actual_exception": type(e).__name__,
                "message": message,
            }
        self.assertions.append(result)
        if not passed:
            self.failures.append(message or f"Expected {exc_type.__name__} to be raised")


class TestRunner:
    """Execute tests in FreeCAD environment and return JSON results."""

    def __init__(self) -> None:
        self.tests: Dict[str, Callable] = {}
        self.setup_funcs: List[Callable] = []
        self.teardown_funcs: List[Callable] = []
        self._current_category: str = "default"

    def register_test(
        self, name: str, func: Callable, category: str = "default"
    ) -> None:
        """Register a test function."""
        key = f"{category}::{name}"
        self.tests[key] = func

    def register_setup(self, func: Callable) -> None:
        """Register a setup function to run before each test."""
        self.setup_funcs.append(func)

    def register_teardown(self, func: Callable) -> None:
        """Register a teardown function to run after each test."""
        self.teardown_funcs.append(func)

    def clear_hooks(self) -> None:
        """Clear setup and teardown hooks."""
        self.setup_funcs.clear()
        self.teardown_funcs.clear()

    def run_test(self, name: str, func: Callable) -> TestResult:
        """Execute a single test and capture results."""
        result = TestResult(name=name, status="passed")

        start = time.time()
        try:
            # Run setup
            for setup in self.setup_funcs:
                setup()

            # Run test - capture assertions via context
            ctx = AssertionContext()
            func(ctx)

            result.assertions = ctx.assertions
            if ctx.failures:
                result.status = "failed"
                result.message = f"{len(ctx.failures)} assertion(s) failed: {ctx.failures[0]}"

        except SkipTest as e:
            result.status = "skipped"
            result.message = str(e)
        except Exception as e:
            result.status = "error"
            result.message = f"{type(e).__name__}: {e}"
            result.traceback = traceback.format_exc()
        finally:
            # Run teardown
            for teardown in self.teardown_funcs:
                try:
                    teardown()
                except Exception:
                    pass
            result.duration_ms = (time.time() - start) * 1000

        return result

    def run_suite(
        self, suite_name: str = "all", pattern: Optional[str] = None
    ) -> SuiteResult:
        """Run all registered tests or a filtered subset."""
        suite = SuiteResult(
            suite_name=suite_name,
            timestamp=datetime.now().isoformat(),
            environment=self._get_environment(),
        )

        tests_to_run = self.tests
        if pattern:
            tests_to_run = {k: v for k, v in self.tests.items() if pattern in k}

        start = time.time()
        for name, func in tests_to_run.items():
            result = self.run_test(name, func)
            suite.tests.append(result)
            suite.total += 1

            if result.status == "passed":
                suite.passed += 1
            elif result.status == "failed":
                suite.failed += 1
            elif result.status == "error":
                suite.errors += 1
            else:
                suite.skipped += 1

        suite.duration_ms = (time.time() - start) * 1000
        return suite

    def _get_environment(self) -> Dict[str, Any]:
        """Capture test environment info."""
        env: Dict[str, Any] = {
            "python_version": sys.version,
            "freecad_available": False,
            "gui_available": False,
            "pydexpi_available": False,
            "vendor_available": False,
        }
        try:
            import FreeCAD

            env["freecad_available"] = True
            env["freecad_version"] = FreeCAD.Version()
        except ImportError:
            pass
        try:
            import FreeCADGui

            env["gui_available"] = True
        except ImportError:
            pass
        try:
            import pydexpi  # noqa: F401

            env["pydexpi_available"] = True
        except ImportError:
            pass
        try:
            import vendor  # noqa: F401

            env["vendor_available"] = True
        except ImportError:
            pass
        return env
