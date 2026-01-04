"""Symbol resolution backend.

Symbols are vendor-provided SVG/geometry definitions that map DEXPI equipment
classes to FreeCAD shapes. The backend exposes a tiny registry wrapper so the
rest of the workbench can stay agnostic to the storage format.

FAIL LOUDLY PHILOSOPHY:
- When a symbol is not found and strict mode is enabled, SymbolNotFoundError
  is raised with available alternatives.
- When the vendored registry cannot be loaded, a WARNING is logged with
  information about what features are unavailable.
- Placeholder symbols are only returned when strict=False, with a log message.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..exceptions import SymbolNotFoundError

_logger = logging.getLogger(__name__)

# Try to import from vendored code
_SYMBOL_REGISTRY = None
_CLASS_TO_SYMBOL: Dict[str, str] = {}


_REGISTRY_LOAD_ERROR: Optional[Exception] = None


_COMPONENT_REGISTRY = None


def _load_symbol_registry():
    """Lazily load the symbol registry from vendored code.

    If the vendored registry cannot be loaded, logs a WARNING and uses
    an empty registry. The default symbols defined below will still work.
    """
    global _SYMBOL_REGISTRY, _CLASS_TO_SYMBOL, _REGISTRY_LOAD_ERROR, _COMPONENT_REGISTRY

    if _SYMBOL_REGISTRY is not None:
        return

    # Try to load vendored ComponentRegistry (covers all 272 DEXPI classes)
    try:
        from vendor.core.components import get_registry, ComponentType
        _COMPONENT_REGISTRY = get_registry()
        _logger.info(
            "Vendored ComponentRegistry loaded: %d equipment, %d piping, %d instrumentation",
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

    # Try to load vendored SymbolRegistry
    try:
        from vendor.core.symbols import SymbolRegistry
        _SYMBOL_REGISTRY = SymbolRegistry()
        _logger.debug("Vendored symbol registry loaded successfully")
    except ImportError as exc:
        _REGISTRY_LOAD_ERROR = exc
        _logger.warning(
            "Vendored symbol registry not available: %s\n"
            "Using built-in default symbols. Some equipment types may show as placeholders.",
            exc,
        )
        _SYMBOL_REGISTRY = {}
    except Exception as exc:
        _REGISTRY_LOAD_ERROR = exc
        _logger.warning(
            "Failed to load vendored symbol registry: %s\n"
            "Using built-in default symbols.",
            exc,
        )
        _SYMBOL_REGISTRY = {}

    # Build class-to-symbol mapping from ComponentRegistry if available
    if _COMPONENT_REGISTRY:
        _CLASS_TO_SYMBOL.clear()
        for defn in _COMPONENT_REGISTRY._definitions.values():
            class_name = defn.dexpi_class.__name__
            symbol_id = defn.symbol_id or f"pid:{defn.sfiles_alias}"
            _CLASS_TO_SYMBOL[class_name] = symbol_id
            # Also map by alias for easier lookup
            _CLASS_TO_SYMBOL[defn.sfiles_alias] = symbol_id
        _logger.info("Loaded %d class-to-symbol mappings from ComponentRegistry", len(_CLASS_TO_SYMBOL))
    else:
        # Fallback to hardcoded mapping
        _CLASS_TO_SYMBOL.update({
            # Equipment
            "Tank": "pid:tank",
            "Vessel": "pid:vessel",
            "CentrifugalPump": "pid:pump",
            "Pump": "pid:pump",
            "ReciprocatingPump": "pid:pump_reciprocating",
            "Compressor": "pid:compressor",
            "HeatExchanger": "pid:heat_exchanger",
            "TubularHeatExchanger": "pid:heat_exchanger_tubular",
            "PlateHeatExchanger": "pid:heat_exchanger_plate",
            "ProcessColumn": "pid:column",
            "Reactor": "pid:reactor",
            "Mixer": "pid:mixer",
            "Filter": "pid:filter",
            "Separator": "pid:separator",
            # Valves
            "BallValve": "pid:valve_ball",
            "GateValve": "pid:valve_gate",
            "GlobeValve": "pid:valve_globe",
            "CheckValve": "pid:valve_check",
            "ButterflyValve": "pid:valve_butterfly",
            "ControlValve": "pid:valve_control",
            # Instrumentation
            "Transmitter": "pid:transmitter",
            "Indicator": "pid:indicator",
            "Controller": "pid:controller",
        })


# Default symbols for fallback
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


class SymbolBackend:
    """Lookup symbol definitions from the vendored registry.

    By default, returns placeholder symbols for unknown classes. When
    strict=True, raises SymbolNotFoundError instead.
    """

    def __init__(
        self, registry: Optional[Dict[str, dict]] = None, strict: bool = False
    ) -> None:
        """Initialize the symbol backend.

        Args:
            registry: Custom symbol registry. If None, attempts to use vendored
                     SymbolRegistry, falling back to DEFAULT_SYMBOLS.
            strict: If True, raise SymbolNotFoundError when a symbol is not
                   found. Default False returns placeholders with warnings.
        """
        _load_symbol_registry()

        # Priority: custom registry > vendored SymbolRegistry > DEFAULT_SYMBOLS
        if registry:
            self.registry = registry
        elif _SYMBOL_REGISTRY and hasattr(_SYMBOL_REGISTRY, "_symbols"):
            # Convert vendored SymbolRegistry to dict format
            self.registry = self._convert_symbol_registry(_SYMBOL_REGISTRY)
            _logger.info(
                "Using vendored SymbolRegistry with %d symbols", len(self.registry)
            )
        else:
            self.registry = DEFAULT_SYMBOLS

        self._strict = strict

    def _convert_symbol_registry(self, sym_reg) -> Dict[str, dict]:
        """Convert vendored SymbolRegistry to dict format expected by this class.

        Args:
            sym_reg: SymbolRegistry instance from vendor.core.symbols

        Returns:
            Dictionary mapping symbol IDs to symbol definition dicts
        """
        result: Dict[str, dict] = {}
        for symbol_id, info in sym_reg._symbols.items():
            # Build port list from SymbolInfo.ports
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
            width = 40  # Default
            height = 40
            if hasattr(info, "bounding_box") and info.bounding_box:
                width = info.bounding_box.width or 40
                height = info.bounding_box.height or 40

            result[symbol_id] = {
                "id": info.symbol_id,
                "name": info.name,
                "width": width,
                "height": height,
                "ports": ports,
                "dexpi_class": info.dexpi_class,
                "category": info.category.value if hasattr(info.category, "value") else str(info.category),
                "file_path": info.file_path,
            }

        return result

    @property
    def strict(self) -> bool:
        """Whether strict mode is enabled."""
        return self._strict

    @property
    def registry_available(self) -> bool:
        """Check if the vendored registry was loaded successfully."""
        return _REGISTRY_LOAD_ERROR is None

    def list_symbols(self) -> Iterable[str]:
        """Return available symbol identifiers."""
        return sorted(self.registry.keys())

    def get_symbol(self, symbol_id: str, strict: Optional[bool] = None) -> Optional[dict]:
        """Return the symbol definition.

        Args:
            symbol_id: Symbol identifier (e.g., 'pid:pump')
            strict: Override instance strict mode for this call

        Returns:
            Symbol definition dictionary

        Raises:
            SymbolNotFoundError: If strict=True and symbol not found
        """
        use_strict = strict if strict is not None else self._strict
        symbol = self.registry.get(symbol_id)

        if not symbol:
            if use_strict:
                raise SymbolNotFoundError(
                    symbol_id,
                    available_symbols=list(self.registry.keys()),
                )
            _logger.warning("Symbol '%s' not found in registry", symbol_id)

        return symbol

    def require_symbol(self, symbol_id: str) -> dict:
        """Get a symbol or raise SymbolNotFoundError.

        Use this when a symbol is REQUIRED and cannot fall back.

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
                available_symbols=list(self.registry.keys()),
            )
        return symbol

    def get_symbol_for_class(
        self, dexpi_class: str, strict: Optional[bool] = None
    ) -> Optional[Dict[str, Any]]:
        """Get symbol info for a DEXPI equipment class.

        Args:
            dexpi_class: DEXPI class name (e.g., 'CentrifugalPump', 'Tank')
            strict: Override instance strict mode for this call

        Returns:
            Symbol definition dictionary

        Raises:
            SymbolNotFoundError: If strict=True and no symbol found for class
        """
        use_strict = strict if strict is not None else self._strict

        # Look up symbol ID from class mapping
        symbol_id = _CLASS_TO_SYMBOL.get(dexpi_class)

        if symbol_id:
            symbol = self.get_symbol(symbol_id, strict=False)
            if symbol:
                return symbol

        # Try generic lookup by normalizing class name
        normalized = dexpi_class.lower().replace("_", "")
        for class_name, sid in _CLASS_TO_SYMBOL.items():
            if class_name.lower().replace("_", "") == normalized:
                symbol = self.get_symbol(sid, strict=False)
                if symbol:
                    return symbol

        # No symbol found
        if use_strict:
            raise SymbolNotFoundError(
                f"class:{dexpi_class}",
                available_symbols=list(_CLASS_TO_SYMBOL.keys()),
            )

        # Return a generic placeholder
        _logger.warning(
            "No symbol found for DEXPI class '%s'. Using placeholder.\n"
            "To add this symbol, update _CLASS_TO_SYMBOL mapping or add to registry.",
            dexpi_class,
        )
        return {
            "id": f"pid:{dexpi_class.lower()}",
            "name": dexpi_class,
            "width": 40,
            "height": 40,
            "ports": [],
            "_placeholder": True,  # Mark as placeholder for consumers
        }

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

        If the vendored ComponentRegistry is available, uses the full 272
        component definitions. Otherwise falls back to the built-in mapping.

        Returns:
            Dictionary with category names as keys and lists of components as values
        """
        library: Dict[str, List[Dict[str, Any]]] = {
            "Equipment": [],
            "Valves": [],
            "Piping": [],
            "Instrumentation": [],
        }

        # Use ComponentRegistry if available for full 272-class coverage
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

                    # Categorize based on ComponentType
                    if defn.component_type == ComponentType.EQUIPMENT:
                        library["Equipment"].append(entry)
                    elif defn.component_type == ComponentType.PIPING:
                        if defn.category == ComponentCategory.VALVE:
                            library["Valves"].append(entry)
                        else:
                            library["Piping"].append(entry)
                    elif defn.component_type == ComponentType.INSTRUMENTATION:
                        library["Instrumentation"].append(entry)

                _logger.info(
                    "Component library from ComponentRegistry: %d equipment, %d valves, "
                    "%d piping, %d instrumentation",
                    len(library["Equipment"]),
                    len(library["Valves"]),
                    len(library["Piping"]),
                    len(library["Instrumentation"]),
                )
                return library

            except Exception as exc:
                _logger.warning("Failed to build library from ComponentRegistry: %s", exc)

        # Fallback to hardcoded mapping
        for class_name, symbol_id in _CLASS_TO_SYMBOL.items():
            symbol = self.get_symbol(symbol_id, strict=False)
            if symbol:
                entry = {
                    "class": class_name,
                    "symbol_id": symbol_id,
                    "name": symbol.get("name", class_name),
                    "has_symbol": not symbol.get("_placeholder", False),
                }
                if "Valve" in class_name:
                    library["Valves"].append(entry)
                elif class_name in ("Transmitter", "Indicator", "Controller"):
                    library["Instrumentation"].append(entry)
                else:
                    library["Equipment"].append(entry)

        # Log summary of available symbols
        total = sum(len(v) for v in library.values())
        with_symbols = sum(
            1 for cat in library.values() for entry in cat if entry.get("has_symbol")
        )
        if with_symbols < total:
            _logger.info(
                "Component library: %d/%d classes have symbols defined. "
                "Others will use placeholders.",
                with_symbols,
                total,
            )

        return library

    def get_component_definition(self, dexpi_class: str) -> Optional[Dict[str, Any]]:
        """Get the full component definition for a DEXPI class.

        Uses the vendored ComponentRegistry if available.

        Args:
            dexpi_class: DEXPI class name or SFILES alias

        Returns:
            Component definition dictionary or None
        """
        if not _COMPONENT_REGISTRY:
            return None

        defn = _COMPONENT_REGISTRY.get_by_alias(dexpi_class.lower())
        if not defn:
            # Try as class name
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
    _load_symbol_registry()
    return _COMPONENT_REGISTRY
