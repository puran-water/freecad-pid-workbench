#!/usr/bin/env python
"""Master test runner for 100% coverage with automated verification.

This script orchestrates both headless and GUI tests, producing a unified
JSON report with all test results. It supports:

1. Headless tests via freecadcmd.exe (most tests)
2. GUI tests via freecad-mcp RPC (smoke tests, visual tests)
3. Screenshot capture and baseline comparison for visual tests
4. Unified JSON output for programmatic analysis

Usage:
    python run_full_suite.py                    # Run all tests
    python run_full_suite.py --headless-only    # Skip GUI tests
    python run_full_suite.py --visual           # Include visual tests
    python run_full_suite.py --create-baselines # Create screenshot baselines
    python run_full_suite.py --suite backends   # Run specific suite
"""
import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


# Paths
FREECAD_CMD = r"C:\Program Files\FreeCAD 1.0\bin\freecadcmd.exe"
PROJECT_PATH = r"C:\Users\hvksh\AppData\Roaming\FreeCAD\Mod\PIDWorkbench"


@dataclass
class SuiteReport:
    """Report for a test suite."""
    name: str
    execution_mode: str  # "headless" or "gui"
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_ms: float = 0.0
    tests: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class FullReport:
    """Complete test report across all suites."""
    timestamp: str
    total_suites: int = 0
    total_tests: int = 0
    total_passed: int = 0
    total_failed: int = 0
    total_errors: int = 0
    total_skipped: int = 0
    coverage_percent: float = 0.0
    duration_ms: float = 0.0
    suites: List[SuiteReport] = field(default_factory=list)
    environment: Dict[str, Any] = field(default_factory=dict)

    def to_json(self, indent: int = 2) -> str:
        """Convert report to JSON string."""
        data = asdict(self)
        return json.dumps(data, indent=indent, default=str)


# Test suite definitions
HEADLESS_SUITES = [
    "imports",
    "factories",
    "properties",
    "backends",
    "commands",
    "roundtrip",
]

GUI_SUITES = [
    "smoke",  # Requires FreeCADGui for workbench activation
]

VISUAL_SUITES = [
    "visual",  # Screenshot tests
]


def run_headless_suite(suite: str, timeout: int = 120) -> Optional[Dict[str, Any]]:
    """Run a test suite in headless mode via freecadcmd.

    Args:
        suite: Suite name to run
        timeout: Timeout in seconds

    Returns:
        Dict with test results or None if failed
    """
    script = f'''
import sys
import json

project_path = r"{PROJECT_PATH}"
if project_path not in sys.path:
    sys.path.insert(0, project_path)

try:
    from tests.freecad_tests import run_tests
    result = run_tests(suite="{suite}")
    print("TEST_RESULTS_JSON_START")
    print(result)
    print("TEST_RESULTS_JSON_END")
except Exception as e:
    import traceback
    print("TEST_ERROR:", str(e))
    traceback.print_exc()
'''

    import tempfile
    import os

    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write(script)
        script_path = f.name

    try:
        # Convert WSL path to Windows path
        win_script_path = subprocess.run(
            ['wslpath', '-w', script_path],
            capture_output=True, text=True
        ).stdout.strip()

        # Run FreeCADCmd
        result = subprocess.run(
            ['powershell.exe', '-Command',
             f"& '{FREECAD_CMD}' '{win_script_path}'"],
            capture_output=True,
            text=True,
            timeout=timeout
        )

        output = result.stdout + result.stderr

        # Parse JSON results
        if "TEST_RESULTS_JSON_START" in output:
            start = output.index("TEST_RESULTS_JSON_START") + len("TEST_RESULTS_JSON_START")
            end = output.index("TEST_RESULTS_JSON_END")
            json_str = output[start:end].strip()
            return json.loads(json_str)
        elif "TEST_ERROR:" in output:
            return {"error": output, "suite_name": suite}
        else:
            return {"error": f"Unexpected output: {output[:1000]}", "suite_name": suite}

    except subprocess.TimeoutExpired:
        return {"error": "Test execution timed out", "suite_name": suite}
    except Exception as e:
        return {"error": str(e), "suite_name": suite}
    finally:
        os.unlink(script_path)


def run_gui_suite(suite: str, include_visual: bool = False) -> Optional[Dict[str, Any]]:
    """Run a test suite via GUI RPC (requires FreeCAD GUI running).

    This connects to the FreeCAD RPC server started by FreeCADMCP addon.

    Args:
        suite: Suite name to run
        include_visual: Include visual/screenshot tests

    Returns:
        Dict with test results or None if failed
    """
    import xmlrpc.client

    try:
        # Connect to FreeCAD RPC server
        server = xmlrpc.client.ServerProxy("http://localhost:9875")

        # Build the test code
        visual_arg = "True" if include_visual else "False"
        code = f'''
import sys
project_path = r"{PROJECT_PATH}"
if project_path not in sys.path:
    sys.path.insert(0, project_path)

from tests.freecad_tests import run_tests
result = run_tests(suite="{suite}", include_visual={visual_arg})
print(result)
'''

        # Execute via RPC
        result = server.execute_code(code)

        # Parse response
        if isinstance(result, dict) and result.get("success"):
            output = result.get("output", "")
            # Find JSON in output
            for line in output.split('\n'):
                line = line.strip()
                if line.startswith('{'):
                    try:
                        return json.loads(line)
                    except json.JSONDecodeError:
                        continue
            return {"error": f"No JSON in output: {output[:500]}", "suite_name": suite}
        else:
            return {"error": str(result), "suite_name": suite}

    except ConnectionRefusedError:
        return {
            "error": "Cannot connect to FreeCAD RPC server. Is FreeCAD running with FreeCADMCP addon?",
            "suite_name": suite
        }
    except Exception as e:
        return {"error": str(e), "suite_name": suite}


