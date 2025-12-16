from addon.PIDWorkbench.backend.layout_backend import LayoutBackend


def test_layout_fallback_preserves_nodes_and_edges(tmp_path):
    # Use a non-existent worker to force the Python fallback without calling Node.js
    backend = LayoutBackend(worker_path=tmp_path / "missing.js")
    components = [
        {"id": "A", "label": "Pump"},
        {"id": "B", "label": "Valve"},
    ]
    lines = [{"id": "L1", "from": "A", "to": "B", "waypoints": []}]

    # Use compute_layout_raw for direct component/line input
    result = backend.compute_layout_raw(components, lines)

    assert {n["id"] for n in result["nodes"]} == {"A", "B"}
    assert result["edges"][0]["id"] == "L1"


def test_compute_layout_with_model(tmp_path):
    """Test compute_layout with a DEXPI model dict."""
    backend = LayoutBackend(worker_path=tmp_path / "missing.js")
    model = {
        "equipment": [
            {"id": "E1", "tag": "P-101", "type": "Pump"},
            {"id": "E2", "tag": "V-101", "type": "Valve"},
        ],
        "connections": [
            {"id": "C1", "source": "N1", "target": "N2"},
        ],
    }

    result = backend.compute_layout(model)

    # Should return positions dict and edges dict
    assert "positions" in result
    assert "edges" in result
    assert "E1" in result["positions"]
    assert "E2" in result["positions"]
