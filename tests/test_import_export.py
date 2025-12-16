from addon.PIDWorkbench.backend.dexpi_backend import DexpiBackend


def test_dexpi_round_trip(tmp_path):
    backend = DexpiBackend()
    model = {"equipment": [{"id": "pump-1"}], "connections": []}
    path = tmp_path / "model.json"

    backend.save_to_file(model, path)
    loaded = backend.load_from_file(path)

    assert loaded.get("equipment") == model["equipment"]
    assert backend.validate({"equipment": [], "connections": []}) is True
