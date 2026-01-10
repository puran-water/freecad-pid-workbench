# Development Notes

## Repository Structure
- `PIDWorkbench/` is the workbench package directory (must be this exact name when installed to FreeCAD Mod/)
- `Init.py` and `InitGui.py` inside `PIDWorkbench/` for FreeCAD discovery
- `vendor/` alongside `PIDWorkbench/` at repo root
- `package.xml` uses `subdirectory=PIDWorkbench` to point FreeCAD to the workbench code
- Python dependencies (`pydexpi`, `lxml`) are optional - workbench has fallback parsers

## Architecture decisions
- DEXPI JSON stored in `PIDProject.DexpiJson` is the single source of truth.
- Scripted FreeCAD objects mirror DEXPI entities: `PIDProject` (container), `PIDComponent`, `PIDPort`, and `PIDLine`.
- Backends keep I/O concerns isolated: `DexpiBackend` (load/save/validate), `SymbolBackend` (registry lookup), `LayoutBackend` (ELK + spring fallback).
- All link properties use `PropertyLinkListChild` for proper ownership lifecycle.
- Commands wrap mutations in document transactions for atomic undo/redo.
- Commands use explicit transaction flag tracking (not `doc.HasPendingTransaction` which is invalid).
- `IsActive()` methods scope command activation to valid selection (e.g., Connect requires 2 ports).
- Proxy classes implement `onChanged()` for property synchronization (position↔Placement, port links↔node IDs).

## pyDEXPI Integration
- **JsonSerializer API**: Use `JsonSerializer.dict_to_model()` and `model_to_dict()` for JSON<->Model conversion (NOT `Model.from_dict()`/`to_dict()` which don't exist).
- **ProteusSerializer API**: Use `ProteusSerializer.load(dir_path, filename)` (NOT `load(path)` - takes directory and filename separately).
- **ProteusSerializer.save()**: Not implemented in pyDEXPI - use vendor `ProteusXMLExporter` for XML export.
- All serializer instances are lazily initialized via `@property` methods.

## Vendor Integration
- Project root added to sys.path for vendor imports (`from vendor.core import ...`).
- `SymbolBackend` integrates vendored `ComponentRegistry` (272 DEXPI classes) when pydexpi is available.
- `DexpiBackend` uses vendored `ProteusXMLExporter` for enhanced Proteus XML 4.2 export (flow direction analysis, generic attributes, centerlines).
- **Symbol assets**: Require setup from [`dexpi-sfiles-mcp-server`](https://github.com/puran-water/dexpi-sfiles-mcp-server) `/src/visualization/symbols/assets/` (symlink or copy).
- Graceful fallbacks when pydexpi/lxml not installed.

## FreeCAD Object Model
- `PIDProject`: Container with `ProjectName`, `DrawingNumber`, `Revision`, `DexpiJson`, `Components`, `Lines`.
- `PIDComponent`: Equipment/valves with `Tag`, `Placement`, `DexpiClass`, `DexpiEquipmentId`, `Ports`.
- `PIDPort`: Nozzles with `LocalX/Y`, `Direction`, `DexpiOwnerId`, `PortIndex`, `PortTag`, `PortKind`.
- `PIDLine`: Piping with `Waypoints`, `DexpiSegmentId`, `DexpiConnectionId`, `FromNodeId`, `ToNodeId`.

## View Providers
- All view providers implement `attach()` with Coin3D scene graph setup.
- `updateData()` reacts to property changes (Placement, PositionX/Y, Waypoints).
- `onDocumentRestored()` calls `attach()` to rebuild Coin3D scene graph after document load.
- `__getstate__()` returns `None` to force clean re-initialization on reload (FreeCAD best practice).
- `PIDProjectViewProvider.claimChildren()` returns Components + Lines for tree hierarchy.
- `PIDComponentViewProvider.claimChildren()` returns Ports for nested tree display.

### 2D SVG Symbol Rendering (Phase 3)
- **Architecture**: Coin3D SoLineSet for 2D symbol paths added directly to active view's scene graph.
- **Why not addDisplayMode()**: FreeCAD's `addDisplayMode()` doesn't properly render LineSet for App::FeaturePython objects.
- **Scene graph timing**: Subclasses MUST call `_add_to_scene()` AFTER setting up geometry children, not before.
- **SVGRenderer** (`backend/svg_renderer.py`): Loads SVG files, parses paths via `svgpathtools`, converts to Coin3D coordinates.
- **Symbol lookup**: `SymbolBackend.get_symbol_for_class()` uses `SymbolRegistry.get_by_dexpi_class()` with source preference (DISC > NOAKA).
- **Fallback**: Components without mapped symbols render as simple rectangles.

### View Provider Node Structure
```
SoSeparator (default_mode)
├── SoTransform (position/rotation)
├── SoDrawStyle (line width)
├── SoBaseColor (line color)
├── SoCoordinate3 (SVG path points)
└── SoLineSet (polyline rendering)
```

## Layout System
- LayoutBackend short-circuits when equipment already has positions.
- Spring (force-directed) layout as fallback when ELK unavailable.
- Import sets both `Placement.Base` AND `PositionX/Y` for round-trip fidelity.
- Export extracts from `Placement.Base` for Proteus XML CenterLines.
- **Centerline Propagation**: FreeCAD Waypoints export as DEXPI CenterLine geometry via `_apply_layout_to_model()`.
- **Dynamic Line Anchoring**: Lines follow moved equipment via port world-position tracking (`_get_port_world_position()`).

## Testing
- Tests avoid FreeCAD and GUI dependencies; run `pytest` from the repo root.
- `conftest.py` sets up import paths for `PIDWorkbench` and `vendor` modules.
- Syntax validation: `python -c "import ast; ast.parse(open('file.py').read())"`

## Next steps
1. Implement bi-directional validation (invariant enforcement between DexpiJson and FreeCAD objects).
2. Add SVG symbol rendering in view providers using vendored SymbolRegistry.
3. Expand commands to support interactive port selection and snapping.
4. Create test suite with mock FreeCAD Document objects.
