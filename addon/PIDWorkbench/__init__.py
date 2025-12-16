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
    "lazy_import",
    "vendor_available",
]

try:
    __version__ = metadata.version("freecad-pid-workbench")
except Exception:  # pragma: no cover - during editable installs or tests
    __version__ = "0.0.0"

# Add project root to sys.path so vendor imports work
# addon/PIDWorkbench/__init__.py -> addon/PIDWorkbench -> addon -> project_root
_PACKAGE_DIR = Path(__file__).parent
_ADDON_DIR = _PACKAGE_DIR.parent
_PROJECT_ROOT = _ADDON_DIR.parent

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
