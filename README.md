# FreeCAD P&ID Workbench (Scaffolding)

This repository provides the scaffolding for a FreeCAD workbench that handles Process & Instrumentation Diagrams (P&ID) using DEXPI as the source of truth. The FreeCAD runtime is optional for development; core modules import cleanly for headless testing.

## Features (planned)
- Import/export of DEXPI JSON models via a `PIDProject` container object
- Scripted FreeCAD objects for projects, components, ports, and lines
- Symbol registry backend for mapping equipment to geometry
- Graph layout backend powered by `elkjs` (Node) with a Python fallback
- Commands and panels wired for FreeCAD GUI usage

## Installation
1. Clone or copy this repository into your FreeCAD `Mod` directory (or add the repo root to `PYTHONPATH` during development).
2. Ensure dependencies:
   - Python: optional `pydexpi` for schema validation
   - Node.js: optional `npm install` inside `layout_service` to enable `elkjs`
3. Launch FreeCAD and enable the **P&ID** workbench. The GUI entry point is `addon/PIDWorkbench/InitGui.py`.

## Development
- Run tests with `pytest` from the repo root. Tests are GUI-free and only exercise the Python backends.
- The scripted object proxies live under `addon/PIDWorkbench/objects/` and follow the standard `FeaturePython` pattern.
- Backends for DEXPI I/O, symbol lookup, and layout live under `addon/PIDWorkbench/backend/`.

## Usage (high level)
- Use the **Import DEXPI** command to load a DEXPI JSON file. The contents are stored in the `DexpiJson` property of the created `PIDProject` object.
- Insert components through **Add Component** (choosing from the symbol registry) and connect ports with **Connect Ports**.
- Export the active project back to DEXPI via **Export DEXPI**.

## Layout Service
The `layout_service` directory contains a Node.js worker that wraps `elkjs` for automated layout. The Python backend automatically falls back to a simple grid layout if Node or `elkjs` is missing.

## Licensing
This project is licensed under the GNU Affero General Public License v3.0. See `LICENSE` for the full text.
