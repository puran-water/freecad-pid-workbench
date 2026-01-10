#!/usr/bin/env python
"""Run FreeCAD tests in headless mode via FreeCADCmd.

Usage:
    python run_headless_tests.py [suite] [pattern]

Examples:
    python run_headless_tests.py          # Run all tests
    python run_headless_tests.py smoke    # Run smoke tests only
    python run_headless_tests.py all test_position  # Run tests matching 'test_position'
"""
import subprocess
import sys
import json

# Path to FreeCADCmd on Windows
FREECAD_CMD = r"C:\Program Files\FreeCAD 1.0\bin\freecadcmd.exe"

# Test runner script to execute inside FreeCAD
TEST_SCRIPT_TEMPLATE = '''
import sys
import json

# Add project path for imports
project_path = r"C:\\Users\\hvksh\\AppData\\Roaming\\FreeCAD\\Mod\\PIDWorkbench"
if project_path not in sys.path:
    sys.path.insert(0, project_path)

# Run tests
try:
    from tests.freecad_tests import run_tests
    result = run_tests(suite="{suite}", pattern={pattern})
    print("TEST_RESULTS_JSON_START")
    print(result)
    print("TEST_RESULTS_JSON_END")
except Exception as e:
    import traceback
    print("TEST_ERROR:", str(e))
    traceback.print_exc()
'''


def run_headless_tests(suite: str = "all", pattern: str | None = None) -> dict:
    """Run tests in FreeCAD headless mode.

    Returns:
        Dict with test results or error information.
    """
    # Build the test script
    pattern_str = f'"{pattern}"' if pattern else "None"
    script = TEST_SCRIPT_TEMPLATE.format(suite=suite, pattern=pattern_str)

    # Write script to temp file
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

        # Run FreeCADCmd with the script (it runs Python scripts directly)
        result = subprocess.run(
            ['powershell.exe', '-Command',
             f"& '{FREECAD_CMD}' '{win_script_path}'"],
            capture_output=True,
            text=True,
            timeout=120
        )

        output = result.stdout + result.stderr

        # Debug: print return code and output lengths
        if not output.strip():
            return {"error": f"No output (return code: {result.returncode})"}

        # Parse JSON results from output
        if "TEST_RESULTS_JSON_START" in output:
            start = output.index("TEST_RESULTS_JSON_START") + len("TEST_RESULTS_JSON_START")
            end = output.index("TEST_RESULTS_JSON_END")
            json_str = output[start:end].strip()
            return json.loads(json_str)
        elif "TEST_ERROR:" in output:
            return {"error": output}
        else:
            return {"error": f"Unexpected output (code {result.returncode}): {output[:2000]}"}

    except subprocess.TimeoutExpired:
        return {"error": "Test execution timed out"}
    except Exception as e:
        return {"error": str(e)}
    finally:
        os.unlink(script_path)


def print_results(results: dict) -> int:
    """Print test results in a human-readable format.

    Returns:
        Exit code (0 if all passed, 1 otherwise).
    """
    if "error" in results:
        print(f"ERROR: {results['error']}")
        return 1

    total = results.get('total', 0)
    passed = results.get('passed', 0)
    failed = results.get('failed', 0)
    errors = results.get('errors', 0)

    print(f"\n{'='*60}")
    print(f"Test Results: {results.get('suite_name', 'all')}")
    print(f"{'='*60}")
    print(f"Total: {total}, Passed: {passed}, Failed: {failed}, Errors: {errors}")
    print()

    for test in results.get('tests', []):
        status = test.get('status', 'unknown')
        name = test.get('name', 'unnamed')

        if status == 'passed':
            icon = "[PASS]"
        elif status == 'failed':
            icon = "[FAIL]"
        else:
            icon = "[ERR ]"

        print(f"  {icon} {name}")

        if status != 'passed':
            error = test.get('error', test.get('message', ''))
            if error:
                # Indent error message
                for line in error.split('\n')[:5]:
                    print(f"         {line}")

    print()
    return 0 if failed == 0 and errors == 0 else 1


if __name__ == "__main__":
    suite = sys.argv[1] if len(sys.argv) > 1 else "all"
    pattern = sys.argv[2] if len(sys.argv) > 2 else None

    print(f"Running FreeCAD tests in headless mode...")
    print(f"Suite: {suite}, Pattern: {pattern or 'none'}")

    results = run_headless_tests(suite, pattern)
    exit_code = print_results(results)
    sys.exit(exit_code)
