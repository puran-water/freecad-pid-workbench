"""Vendor namespace for bundled engineering-mcp-server code.

This package contains vendored code from engineering-mcp-server for:
- Component registry (272 pyDEXPI class mappings)
- Symbol registry and geometry types
- SVG metadata extraction
- Layout metadata models
- Proteus XML export

Imports are lazy to avoid loading heavy dependencies at package init time.

FAIL LOUDLY PHILOSOPHY:
- Each subpackage provides `*_available()` functions to check dependencies
- When a dependency is missing, clear error messages explain what's needed
- Use `require_*()` functions to get explicit MissingDependencyError when needed
"""
from __future__ import annotations

import logging

_logger = logging.getLogger(__name__)

__all__ = [
    "core",
    "models",
    "exporters",
]

# Log package availability on first import
_logger.debug("Vendor package initialized (lazy imports enabled)")
