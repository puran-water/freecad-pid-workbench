# FreeCAD P&ID Workbench

A FreeCAD workbench for editing Process & Instrumentation Diagrams (P&ID) using DEXPI as the canonical data format. Supports lossless round-trip import/export of Proteus XML 4.2 and DEXPI JSON.


> **⚠️ DEVELOPMENT STATUS: This project is under active development and is not yet production-ready. APIs, interfaces, and functionality may change without notice. Use at your own risk for evaluation and testing purposes only. Not recommended for production deployments.**

## Features

- **Import/Export**: Load and save DEXPI JSON and Proteus XML 4.2 files
- **Canonical Model Fidelity**: Stores full pyDEXPI model in `PIDProject.DexpiJson` for lossless round-trip
- **Scripted FreeCAD Objects**: `PIDProject`, `PIDComponent`, `PIDPort`, `PIDLine` with full property support
- **Symbol Registry**: 272+ DEXPI equipment classes mapped to symbols (via vendored assets)
- **Layout Engine**: ELK orthogonal routing (Node.js) with spring layout fallback
- **Centerline Propagation**: FreeCAD polyline waypoints export as DEXPI CenterLine geometry
- **Dynamic Line Anchoring**: Lines follow moved equipment via port world-position tracking

## Requirements

- **FreeCAD**: 0.21+ (Python 3.10+)
- **Python packages** (optional - workbench has fallbacks):
  - `pydexpi>=0.2.0` - Full DEXPI model support
  - `lxml>=4.9.0` - Proteus XML export
- **Optional**: Node.js 18+ for ELK orthogonal layout

> **Note**: The installed folder name MUST be `PIDWorkbench` (exact spelling). FreeCAD cannot import hyphenated module names.

## Quick Start

```bash
# Clone to FreeCAD Mod directory (folder name must be PIDWorkbench)
cd ~/.local/share/FreeCAD/Mod/
git clone https://github.com/circleh2o/freecad-pid-workbench.git PIDWorkbench

# Optional: Install Python dependencies for full functionality
pip install pydexpi lxml

# Optional: Install ELK layout service
cd PIDWorkbench/layout_service && npm install
```

See [SETUP.md](SETUP.md) for detailed installation instructions including symbol asset setup.

## Symbol Assets Setup

The workbench requires symbol assets from the [`dexpi-sfiles-mcp-server`](https://github.com/puran-water/dexpi-sfiles-mcp-server) repository for full 272-class DEXPI coverage. See [SETUP.md](SETUP.md#symbol-assets-from-dexpi-sfiles-mcp-server) for setup instructions.

## Usage

1. **Import**: Use **P&ID → Import DEXPI** to load a JSON or Proteus XML file
2. **Edit**: Move components, route lines, modify properties via the Properties panel
3. **Export**: Use **P&ID → Export DEXPI** to save back to JSON or Proteus XML

The canonical DEXPI model is stored in `PIDProject.DexpiJson`. Layout positions and centerlines are extracted from FreeCAD objects during export and merged into the model.

## Architecture

```
PIDWorkbench/
├── backend/
│   ├── dexpi_backend.py    # pyDEXPI integration (JsonSerializer, ProteusSerializer)
│   ├── layout_backend.py   # ELK + spring layout
│   └── symbol_backend.py   # Symbol registry wrapper
├── commands/               # FreeCAD commands (import, export, add, connect)
├── objects/                # Scripted objects (PIDProject, PIDComponent, etc.)
├── panels/                 # UI panels
└── resources/              # Icons and assets

vendor/
├── core/                   # ComponentRegistry, SymbolRegistry
├── exporters/              # ProteusXMLExporter
├── models/                 # LayoutMetadata, EdgeRoute
└── visualization/symbols/  # Symbol catalog and SVG assets
```

## Development

```bash
# Run tests (GUI-free)
pytest tests/

# Syntax validation
python -c "import ast; ast.parse(open('PIDWorkbench/backend/dexpi_backend.py').read())"
```

Tests use `conftest.py` to set up import paths for `PIDWorkbench` and `vendor` modules.

## pyDEXPI Integration

The workbench uses pyDEXPI's serializer APIs correctly:
- `JsonSerializer.dict_to_model()` / `model_to_dict()` for JSON conversion
- `ProteusSerializer.load(dir_path, filename)` for XML import
- Vendor `ProteusXMLExporter` for enhanced XML export with centerlines

## License

GNU Affero General Public License v3.0 - see [LICENSE](LICENSE)
