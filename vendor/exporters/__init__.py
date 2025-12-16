"""Exporter modules vendored from engineering-mcp-server.

Provides:
- ProteusXMLExporter: Export pyDEXPI models to Proteus XML 4.2 format
- FlowDirectionAnalyzer: Determine FlowIn/FlowOut indices for components
- export_to_proteus_xml: Convenience function for export

FAIL LOUDLY PHILOSOPHY:
- ProteusXMLExporter requires pydexpi and lxml
- Use require_proteus_exporter() to get clear error messages when dependencies missing
- exporter_available() checks dependencies without raising exceptions
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .proteus_xml_exporter import ProteusXMLExporter as _ProteusXMLExporter

_logger = logging.getLogger(__name__)

# Lazy imports to avoid loading heavy dependencies at package init time
_EXPORTER_AVAILABLE: bool | None = None
_EXPORTER_ERROR: Exception | None = None


def _check_exporter() -> bool:
    """Check if ProteusXMLExporter dependencies are available."""
    global _EXPORTER_AVAILABLE, _EXPORTER_ERROR
    if _EXPORTER_AVAILABLE is not None:
        return _EXPORTER_AVAILABLE

    # Check pydexpi first
    try:
        import pydexpi  # noqa: F401
    except ImportError as e:
        _EXPORTER_AVAILABLE = False
        _EXPORTER_ERROR = e
        _logger.warning(
            "pydexpi not available: %s\n"
            "ProteusXMLExporter will not be available.\n"
            "Install with: pip install pydexpi",
            e,
        )
        return False

    # Check lxml
    try:
        import lxml  # noqa: F401
    except ImportError as e:
        _EXPORTER_AVAILABLE = False
        _EXPORTER_ERROR = e
        _logger.warning(
            "lxml not available: %s\n"
            "ProteusXMLExporter will not be available.\n"
            "Install with: pip install lxml",
            e,
        )
        return False

    # Try importing the exporter itself
    try:
        from .proteus_xml_exporter import ProteusXMLExporter  # noqa: F401
        _EXPORTER_AVAILABLE = True
        _logger.debug("ProteusXMLExporter is available")
        return True
    except ImportError as e:
        _EXPORTER_AVAILABLE = False
        _EXPORTER_ERROR = e
        _logger.warning(
            "Failed to import ProteusXMLExporter: %s\n"
            "Check that all dependencies are installed: pip install pydexpi lxml",
            e,
        )
        return False


def exporter_available() -> bool:
    """Check if the Proteus XML exporter is available (pydexpi/lxml installed)."""
    return _check_exporter()


def get_proteus_exporter() -> "_ProteusXMLExporter":
    """Lazily import ProteusXMLExporter to avoid pydexpi/lxml dependency at import time.

    Returns:
        ProteusXMLExporter instance

    Note:
        If dependencies are missing, an ImportError will be raised with details.
        Use exporter_available() to check before calling if you want to handle
        missing dependencies gracefully.
    """
    if not _check_exporter():
        raise ImportError(
            "ProteusXMLExporter requires pydexpi and lxml.\n"
            f"Original error: {_EXPORTER_ERROR}\n"
            "Install with: pip install pydexpi lxml"
        )
    from .proteus_xml_exporter import ProteusXMLExporter
    return ProteusXMLExporter()


def require_proteus_exporter() -> "_ProteusXMLExporter":
    """Get ProteusXMLExporter with strict dependency requirement.

    Returns:
        ProteusXMLExporter instance

    Raises:
        ImportError: If pydexpi or lxml is not installed (with clear message)
    """
    return get_proteus_exporter()


def export_to_proteus_xml(model: Any, output_path: str, validate: bool = True) -> str:
    """Export a DEXPI model to Proteus XML format.

    Args:
        model: DexpiModel instance to export
        output_path: Path where XML file will be written
        validate: Whether to validate against XSD schema (default: True)

    Returns:
        Path to the exported XML file

    Raises:
        ImportError: If pydexpi or lxml is not installed
    """
    if not _check_exporter():
        raise ImportError(
            "Proteus XML export requires pydexpi and lxml.\n"
            f"Original error: {_EXPORTER_ERROR}\n"
            "Install with: pip install pydexpi lxml"
        )
    from .proteus_xml_exporter import export_to_proteus_xml as _export
    return _export(model, output_path, validate=validate)


__all__ = [
    "get_proteus_exporter",
    "require_proteus_exporter",
    "export_to_proteus_xml",
    "exporter_available",
]
