# Development Notes

## Architecture decisions
- DEXPI JSON stored in `PIDProject.DexpiJson` is the single source of truth.
- Scripted FreeCAD objects mirror DEXPI entities: `PIDProject` (container), `PIDComponent`, `PIDPort`, and `PIDLine`.
- Backends keep I/O concerns isolated: `DexpiBackend` (load/save/validate), `SymbolBackend` (registry lookup), `LayoutBackend` (ELK + spring fallback).
- All link properties use `PropertyLinkListChild` for proper ownership lifecycle.
- Commands wrap mutations in document transactions for atomic undo/redo.
- Commands use explicit transaction flag tracking (not `doc.HasPendingTransaction` which is invalid).
- `IsActive()` methods scope command activation to valid selection (e.g., Connect requires 2 ports).
- Proxy classes implement `onChanged()` for property synchronization (position↔Placement, port links↔node IDs).

## Vendor Integration
- Project root added to sys.path for vendor imports (`from vendor.core import ...`).
- `SymbolBackend` integrates vendored `ComponentRegistry` (272 DEXPI classes) when pydexpi is available.
- `DexpiBackend` uses vendored `ProteusXMLExporter` for enhanced Proteus XML 4.2 export (flow direction analysis, generic attributes, centerlines).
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

## Layout System
- LayoutBackend short-circuits when equipment already has positions.
- Spring (force-directed) layout as fallback when ELK unavailable.
- Import sets both `Placement.Base` AND `PositionX/Y` for round-trip fidelity.
- Export extracts from `Placement.Base` for Proteus XML CenterLines.

## Testing
- Tests avoid FreeCAD and GUI dependencies; run `pytest` from the repo root.
- Syntax validation: `python -c "import ast; ast.parse(open('file.py').read())"`

## Next steps
1. Implement bi-directional validation (invariant enforcement between DexpiJson and FreeCAD objects).
2. Add SVG symbol rendering in view providers using vendored SymbolRegistry.
3. Expand commands to support interactive port selection and snapping.
4. Create test suite with mock FreeCAD Document objects.
