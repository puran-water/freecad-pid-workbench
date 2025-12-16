"""Core registry modules vendored from engineering-mcp-server.

Provides:
- ComponentRegistry: 272 pyDEXPI equipment/piping/instrumentation class mappings
- Symbol geometry types: Point, BoundingBox, Port
- SVG metadata extraction utilities

FAIL LOUDLY PHILOSOPHY:
- ComponentRegistry requires pydexpi - use require_component_registry() for strict mode
- Symbol geometry types are always available (no external dependencies)
- SVG extraction is always available (uses standard library only)
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .components import ComponentRegistry as _ComponentRegistry

_logger = logging.getLogger(__name__)

# Export key classes from vendored modules
from .symbols import Point, BoundingBox, Port, SymbolInfo
from .svg_parser import SVGMetadata, extract_svg_metadata

# Path to data directory
DATA_DIR = Path(__file__).parent / "data"

# Track pydexpi availability
_PYDEXPI_AVAILABLE: bool | None = None
_PYDEXPI_ERROR: Exception | None = None


def _check_pydexpi() -> bool:
    """Check if pydexpi is available."""
    global _PYDEXPI_AVAILABLE, _PYDEXPI_ERROR
    if _PYDEXPI_AVAILABLE is None:
        try:
            import pydexpi  # noqa: F401
            _PYDEXPI_AVAILABLE = True
            _logger.debug("pydexpi is available")
        except ImportError as e:
            _PYDEXPI_AVAILABLE = False
            _PYDEXPI_ERROR = e
            _logger.warning(
                "pydexpi not available: %s\n"
                "ComponentRegistry will have limited functionality.\n"
                "Install with: pip install pydexpi",
                e,
            )
    return _PYDEXPI_AVAILABLE


def pydexpi_available() -> bool:
    """Check if pydexpi is available for ComponentRegistry."""
    return _check_pydexpi()


def get_component_registry() -> "_ComponentRegistry":
    """Lazily import ComponentRegistry to avoid pydexpi dependency at import time.

    Returns:
        ComponentRegistry instance

    Note:
        If pydexpi is not installed, the registry will work but with
        limited type validation. Use require_component_registry() if
        you need strict pydexpi validation.
    """
    from .components import ComponentRegistry
    registry = ComponentRegistry()
    if not _check_pydexpi():
        _logger.info(
            "ComponentRegistry created without pydexpi validation.\n"
            "For full DEXPI class hierarchy support, install pydexpi."
        )
    return registry


def require_component_registry() -> "_ComponentRegistry":
    """Get ComponentRegistry with strict pydexpi requirement.

    Returns:
        ComponentRegistry instance

    Raises:
        ImportError: If pydexpi is not installed (with clear message)
    """
    if not _check_pydexpi():
        raise ImportError(
            "pydexpi is required for full ComponentRegistry functionality.\n"
            f"Original error: {_PYDEXPI_ERROR}\n"
            "Install with: pip install pydexpi"
        )
    from .components import ComponentRegistry
    return ComponentRegistry()


__all__ = [
    # Always available
    "Point",
    "BoundingBox",
    "Port",
    "SymbolInfo",
    "SVGMetadata",
    "extract_svg_metadata",
    "DATA_DIR",
    # pydexpi-dependent
    "get_component_registry",
    "require_component_registry",
    "pydexpi_available",
]
