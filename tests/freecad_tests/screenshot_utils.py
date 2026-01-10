"""Screenshot capture and comparison utilities for visual testing.

This module provides tools for:
1. Capturing screenshots from FreeCAD views
2. Comparing screenshots against baselines using SSIM
3. Managing baseline images
4. Generating difference reports

The approach uses structural similarity (SSIM) rather than pixel-perfect
comparison to be robust against minor rendering differences across systems.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Baselines directory relative to this file
BASELINES_DIR = Path(__file__).parent / "baselines"


@dataclass
class ScreenshotResult:
    """Result of a screenshot comparison."""

    test_name: str
    passed: bool
    similarity: float = 0.0  # 0.0 to 1.0
    threshold: float = 0.95
    message: str = ""
    baseline_exists: bool = False
    actual_path: str = ""
    baseline_path: str = ""
    diff_path: str = ""


@dataclass
class VisualTestResult:
    """Result of a visual test with screenshot data."""

    name: str
    status: str  # "passed", "failed", "error", "baseline_created"
    screenshot: ScreenshotResult = None
    scene_graph_checks: List[Dict[str, Any]] = field(default_factory=list)
    message: str = ""


def ensure_baselines_dir() -> Path:
    """Ensure baselines directory exists."""
    BASELINES_DIR.mkdir(parents=True, exist_ok=True)
    return BASELINES_DIR


def get_baseline_path(test_name: str) -> Path:
    """Get the path to a baseline image for a test."""
    return BASELINES_DIR / f"{test_name}.png"


def capture_screenshot(
    view: Any,
    output_path: str,
    width: int = 800,
    height: int = 600,
    background: str = "White"
) -> bool:
    """Capture a screenshot from a FreeCAD view.

    Args:
        view: FreeCADGui.ActiveDocument.ActiveView or similar
        output_path: Path to save the screenshot
        width: Image width in pixels
        height: Image height in pixels
        background: Background color ("White", "Black", "Current")

    Returns:
        True if screenshot was captured successfully.
    """
    try:
        view.saveImage(output_path, width, height, background)
        return os.path.exists(output_path)
    except Exception as e:
        print(f"Screenshot capture failed: {e}")
        return False


def capture_screenshot_to_base64(
    view: Any,
    width: int = 800,
    height: int = 600,
    background: str = "White"
) -> Optional[str]:
    """Capture screenshot and return as base64 string.

    Useful for embedding in JSON results without file I/O.
    """
    import tempfile

    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        temp_path = f.name

    try:
        if capture_screenshot(view, temp_path, width, height, background):
            with open(temp_path, 'rb') as f:
                return base64.b64encode(f.read()).decode('utf-8')
        return None
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def set_standard_view(view: Any, view_type: str = "Front") -> None:
    """Set a standard view orientation for consistent screenshots.

    Args:
        view: FreeCADGui view object
        view_type: One of "Front", "Top", "Right", "Isometric"
    """
    try:
        if view_type == "Front":
            view.viewFront()
        elif view_type == "Top":
            view.viewTop()
        elif view_type == "Right":
            view.viewRight()
        elif view_type == "Isometric":
            view.viewIsometric()
        view.fitAll()
    except Exception as e:
        print(f"Set view failed: {e}")


def calculate_image_hash(image_path: str) -> str:
    """Calculate a hash of an image file for quick comparison."""
    with open(image_path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def compare_images_simple(actual_path: str, baseline_path: str) -> Tuple[bool, float]:
    """Simple image comparison using file hash.

    This is a fallback when PIL/numpy are not available.
    Returns exact match (1.0) or no match (0.0).
    """
    if not os.path.exists(baseline_path):
        return False, 0.0

    actual_hash = calculate_image_hash(actual_path)
    baseline_hash = calculate_image_hash(baseline_path)

    match = actual_hash == baseline_hash
    return match, 1.0 if match else 0.0


def compare_images_ssim(
    actual_path: str,
    baseline_path: str,
    threshold: float = 0.95
) -> Tuple[bool, float]:
    """Compare images using structural similarity (SSIM).

    Requires PIL/Pillow and numpy. Falls back to simple comparison
    if dependencies are not available.

    Args:
        actual_path: Path to the actual (test) image
        baseline_path: Path to the baseline image
        threshold: Minimum similarity score to pass (0.0-1.0)

    Returns:
        Tuple of (passed, similarity_score)
    """
    if not os.path.exists(baseline_path):
        return False, 0.0

    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        # Fall back to simple comparison
        return compare_images_simple(actual_path, baseline_path)

    try:
        # Load images
        actual = Image.open(actual_path).convert('L')  # Grayscale
        baseline = Image.open(baseline_path).convert('L')

        # Resize if different sizes
        if actual.size != baseline.size:
            baseline = baseline.resize(actual.size, Image.Resampling.LANCZOS)

        # Convert to numpy arrays
        actual_arr = np.array(actual, dtype=np.float64)
        baseline_arr = np.array(baseline, dtype=np.float64)

        # Calculate SSIM (simplified version)
        # Full SSIM requires scipy, this is a reasonable approximation
        mean_actual = np.mean(actual_arr)
        mean_baseline = np.mean(baseline_arr)

        var_actual = np.var(actual_arr)
        var_baseline = np.var(baseline_arr)

        covar = np.mean((actual_arr - mean_actual) * (baseline_arr - mean_baseline))

        c1 = (0.01 * 255) ** 2
        c2 = (0.03 * 255) ** 2

        ssim = ((2 * mean_actual * mean_baseline + c1) * (2 * covar + c2)) / \
               ((mean_actual ** 2 + mean_baseline ** 2 + c1) * (var_actual + var_baseline + c2))

        return ssim >= threshold, float(ssim)

    except Exception as e:
        print(f"SSIM comparison failed: {e}")
        return compare_images_simple(actual_path, baseline_path)


def compare_screenshot(
    test_name: str,
    actual_path: str,
    threshold: float = 0.95,
    create_baseline: bool = False
) -> ScreenshotResult:
    """Compare a test screenshot against its baseline.

    Args:
        test_name: Name of the test (used to find baseline)
        actual_path: Path to the actual screenshot
        threshold: Minimum similarity score to pass
        create_baseline: If True and baseline doesn't exist, create it

    Returns:
        ScreenshotResult with comparison details
    """
    baseline_path = get_baseline_path(test_name)
    result = ScreenshotResult(
        test_name=test_name,
        passed=False,
        threshold=threshold,
        actual_path=actual_path,
        baseline_path=str(baseline_path),
        baseline_exists=baseline_path.exists()
    )

    if not baseline_path.exists():
        if create_baseline:
            ensure_baselines_dir()
            import shutil
            shutil.copy(actual_path, baseline_path)
            result.passed = True
            result.similarity = 1.0
            result.message = "Baseline created"
        else:
            result.message = f"Baseline not found: {baseline_path}"
        return result

    # Compare images
    passed, similarity = compare_images_ssim(actual_path, str(baseline_path), threshold)
    result.passed = passed
    result.similarity = similarity

    if passed:
        result.message = f"Screenshot matches baseline (SSIM: {similarity:.4f})"
    else:
        result.message = f"Screenshot differs from baseline (SSIM: {similarity:.4f} < {threshold})"

    return result


def verify_scene_graph(
    root_node: Any,
    expected_children: List[str] = None,
    expected_types: List[str] = None
) -> Dict[str, Any]:
    """Verify the Coin3D scene graph structure.

    This is a non-visual way to verify that view providers are
    correctly building the scene graph without needing screenshots.

    Args:
        root_node: Coin3D SoSeparator or similar node
        expected_children: List of expected child node names
        expected_types: List of expected child node types

    Returns:
        Dict with verification results
    """
    result = {
        "passed": True,
        "node_count": 0,
        "node_types": [],
        "issues": []
    }

    try:
        # Count children
        if hasattr(root_node, 'getNumChildren'):
            result["node_count"] = root_node.getNumChildren()

        # Get child types
        if hasattr(root_node, 'getChild'):
            for i in range(result["node_count"]):
                child = root_node.getChild(i)
                result["node_types"].append(type(child).__name__)

        # Verify expected children
        if expected_types:
            for expected in expected_types:
                if expected not in result["node_types"]:
                    result["passed"] = False
                    result["issues"].append(f"Missing node type: {expected}")

        # Verify minimum node count
        if expected_children and result["node_count"] < len(expected_children):
            result["passed"] = False
            result["issues"].append(
                f"Expected at least {len(expected_children)} children, got {result['node_count']}"
            )

    except Exception as e:
        result["passed"] = False
        result["issues"].append(f"Scene graph verification error: {e}")

    return result


def generate_visual_test_report(results: List[VisualTestResult]) -> Dict[str, Any]:
    """Generate a summary report of visual tests.

    Args:
        results: List of VisualTestResult objects

    Returns:
        Dict with summary statistics and details
    """
    report = {
        "total": len(results),
        "passed": 0,
        "failed": 0,
        "baseline_created": 0,
        "tests": []
    }

    for r in results:
        test_data = {
            "name": r.name,
            "status": r.status,
            "message": r.message,
        }

        if r.screenshot:
            test_data["similarity"] = r.screenshot.similarity
            test_data["baseline_exists"] = r.screenshot.baseline_exists

        if r.scene_graph_checks:
            test_data["scene_graph"] = r.scene_graph_checks

        report["tests"].append(test_data)

        if r.status == "passed":
            report["passed"] += 1
        elif r.status == "baseline_created":
            report["baseline_created"] += 1
        else:
            report["failed"] += 1

    return report
