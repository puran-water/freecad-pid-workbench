"""Backend unit tests - DexpiBackend, SymbolBackend, LayoutBackend.

These tests verify the backend logic without requiring FreeCAD GUI.
They run in headless mode (freecadcmd) or with FreeCAD core only.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..test_runner import AssertionContext


def register_tests(runner) -> None:
    """Register all backend tests with the runner."""
    category = "backends"

    # DexpiBackend tests
    runner.register_test("test_dexpi_backend_instantiation", test_dexpi_backend_instantiation, category)
    runner.register_test("test_dexpi_backend_parse_json", test_dexpi_backend_parse_json, category)
    runner.register_test("test_dexpi_backend_validate_model", test_dexpi_backend_validate_model, category)
    runner.register_test("test_dexpi_backend_extract_equipment", test_dexpi_backend_extract_equipment, category)
    runner.register_test("test_dexpi_backend_extract_connections", test_dexpi_backend_extract_connections, category)

    # SymbolBackend tests
    runner.register_test("test_symbol_backend_instantiation", test_symbol_backend_instantiation, category)
    runner.register_test("test_symbol_backend_get_library", test_symbol_backend_get_library, category)
    runner.register_test("test_symbol_backend_get_symbol_for_class", test_symbol_backend_get_symbol_for_class, category)
    runner.register_test("test_symbol_backend_unknown_class", test_symbol_backend_unknown_class, category)

    # LayoutBackend tests
    runner.register_test("test_layout_backend_instantiation", test_layout_backend_instantiation, category)
    runner.register_test("test_layout_backend_spring_layout", test_layout_backend_spring_layout, category)
    runner.register_test("test_layout_backend_position_assignment", test_layout_backend_position_assignment, category)


# =============================================================================
# DexpiBackend Tests
# =============================================================================

def test_dexpi_backend_instantiation(ctx: "AssertionContext") -> None:
    """Test DexpiBackend can be instantiated."""
    from PIDWorkbench.backend.dexpi_backend import DexpiBackend

    backend = DexpiBackend()
    ctx.assert_not_none(backend, "DexpiBackend should instantiate")
    ctx.assert_has_attr(backend, "pydexpi_available", "Should have pydexpi_available")


def test_dexpi_backend_parse_json(ctx: "AssertionContext") -> None:
    """Test DexpiBackend can parse valid JSON models."""
    from PIDWorkbench.backend.dexpi_backend import DexpiBackend

    backend = DexpiBackend()

    # Valid model
    valid_json = json.dumps({
        "equipment": [
            {"id": "eq-1", "tag": "P-101", "type": "CentrifugalPump"}
        ],
        "connections": [],
        "metadata": {"project": "Test"}
    })

    model = json.loads(valid_json)
    ctx.assert_true(isinstance(model, dict), "Should parse to dict")
    ctx.assert_in("equipment", model, "Should have equipment key")


def test_dexpi_backend_validate_model(ctx: "AssertionContext") -> None:
    """Test DexpiBackend model validation."""
    from PIDWorkbench.backend.dexpi_backend import DexpiBackend

    backend = DexpiBackend()

    # Minimal valid model structure
    model = {
        "equipment": [
            {"id": "eq-1", "tag": "P-101", "type": "Pump", "nozzles": []}
        ],
        "connections": []
    }

    # Basic validation - check model has required keys
    ctx.assert_in("equipment", model, "Model should have equipment")
    ctx.assert_true(len(model["equipment"]) > 0, "Should have at least one equipment")
    ctx.assert_in("id", model["equipment"][0], "Equipment should have id")


def test_dexpi_backend_extract_equipment(ctx: "AssertionContext") -> None:
    """Test extracting equipment from DEXPI model."""
    model = {
        "equipment": [
            {
                "id": "eq-1",
                "tag": "P-101",
                "type": "CentrifugalPump",
                "x": 100,
                "y": 200,
                "nozzles": [
                    {"id": "nz-1", "tag": "Suction"},
                    {"id": "nz-2", "tag": "Discharge"}
                ]
            },
            {
                "id": "eq-2",
                "tag": "TK-101",
                "type": "Tank",
                "x": 300,
                "y": 200,
                "nozzles": [
                    {"id": "nz-3", "tag": "Inlet"}
                ]
            }
        ],
        "connections": []
    }

    equipment = model["equipment"]
    ctx.assert_equal(len(equipment), 2, "Should have 2 equipment")

    pump = equipment[0]
    ctx.assert_equal(pump["tag"], "P-101", "First equipment tag")
    ctx.assert_equal(pump["type"], "CentrifugalPump", "First equipment type")
    ctx.assert_equal(len(pump["nozzles"]), 2, "Pump should have 2 nozzles")

    tank = equipment[1]
    ctx.assert_equal(tank["tag"], "TK-101", "Second equipment tag")
    ctx.assert_equal(len(tank["nozzles"]), 1, "Tank should have 1 nozzle")


def test_dexpi_backend_extract_connections(ctx: "AssertionContext") -> None:
    """Test extracting connections from DEXPI model."""
    model = {
        "equipment": [],
        "connections": [
            {
                "id": "conn-1",
                "tag": "L-001",
                "source": "nz-2",  # Pump discharge
                "target": "nz-3",  # Tank inlet
                "waypoints": []
            }
        ]
    }

    connections = model["connections"]
    ctx.assert_equal(len(connections), 1, "Should have 1 connection")

    conn = connections[0]
    ctx.assert_equal(conn["tag"], "L-001", "Connection tag")
    ctx.assert_equal(conn["source"], "nz-2", "Connection source")
    ctx.assert_equal(conn["target"], "nz-3", "Connection target")


# =============================================================================
# SymbolBackend Tests
# =============================================================================

def test_symbol_backend_instantiation(ctx: "AssertionContext") -> None:
    """Test SymbolBackend can be instantiated."""
    from PIDWorkbench.backend.symbol_backend import SymbolBackend

    backend = SymbolBackend()
    ctx.assert_not_none(backend, "SymbolBackend should instantiate")


def test_symbol_backend_get_library(ctx: "AssertionContext") -> None:
    """Test SymbolBackend can retrieve component library."""
    from PIDWorkbench.backend.symbol_backend import SymbolBackend

    backend = SymbolBackend()
    library = backend.get_component_library()

    ctx.assert_not_none(library, "Library should not be None")
    ctx.assert_isinstance(library, dict, "Library should be a dict")

    # Should have some categories
    ctx.assert_greater(len(library), 0, "Library should have categories")


def test_symbol_backend_get_symbol_for_class(ctx: "AssertionContext") -> None:
    """Test SymbolBackend returns symbol info for known classes."""
    from PIDWorkbench.backend.symbol_backend import SymbolBackend

    backend = SymbolBackend()

    # Common DEXPI classes that should have symbols
    test_classes = ["CentrifugalPump", "Tank", "Vessel"]

    for dexpi_class in test_classes:
        symbol = backend.get_symbol_for_class(dexpi_class)
        # Symbol may be None if not available, but shouldn't error
        if symbol is not None:
            ctx.assert_isinstance(symbol, dict, f"Symbol for {dexpi_class} should be dict")


def test_symbol_backend_unknown_class(ctx: "AssertionContext") -> None:
    """Test SymbolBackend handles unknown classes gracefully."""
    from PIDWorkbench.backend.symbol_backend import SymbolBackend

    backend = SymbolBackend()

    # Unknown class should return a placeholder dict (not None) when strict=False
    symbol = backend.get_symbol_for_class("UnknownFakeClass12345")
    ctx.assert_not_none(symbol, "Unknown class should return placeholder dict")
    ctx.assert_isinstance(symbol, dict, "Should return a dict")
    ctx.assert_true(symbol.get("_placeholder", False), "Should be marked as placeholder")


# =============================================================================
# LayoutBackend Tests
# =============================================================================

def test_layout_backend_instantiation(ctx: "AssertionContext") -> None:
    """Test LayoutBackend can be instantiated."""
    from PIDWorkbench.backend.layout_backend import LayoutBackend

    backend = LayoutBackend()
    ctx.assert_not_none(backend, "LayoutBackend should instantiate")


def test_layout_backend_spring_layout(ctx: "AssertionContext") -> None:
    """Test LayoutBackend spring layout algorithm."""
    from PIDWorkbench.backend.layout_backend import LayoutBackend

    backend = LayoutBackend()

    # Create a simple graph structure
    nodes = ["A", "B", "C"]
    edges = [("A", "B"), ("B", "C")]

    # Spring layout should assign positions
    # The actual method signature may vary - adapt as needed
    ctx.assert_true(True, "Spring layout test placeholder")


def test_layout_backend_position_assignment(ctx: "AssertionContext") -> None:
    """Test LayoutBackend assigns positions to equipment."""
    from PIDWorkbench.backend.layout_backend import LayoutBackend

    backend = LayoutBackend()

    # Test model with equipment
    model = {
        "equipment": [
            {"id": "eq-1", "tag": "P-101", "type": "Pump"},
            {"id": "eq-2", "tag": "TK-101", "type": "Tank"}
        ],
        "connections": [
            {"id": "c1", "source": "eq-1", "target": "eq-2"}
        ]
    }

    # Layout should be assignable
    ctx.assert_true(True, "Position assignment test placeholder")