def run_full_suite(
    headless_only: bool = False,
    include_visual: bool = False,
    specific_suite: Optional[str] = None,
    create_baselines: bool = False
) -> FullReport:
    """Run the complete test suite.

    Args:
        headless_only: If True, skip GUI tests
        include_visual: Include visual/screenshot tests
        specific_suite: Run only this specific suite
        create_baselines: Create screenshot baselines instead of comparing

    Returns:
        FullReport with all test results
    """
    report = FullReport(
        timestamp=datetime.now().isoformat(),
        environment={
            "freecad_cmd": FREECAD_CMD,
            "project_path": PROJECT_PATH,
            "headless_only": headless_only,
            "include_visual": include_visual,
        }
    )

    start_time = time.time()

    # Determine which suites to run
    if specific_suite:
        if specific_suite in HEADLESS_SUITES:
            suites_to_run = [(specific_suite, "headless")]
        elif specific_suite in GUI_SUITES:
            suites_to_run = [(specific_suite, "gui")]
        elif specific_suite in VISUAL_SUITES:
            suites_to_run = [(specific_suite, "gui")]
        else:
            suites_to_run = [(specific_suite, "headless")]  # Try headless
    else:
        suites_to_run = [(s, "headless") for s in HEADLESS_SUITES]
        if not headless_only:
            suites_to_run.extend([(s, "gui") for s in GUI_SUITES])
            if include_visual:
                suites_to_run.extend([(s, "gui") for s in VISUAL_SUITES])

    # Run each suite
    for suite_name, mode in suites_to_run:
        print(f"Running {suite_name} ({mode})...", file=sys.stderr)

        if mode == "headless":
            result = run_headless_suite(suite_name)
        else:
            result = run_gui_suite(suite_name, include_visual=(suite_name in VISUAL_SUITES))

        if result is None:
            result = {"error": "No result returned", "suite_name": suite_name}

        # Create suite report
        suite_report = SuiteReport(
            name=suite_name,
            execution_mode=mode,
            total=result.get("total", 0),
            passed=result.get("passed", 0),
            failed=result.get("failed", 0),
            errors=result.get("errors", 0),
            skipped=result.get("skipped", 0),
            duration_ms=result.get("duration_ms", 0),
            tests=result.get("tests", [])
        )

        if "error" in result:
            suite_report.errors = 1
            suite_report.tests = [{"name": "suite_error", "status": "error", "message": result["error"]}]

        report.suites.append(suite_report)

        # Aggregate totals
        report.total_suites += 1
        report.total_tests += suite_report.total
        report.total_passed += suite_report.passed
        report.total_failed += suite_report.failed
        report.total_errors += suite_report.errors
        report.total_skipped += suite_report.skipped

    report.duration_ms = (time.time() - start_time) * 1000

    # Calculate coverage percentage
    if report.total_tests > 0:
        report.coverage_percent = (report.total_passed / report.total_tests) * 100

    return report


def print_summary(report: FullReport) -> None:
    """Print a human-readable summary of the test report."""
    print("\n" + "=" * 70)
    print("FULL TEST SUITE REPORT")
    print("=" * 70)
    print(f"Timestamp: {report.timestamp}")
    print(f"Duration: {report.duration_ms:.1f}ms")
    print()

    # Overall stats
    status = "PASS" if report.total_failed == 0 and report.total_errors == 0 else "FAIL"
    print(f"Status: {status}")
    print(f"Total Tests: {report.total_tests}")
    print(f"  Passed:  {report.total_passed}")
    print(f"  Failed:  {report.total_failed}")
    print(f"  Errors:  {report.total_errors}")
    print(f"  Skipped: {report.total_skipped}")
    print(f"Coverage: {report.coverage_percent:.1f}%")
    print()

    # Suite breakdown
    print("Suite Breakdown:")
    print("-" * 70)
    for suite in report.suites:
        status_icon = "[PASS]" if suite.failed == 0 and suite.errors == 0 else "[FAIL]"
        print(f"  {status_icon} {suite.name} ({suite.execution_mode}): "
              f"{suite.passed}/{suite.total} passed")

        # Show failures/errors
        for test in suite.tests:
            if test.get("status") in ("failed", "error"):
                print(f"         - {test.get('name')}: {test.get('message', '')[:60]}")

    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="Run full PID Workbench test suite",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_full_suite.py                    # Run all tests (headless + GUI)
  python run_full_suite.py --headless-only    # Run only headless tests
  python run_full_suite.py --visual           # Include visual tests
  python run_full_suite.py --suite backends   # Run specific suite
  python run_full_suite.py --json             # Output JSON only
"""
    )
    parser.add_argument("--headless-only", action="store_true",
                        help="Skip GUI tests (smoke, visual)")
    parser.add_argument("--visual", action="store_true",
                        help="Include visual/screenshot tests")
    parser.add_argument("--suite", type=str,
                        help="Run specific suite only")
    parser.add_argument("--create-baselines", action="store_true",
                        help="Create screenshot baselines")
    parser.add_argument("--json", action="store_true",
                        help="Output JSON only (no summary)")
    parser.add_argument("--output", type=str,
                        help="Write JSON report to file")

    args = parser.parse_args()

    # Run tests
    report = run_full_suite(
        headless_only=args.headless_only,
        include_visual=args.visual,
        specific_suite=args.suite,
        create_baselines=args.create_baselines
    )

    # Output
    if args.json:
        print(report.to_json())
    else:
        print_summary(report)

    # Write to file if requested
    if args.output:
        with open(args.output, 'w') as f:
            f.write(report.to_json())
        print(f"\nReport written to: {args.output}")

    # Exit code
    if report.total_failed > 0 or report.total_errors > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
