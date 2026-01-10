"""Symbol resolution backend.

Symbols are vendor-provided SVG/geometry definitions that map DEXPI equipment
classes to FreeCAD shapes. The backend exposes a tiny registry wrapper so the
rest of the workbench can stay agnostic to the storage format.

REFACTORED (Phase 1+5):
- Uses SymbolRegistry.get_by_dexpi_class() for class-to-symbol lookup
- Configurable assets search path (env var / vendor / fallback)
- Prefers DISC (ISO 10628) symbols, falls back to NOAKA

FAIL LOUDLY PHILOSOPHY:
- When a symbol is not found and strict mode is enabled, SymbolNotFoundError
  is raised with available alternatives.
- When the vendored registry cannot be loaded, a WARNING is logged with
  information about what features are unavailable.
- Placeholder symbols are only returned when strict=False, with a log message.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..exceptions import SymbolNotFoundError

_logger = logging.getLogger(__name__)

# Global singletons - lazily initialized
_SYMBOL_REGISTRY = None  # vendor.core.symbols.SymbolRegistry
_COMPONENT_REGISTRY = None  # vendor.core.components.ComponentRegistry
_REGISTRY_LOAD_ERROR: Optional[Exception] = None


def _get_assets_search_paths() -> List[Path]:
    """Get list of paths to search for symbol assets.

    Priority:
    1. PIDWORKBENCH_ASSETS_PATH environment variable
    2. vendor/visualization/symbols/assets (relative to workbench)
    3. WSL UNC path fallback (for Windows FreeCAD accessing WSL files)
    4. ~/processeng/engineering-mcp-server/src/visualization/symbols/assets (fallback)
    """
    paths = []

    # 1. Environment variable
    env_path = os.environ.get("PIDWORKBENCH_ASSETS_PATH")
    if env_path:
        paths.append(Path(env_path))

    # 2. Vendor directory (relative to this file)
    # This file is at PIDWorkbench/backend/symbol_backend.py
    workbench_root = Path(__file__).parent.parent.parent
    vendor_path = workbench_root / "vendor" / "visualization" / "symbols" / "assets"
    paths.append(vendor_path)

    # 3. Windows AppData fallback (copied assets for FreeCAD on Windows)
    # Python on Windows can't access files through WSL UNC paths, so use local copy
    if os.name == "nt":
        appdata_path = Path(os.environ.get("LOCALAPPDATA", "")) / "PIDWorkbench" / "assets"
        paths.append(appdata_path)

    # 4. Engineering MCP server fallback
    home = Path.home()
    mcp_path = home / "processeng" / "engineering-mcp-server" / "src" / "visualization" / "symbols" / "assets"
    paths.append(mcp_path)

    return paths


def _find_assets_dir() -> Optional[Path]:
    """Find the first valid assets directory with merged_catalog.json."""
    for path in _get_assets_search_paths():
        catalog = path / "merged_catalog.json"
        if catalog.exists():
            _logger.debug("Found symbol assets at: %s", path)
            return path

    _logger.warning(
        "No symbol assets directory found. Searched:\n  %s",
        "\n  ".join(str(p) for p in _get_assets_search_paths()),
    )
    return None


def _load_registries():
    """Lazily load the symbol and component registries from vendored code."""
    global _SYMBOL_REGISTRY, _COMPONENT_REGISTRY, _REGISTRY_LOAD_ERROR

    if _SYMBOL_REGISTRY is not None:
        return

    # Find assets directory
    assets_dir = _find_assets_dir()

    # Load SymbolRegistry (primary source for symbols)
    try:
        from vendor.core.symbols import SymbolRegistry, SymbolSource

        if assets_dir:
            _SYMBOL_REGISTRY = SymbolRegistry(assets_dir=assets_dir)
            stats = _SYMBOL_REGISTRY.get_statistics()
            _logger.info(
                "SymbolRegistry loaded: %d symbols, %d with dexpi_class mappings",
                stats["total"],
                stats["with_dexpi_class"],
            )
        else:
            raise FileNotFoundError("No assets directory found")

    except ImportError as exc:
        _REGISTRY_LOAD_ERROR = exc
        _logger.warning(
            "vendor.core.symbols not available: %s\n"
            "Using built-in default symbols only.",
            exc,
        )
        _SYMBOL_REGISTRY = None
    except Exception as exc:
        _REGISTRY_LOAD_ERROR = exc
        _logger.warning(
            "Failed to load SymbolRegistry: %s\n"
            "Using built-in default symbols only.",
            exc,
        )
        _SYMBOL_REGISTRY = None

    # Load ComponentRegistry (for component definitions)
    try:
        from vendor.core.components import get_registry, ComponentType
        _COMPONENT_REGISTRY = get_registry()
        _logger.info(
            "ComponentRegistry loaded: %d equipment, %d piping, %d instrumentation",
            len(_COMPONENT_REGISTRY.get_all_by_type(ComponentType.EQUIPMENT)),
            len(_COMPONENT_REGISTRY.get_all_by_type(ComponentType.PIPING)),
            len(_COMPONENT_REGISTRY.get_all_by_type(ComponentType.INSTRUMENTATION)),
        )
    except ImportError as exc:
        _logger.debug("ComponentRegistry not available: %s", exc)
        _COMPONENT_REGISTRY = None
    except Exception as exc:
        _logger.warning("Failed to load ComponentRegistry: %s", exc)
        _COMPONENT_REGISTRY = None


# Default symbols for fallback when registry unavailable
DEFAULT_SYMBOLS: Dict[str, Dict[str, Any]] = {
    "pid:pump": {
        "id": "pid:pump",
        "name": "Centrifugal Pump",
        "width": 40,
        "height": 30,
        "ports": [
            {"id": "suction", "direction": "inlet", "x": -20, "y": 0},
            {"id": "discharge", "direction": "outlet", "x": 20, "y": 0},
        ],
    },
    "pid:tank": {
        "id": "pid:tank",
        "name": "Tank",
        "width": 40,
        "height": 60,
        "ports": [
            {"id": "inlet", "direction": "inlet", "x": 0, "y": -30},
            {"id": "outlet", "direction": "outlet", "x": 0, "y": 30},
        ],
    },
    "pid:valve": {
        "id": "pid:valve",
        "name": "Control Valve",
        "width": 20,
        "height": 20,
        "ports": [
            {"id": "line", "direction": "bidirectional", "x": 0, "y": 0},
        ],
    },
    "pid:heat_exchanger": {
        "id": "pid:heat_exchanger",
        "name": "Heat Exchanger",
        "width": 60,
        "height": 40,
        "ports": [
            {"id": "shell_in", "direction": "inlet", "x": -30, "y": 0},
            {"id": "shell_out", "direction": "outlet", "x": 30, "y": 0},
            {"id": "tube_in", "direction": "inlet", "x": 0, "y": -20},
            {"id": "tube_out", "direction": "outlet", "x": 0, "y": 20},
        ],
    },
}

# Fallback class-to-symbol mapping when SymbolRegistry unavailable
_FALLBACK_CLASS_MAP: Dict[str, str] = {
    "Tank": "pid:tank",
    "Vessel": "pid:tank",
    "CentrifugalPump": "pid:pump",
    "Pump": "pid:pump",
    "ReciprocatingPump": "pid:pump",
    "Compressor": "pid:pump",
    "HeatExchanger": "pid:heat_exchanger",
    "PlateHeatExchanger": "pid:heat_exchanger",
    "BallValve": "pid:valve",
    "GateValve": "pid:valve",
    "GlobeValve": "pid:valve",
    "CheckValve": "pid:valve",
    "ButterflyValve": "pid:valve",
}


class SymbolBackend:
    """Lookup symbol definitions from the vendored registry.

    REFACTORED: Uses SymbolRegistry.get_by_dexpi_class() for class lookups
    instead of manual _CLASS_TO_SYMBOL mapping.

    By default, returns placeholder symbols for unknown classes. When
    strict=True, raises SymbolNotFoundError instead.
    """

    def __init__(
        self,
        registry: Optional[Dict[str, dict]] = None,
        strict: bool = False,
        pydexpi_available: bool = False,  # For backward compat
    ) -> None:
        """Initialize the symbol backend.

        Args:
            registry: Custom symbol registry dict. If None, uses vendored SymbolRegistry.
            strict: If True, raise SymbolNotFoundError when symbol not found.
            pydexpi_available: Deprecated, kept for backward compatibility.
        """
        _load_registries()

        # Keep reference to custom registry if provided
        self._custom_registry = registry
        self._strict = strict
        self.pydexpi_available = pydexpi_available  # Backward compat

        # Convert vendored registry to dict format for backward compat
        if registry:
            self.registry = registry
        elif _SYMBOL_REGISTRY:
            self.registry = self._convert_symbol_registry(_SYMBOL_REGISTRY)
            _logger.info(
                "Using SymbolRegistry with %d symbols", len(self.registry)
            )
        else:
            self.registry = DEFAULT_SYMBOLS

    def _convert_symbol_registry(self, sym_reg) -> Dict[str, dict]:
        """Convert SymbolRegistry to dict format for backward compatibility.

        Args:
            sym_reg: SymbolRegistry instance from vendor.core.symbols

        Returns:
            Dictionary mapping symbol IDs to symbol definition dicts
        """
        result: Dict[str, dict] = {}
        for symbol_id, info in sym_reg._symbols.items():
            # Build port list
            ports = []
            if hasattr(info, "ports") and info.ports:
                for p in info.ports:
                    ports.append({
                        "id": p.id,
                        "direction": p.type or p.flow_direction or "bidirectional",
                        "x": p.x,
                        "y": p.y,
                    })

            # Get dimensions from bounding box
            width = 40
            height = 40
            if hasattr(info, "bounding_box") and info.bounding_box:
                width = info.bounding_box.width or 40
                height = info.bounding_box.height or 40

            # Get SVG file path
            svg_path = None
            if info.file_path:
                svg_path = str(sym_reg.assets_dir / info.file_path)

            result[symbol_id] = {
                "id": info.symbol_id,
                "name": info.name,
                "width": width,
                "height": height,
                "ports": ports,
                "dexpi_class": info.dexpi_class,
                "category": info.category.value if hasattr(info.category, "value") else str(info.category),
                "file_path": info.file_path,
                "svg_path": svg_path,  # Full path to SVG
            }

        return result

    @property
    def strict(self) -> bool:
        """Whether strict mode is enabled."""
        return self._strict

    @property
    def registry_available(self) -> bool:
        """Check if the vendored SymbolRegistry was loaded successfully."""
        return _SYMBOL_REGISTRY is not None

    def list_symbols(self) -> Iterable[str]:
        """Return available symbol identifiers."""
        return sorted(self.registry.keys())

    def get_symbol(self, symbol_id: str, strict: Optional[bool] = None) -> Optional[dict]:
        """Return the symbol definition by ID.

        Args:
            symbol_id: Symbol identifier (e.g., 'PP001A', 'pid:pump')
            strict: Override instance strict mode for this call

        Returns:
            Symbol definition dictionary or None

        Raises:
            SymbolNotFoundError: If strict=True and symbol not found
        """
        use_strict = strict if strict is not None else self._strict
        symbol = self.registry.get(symbol_id)

        if not symbol:
            if use_strict:
                raise SymbolNotFoundError(
                    symbol_id,
                    available_symbols=list(self.registry.keys())[:20],
                )
            _logger.debug("Symbol '%s' not found in registry", symbol_id)

        return symbol

    def require_symbol(self, symbol_id: str) -> dict:
        """Get a symbol or raise SymbolNotFoundError.

        Args:
            symbol_id: Symbol identifier

        Returns:
            Symbol definition dictionary

        Raises:
            SymbolNotFoundError: If symbol not found
        """
        symbol = self.registry.get(symbol_id)
        if not symbol:
            raise SymbolNotFoundError(
                symbol_id,
                available_symbols=list(self.registry.keys())[:20],
            )
        return symbol

    def get_symbol_for_class(
        self, dexpi_class: str, strict: Optional[bool] = None
    ) -> Optional[Dict[str, Any]]:
        """Get symbol info for a DEXPI equipment class.

        REFACTORED: Uses SymbolRegistry.get_by_dexpi_class() when available.
        Falls back to _FALLBACK_CLASS_MAP for basic symbols.

        Lookup order:
        1. Exact dexpi_class match in SymbolRegistry (excluding Detail/Origo)
        2. Case-insensitive match
        3. Fuzzy search (last resort)
        4. Fallback map for basic shapes
        5. Return placeholder

        Note: Detail/Origo category symbols are excluded because they contain
        gridlines, dimensions, and annotations that render poorly in FreeCAD.

        Args:
            dexpi_class: DEXPI class name (e.g., 'CentrifugalPump', 'Tank')
            strict: Override instance strict mode for this call

        Returns:
            Symbol definition dictionary

        Raises:
            SymbolNotFoundError: If strict=True and no symbol found
        """
        use_strict = strict if strict is not None else self._strict

        # Try SymbolRegistry first (has the 94 dexpi_class mappings)
        if _SYMBOL_REGISTRY:
            try:
                from vendor.core.symbols import SymbolSource, SymbolCategory

                # Categories to exclude (contain gridlines/dimensions/annotations)
                excluded_categories = {SymbolCategory.DETAIL, SymbolCategory.ORIGO}

                def _get_filtered_symbol(class_name: str):
                    """Get symbol for class, preferring main folder over Detail/Origo."""
                    # Get list of symbol IDs for this class
                    symbol_ids = _SYMBOL_REGISTRY._dexpi_map.get(class_name, [])
                    if not symbol_ids:
                        return None

                    # Get SymbolInfo objects
                    symbols = [
                        _SYMBOL_REGISTRY._symbols[sid]
                        for sid in symbol_ids
                        if sid in _SYMBOL_REGISTRY._symbols
                    ]

                    # Filter out Detail/Origo symbols (prefer clean main folder versions)
                    main_symbols = [s for s in symbols if s.category not in excluded_categories]

                    # Return first main symbol, or first any if none in main folder
                    if main_symbols:
                        return main_symbols[0]
                    elif symbols:
                        return symbols[0]
                    return None

                # 1. Exact match - get filtered symbol
                symbol_info = _get_filtered_symbol(dexpi_class)
                if symbol_info:
                    return self.registry.get(symbol_info.symbol_id)

                # 2. Try without "Custom" prefix
                if dexpi_class.startswith("Custom"):
                    base_class = dexpi_class[6:]
                    symbol_info = _get_filtered_symbol(base_class)
                    if symbol_info:
                        return self.registry.get(symbol_info.symbol_id)

                # 3. Fuzzy search (last resort)
                matches = _SYMBOL_REGISTRY.search(dexpi_class)
                if matches:
                    # Filter fuzzy results too
                    main_matches = [s for s in matches if s.category not in excluded_categories]
                    best_match = main_matches[0] if main_matches else matches[0]
                    _logger.debug(
                        "Fuzzy match for '%s' -> '%s'",
                        dexpi_class, best_match.symbol_id
                    )
                    return self.registry.get(best_match.symbol_id)

            except Exception as exc:
                _logger.debug("SymbolRegistry lookup failed: %s", exc)

        # 4. Fallback to basic shapes
        fallback_id = _FALLBACK_CLASS_MAP.get(dexpi_class)
        if fallback_id:
            symbol = DEFAULT_SYMBOLS.get(fallback_id)
            if symbol:
                _logger.debug(
                    "Using fallback symbol '%s' for class '%s'",
                    fallback_id, dexpi_class
                )
                return symbol

        # No symbol found
        if use_strict:
            raise SymbolNotFoundError(
                f"class:{dexpi_class}",
                available_symbols=list(_SYMBOL_REGISTRY._dexpi_map.keys())[:20]
                if _SYMBOL_REGISTRY else list(_FALLBACK_CLASS_MAP.keys()),
            )

        # 5. Return placeholder
        _logger.warning(
            "No symbol found for DEXPI class '%s'. Using placeholder.",
            dexpi_class,
        )
        return {
            "id": f"pid:{dexpi_class.lower()}",
            "name": dexpi_class,
            "width": 40,
            "height": 40,
            "ports": [],
            "_placeholder": True,
        }

    def get_svg_path(self, symbol_id: str) -> Optional[str]:
        """Get the full path to the SVG file for a symbol.

        Args:
            symbol_id: Symbol ID (e.g., 'PP001A')

        Returns:
            Full path to SVG file, or None if not found
        """
        if _SYMBOL_REGISTRY:
            path = _SYMBOL_REGISTRY.get_symbol_path(symbol_id)
            if path:
                return str(path)

        # Try from our converted registry
        symbol = self.registry.get(symbol_id)
        if symbol and symbol.get("svg_path"):
            return symbol["svg_path"]

        return None

    def describe(self, symbol_id: str) -> str:
        """Return a short human readable description for UI usage."""
        symbol = self.get_symbol(symbol_id, strict=False)
        if not symbol:
            return f"Unknown symbol: {symbol_id}"
        name = symbol.get("name", symbol_id)
        ports = symbol.get("ports", [])
        is_placeholder = symbol.get("_placeholder", False)
        suffix = " [placeholder]" if is_placeholder else ""
        return f"{name} ({len(ports)} ports){suffix}"

    def get_component_library(self) -> Dict[str, List[Dict[str, Any]]]:
        """Get the component library organized by category.

        Returns:
            Dictionary with category names as keys and lists of components
        """
        library: Dict[str, List[Dict[str, Any]]] = {
            "Equipment": [],
            "Valves": [],
            "Piping": [],
            "Instrumentation": [],
        }

        # Use ComponentRegistry if available
        if _COMPONENT_REGISTRY:
            try:
                from vendor.core.components import ComponentType, ComponentCategory

                for defn in _COMPONENT_REGISTRY._definitions.values():
                    symbol = self.get_symbol(defn.symbol_id, strict=False) if defn.symbol_id else None
                    entry = {
                        "class": defn.dexpi_class.__name__,
                        "alias": defn.sfiles_alias,
                        "symbol_id": defn.symbol_id or f"pid:{defn.sfiles_alias}",
                        "name": defn.display_name or defn.dexpi_class.__name__,
                        "category": defn.category.value,
                        "has_symbol": symbol is not None and not symbol.get("_placeholder", False),
                        "nozzle_count": defn.nozzle_count_default,
                        "connection_count": defn.connection_count,
                    }

                    if defn.component_type == ComponentType.EQUIPMENT:
                        library["Equipment"].append(entry)
                    elif defn.component_type == ComponentType.PIPING:
                        if defn.category == ComponentCategory.VALVE:
                            library["Valves"].append(entry)
                        else:
                            library["Piping"].append(entry)
                    elif defn.component_type == ComponentType.INSTRUMENTATION:
                        library["Instrumentation"].append(entry)

                _logger.debug(
                    "Component library: %d equipment, %d valves, %d piping, %d instrumentation",
                    len(library["Equipment"]),
                    len(library["Valves"]),
                    len(library["Piping"]),
                    len(library["Instrumentation"]),
                )
                return library

            except Exception as exc:
                _logger.warning("Failed to build library from ComponentRegistry: %s", exc)

        # Fallback to basic symbols
        for class_name, symbol_id in _FALLBACK_CLASS_MAP.items():
            symbol = DEFAULT_SYMBOLS.get(symbol_id)
            if symbol:
                entry = {
                    "class": class_name,
                    "symbol_id": symbol_id,
                    "name": symbol.get("name", class_name),
                    "has_symbol": True,
                }
                if "Valve" in class_name:
                    library["Valves"].append(entry)
                else:
                    library["Equipment"].append(entry)

        return library

    def get_component_definition(self, dexpi_class: str) -> Optional[Dict[str, Any]]:
        """Get the full component definition for a DEXPI class.

        Args:
            dexpi_class: DEXPI class name or SFILES alias

        Returns:
            Component definition dictionary or None
        """
        if not _COMPONENT_REGISTRY:
            return None

        defn = _COMPONENT_REGISTRY.get_by_alias(dexpi_class.lower())
        if not defn:
            for d in _COMPONENT_REGISTRY._definitions.values():
                if d.dexpi_class.__name__ == dexpi_class:
                    defn = d
                    break

        if not defn:
            return None

        return {
            "class": defn.dexpi_class.__name__,
            "alias": defn.sfiles_alias,
            "type": defn.component_type.value,
            "category": defn.category.value,
            "display_name": defn.display_name,
            "description": defn.description,
            "symbol_id": defn.symbol_id,
            "nozzle_count": defn.nozzle_count_default,
            "connection_count": defn.connection_count,
            "family": defn.family,
            "is_primary": defn.is_primary,
        }

    @property
    def component_registry_available(self) -> bool:
        """Check if the vendored ComponentRegistry was loaded successfully."""
        return _COMPONENT_REGISTRY is not None


def get_component_registry():
    """Get the vendored ComponentRegistry singleton.

    Returns None if not available.
    """
    _load_registries()
    return _COMPONENT_REGISTRY


def get_symbol_registry():
    """Get the vendored SymbolRegistry singleton.

    Returns None if not available.
    """
    _load_registries()
    return _SYMBOL_REGISTRY
