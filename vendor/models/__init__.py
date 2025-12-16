"""Model classes vendored from engineering-mcp-server.

Provides:
- LayoutMetadata: Layout positioning data for DEXPI models
- NodePosition, EdgeRoute, EdgeSection: Layout geometry types
- Simple symbol definition helpers for the workbench

FAIL LOUDLY PHILOSOPHY:
- Layout metadata classes require pydantic - use require_layout_metadata() for strict mode
- Simple dataclasses (PortSymbol, SymbolDefinition) are always available
- When pydantic is missing, a WARNING is logged with installation instructions
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, asdict
from typing import List, TYPE_CHECKING

if TYPE_CHECKING:
    from .layout_metadata import LayoutMetadata as _LayoutMetadata

_logger = logging.getLogger(__name__)

# Track pydantic availability
_PYDANTIC_AVAILABLE = False
_PYDANTIC_ERROR: Exception | None = None

# Layout metadata classes (requires pydantic)
try:
    from .layout_metadata import (
        LayoutMetadata,
        NodePosition,
        BoundingBox as LayoutBoundingBox,
        LabelPosition,
        EdgeSection,
        EdgeRoute,
        PortLayout,
        ModelReference,
        LayoutCollection,
    )
    _PYDANTIC_AVAILABLE = True
    _logger.debug("pydantic available - layout metadata classes loaded")
except ImportError as e:
    _PYDANTIC_ERROR = e
    _logger.warning(
        "pydantic not available: %s\n"
        "Layout metadata classes will not be available.\n"
        "Install with: pip install pydantic",
        e,
    )
    # Provide None placeholders with type hints
    LayoutMetadata = None  # type: ignore
    NodePosition = None  # type: ignore
    LayoutBoundingBox = None  # type: ignore
    LabelPosition = None  # type: ignore
    EdgeSection = None  # type: ignore
    EdgeRoute = None  # type: ignore
    PortLayout = None  # type: ignore
    ModelReference = None  # type: ignore
    LayoutCollection = None  # type: ignore


@dataclass
class PortSymbol:
    """Simple port definition for symbol registration."""
    id: str
    direction: str
    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SymbolDefinition:
    """Simple symbol definition for the component library."""
    id: str
    name: str
    ports: List[PortSymbol]

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["ports"] = [p.to_dict() for p in self.ports]
        return payload


def layout_available() -> bool:
    """Check if layout metadata classes are available (pydantic installed)."""
    return _PYDANTIC_AVAILABLE


def pydantic_available() -> bool:
    """Check if pydantic is available."""
    return _PYDANTIC_AVAILABLE


def require_layout_metadata() -> type["_LayoutMetadata"]:
    """Get LayoutMetadata class with strict pydantic requirement.

    Returns:
        LayoutMetadata class

    Raises:
        ImportError: If pydantic is not installed (with clear message)
    """
    if not _PYDANTIC_AVAILABLE:
        raise ImportError(
            "pydantic is required for LayoutMetadata functionality.\n"
            f"Original error: {_PYDANTIC_ERROR}\n"
            "Install with: pip install pydantic"
        )
    from .layout_metadata import LayoutMetadata
    return LayoutMetadata


__all__ = [
    # Simple models (always available)
    "SymbolDefinition",
    "PortSymbol",
    # Availability checks
    "layout_available",
    "pydantic_available",
    "require_layout_metadata",
    # Layout models (require pydantic)
    "LayoutMetadata",
    "NodePosition",
    "LayoutBoundingBox",
    "LabelPosition",
    "EdgeSection",
    "EdgeRoute",
    "PortLayout",
    "ModelReference",
    "LayoutCollection",
]
