"""PIDWorkbench package initialization.

This module exposes helpers used across the workbench and keeps import-time
side effects minimal so the package can be imported outside of FreeCAD for
testing. FreeCAD specific initialization happens in `Init.py` and `InitGui.py`.

VENDOR INTEGRATION:
- The vendor folder at project root contains vendored code from engineering-mcp-server
- It is added to sys.path at import time so `from vendor.core import ...` works
- ComponentRegistry and ProteusXMLExporter are optionally available when pydexpi is installed
"""
from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path
from typing import Any

__all__ = [
    "__version__",
    "freecad_available",
    "gui_available",
    "get_icon_path",
    "lazy_import",
    "vendor_available",
]

try:
    __version__ = metadata.version("freecad-pid-workbench")
except Exception:  # pragma: no cover - during editable installs or tests
    __version__ = "0.0.0"

# Add project root to sys.path so vendor imports work.
# FreeCAD's exec() context doesn't define __file__, so we need fallbacks.
try:
    # Normal Python context (tests, direct import)
    _PACKAGE_DIR = Path(__file__).parent
    _PROJECT_ROOT = _PACKAGE_DIR.parent
except NameError:
    # FreeCAD exec() context - use FreeCAD's path APIs
    import os
    try:
        import FreeCAD as _FreeCAD
        _PROJECT_ROOT = Path(os.path.join(_FreeCAD.getUserAppDataDir(), "Mod", "PIDWorkbench"))
        if not _PROJECT_ROOT.exists():
            _PROJECT_ROOT = Path(os.path.join(_FreeCAD.getResourceDir(), "Mod", "PIDWorkbench"))
        _PACKAGE_DIR = _PROJECT_ROOT / "PIDWorkbench"
    except ImportError:
        # Last resort - assume current directory
        _PROJECT_ROOT = Path.cwd()
        _PACKAGE_DIR = _PROJECT_ROOT / "PIDWorkbench"

# Add project root to path for vendor imports (if not already present)
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def freecad_available() -> bool:
    """Return True when the FreeCAD application module can be imported."""

    try:
        import FreeCAD  # type: ignore  # noqa: F401

        return True
    except Exception:
        return False


def gui_available() -> bool:
    """Return True when FreeCADGui is importable (typically when GUI is up)."""

    try:
        import FreeCADGui  # type: ignore  # noqa: F401

        return True
    except Exception:
        return False


def get_icon_path(icon_name: str) -> str:
    """Get the absolute path to an icon in the resources/icons directory.

    Args:
        icon_name: Icon filename (e.g., "PIDImport.svg")

    Returns:
        Absolute path to the icon file, or the icon_name unchanged if not found.
    """
    icon_path = _PACKAGE_DIR / "resources" / "icons" / icon_name
    if icon_path.exists():
        return str(icon_path)
    # Fallback: return the icon name unchanged (FreeCAD may find it elsewhere)
    return icon_name


def lazy_import(module: str) -> Any:
    """Import a module lazily and surface a clear error if it is missing."""

    try:
        return __import__(module, fromlist=["*"])
    except ImportError as exc:  # pragma: no cover - defensive guard
        raise RuntimeError(f"Optional dependency '{module}' is not available") from exc


def vendor_available() -> bool:
    """Return True when the vendored code (from engineering-mcp-server) is importable.

    This checks if the vendor folder exists and can be imported. Specific
    functionality (like ProteusXMLExporter) may have additional requirements
    (pydexpi, lxml) that are checked separately.
    """
    try:
        import vendor  # noqa: F401
        return True
    except ImportError:
        return False
