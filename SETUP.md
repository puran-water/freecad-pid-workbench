# P&ID Workbench Installation Guide

This guide explains how to install the FreeCAD P&ID Workbench for editing DEXPI Process & Instrumentation Diagrams.

## Prerequisites

- **FreeCAD**: Version 0.21 or later (Python 3.10+)
- **Python packages**: `pydexpi`, `lxml`, `networkx` (installation instructions below)
- **Optional**: Node.js 18+ for ELK orthogonal layout (falls back to spring layout if unavailable)

## Finding Your FreeCAD User Directory

The workbench must be installed in your FreeCAD user directory. To find this path:

1. Open FreeCAD
2. Open **View → Panels → Python console**
3. Type: `FreeCAD.ConfigGet("UserAppData")`

**Default paths by operating system:**

| OS | User Directory |
|----|----------------|
| **Linux** | `~/.local/share/FreeCAD/Mod/` |
| **Windows** | `%APPDATA%\FreeCAD\Mod\` (typically `C:\Users\<username>\AppData\Roaming\FreeCAD\Mod\`) |
| **macOS** | `~/Library/Application Support/FreeCAD/Mod/` |

Create the `Mod` folder if it doesn't exist.

---

## Installation Methods

### Method 1: Git Clone (Recommended for Development)

This method keeps the workbench updated via `git pull`.

> **Note**: After cloning, use **Tools → Addon Manager** to activate the workbench. The Addon Manager reads `package.xml` and properly locates the workbench code in the `addon/PIDWorkbench/` subdirectory. FreeCAD's core discovery mechanism does not parse `package.xml` for manually cloned repos.

**Linux/macOS:**
```bash
# Navigate to FreeCAD Mod directory
cd ~/.local/share/FreeCAD/Mod/   # Linux
# cd ~/Library/Application\ Support/FreeCAD/Mod/  # macOS

# Clone the repository
git clone https://github.com/circleh2o/freecad-pid-workbench.git PIDWorkbench
```

**Windows (PowerShell):**
```powershell
# Navigate to FreeCAD Mod directory
cd "$env:APPDATA\FreeCAD\Mod"

# Clone the repository
git clone https://github.com/circleh2o/freecad-pid-workbench.git PIDWorkbench
```

**To update:**
```bash
cd ~/.local/share/FreeCAD/Mod/PIDWorkbench
git pull
```

### Method 2: Manual Installation (ZIP Download)

1. Download the latest release from [GitHub Releases](https://github.com/circleh2o/freecad-pid-workbench/releases)
2. Extract the ZIP file
3. Copy the contents of `addon/PIDWorkbench/` to your FreeCAD Mod directory:
   - Create folder: `<FreeCAD User Dir>/Mod/PIDWorkbench/`
   - Copy all files from `addon/PIDWorkbench/` into it
   - Copy the `vendor/` folder into `PIDWorkbench/`
4. Restart FreeCAD

**Final structure should be:**
```
<FreeCAD User Dir>/Mod/PIDWorkbench/
├── __init__.py
├── Init.py
├── InitGui.py
├── backend/
├── commands/
├── objects/
├── panels/
├── resources/
├── exceptions.py
└── vendor/
    ├── __init__.py
    ├── core/
    ├── exporters/
    └── models/
```

### Method 3: Addon Manager (Future)

Once the workbench is listed in the FreeCAD Addon repository:

1. Open FreeCAD
2. Go to **Tools → Addon Manager**
3. Search for "P&ID Workbench"
4. Click **Install**
5. Restart FreeCAD

---

## Installing Python Dependencies

The workbench requires these Python packages:
- `pydexpi>=0.2.0` - DEXPI model parsing and serialization
- `lxml>=4.9.0` - XML processing for Proteus XML export
- `networkx>=3.0` - Graph operations for topology and layout

### Linux (System Python)

If FreeCAD uses your system Python:
```bash
pip install pydexpi lxml networkx
```

### Linux AppImage

AppImages bundle their own Python. Install packages using FreeCAD's Python console:

```python
import subprocess
import os
import addonmanager_utilities as utils

# Get FreeCAD's Python and package directory
python_exe = utils.get_python_exe()
vendor_path = utils.get_pip_target_directory()

if not os.path.exists(vendor_path):
    os.makedirs(vendor_path)

# Install packages
for package in ["pydexpi", "lxml", "networkx"]:
    subprocess.run([
        python_exe, "-m", "pip", "install",
        "--disable-pip-version-check",
        "--target", vendor_path,
        package
    ], check=True)

print("Installation complete! Restart FreeCAD.")
```

### Windows

FreeCAD on Windows typically bundles Python. Open **Command Prompt as Administrator**:

```cmd
cd "C:\Program Files\FreeCAD 0.21\bin"
python.exe -m pip install pydexpi lxml networkx
```

Or use FreeCAD's Python console with the AppImage method above.

### macOS

For binary FreeCAD installations:
```bash
pip install --target="/Applications/FreeCAD.app/Contents/lib/python3.11/site-packages" pydexpi lxml networkx
```

Adjust the Python version (3.11) to match your FreeCAD installation.

---

## Verifying the Installation

1. **Start FreeCAD**

2. **Check the Workbench Selector**
   - Look for "P&ID" in the workbench dropdown menu (top toolbar)
   - If visible, click to activate it

3. **Verify in Python Console**
   ```python
   # Check workbench is loaded
   import FreeCADGui
   print("P&ID" in [wb.name() for wb in FreeCADGui.listWorkbenches().values()])

   # Check dependencies
   try:
       import pydexpi
       print(f"pydexpi: {pydexpi.__version__}")
   except ImportError:
       print("pydexpi: NOT INSTALLED")

   try:
       import lxml
       print(f"lxml: {lxml.__version__}")
   except ImportError:
       print("lxml: NOT INSTALLED")

   try:
       import networkx
       print(f"networkx: {networkx.__version__}")
   except ImportError:
       print("networkx: NOT INSTALLED")
   ```

4. **Test Import Command**
   - With the P&ID workbench active, go to **P&ID → Import DEXPI**
   - If the file dialog opens, the workbench is working

---

## Symbol Assets from dexpi-sfiles-mcp-server

The workbench requires symbol assets for full DEXPI class coverage (272+ equipment types). These assets come from the [`dexpi-sfiles-mcp-server`](https://github.com/puran-water/dexpi-sfiles-mcp-server) repository.

### For Development (Symlink)

If you have `dexpi-sfiles-mcp-server` cloned locally, create symlinks to share the assets:

**Linux/macOS:**
```bash
cd <FreeCAD User Dir>/Mod/PIDWorkbench/vendor/visualization/symbols/

# Create assets directory if needed
mkdir -p assets

# Symlink the catalog and symbol directories
ln -s /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/merged_catalog.json assets/
ln -s /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/catalog.json assets/
ln -s /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/NOAKADEXPI assets/
ln -s /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/DISCDEXPI assets/
```

**Windows (PowerShell as Admin):**
```powershell
cd "$env:APPDATA\FreeCAD\Mod\PIDWorkbench\vendor\visualization\symbols"

# Create assets directory if needed
New-Item -ItemType Directory -Force -Path assets

# Create symlinks (requires admin privileges)
New-Item -ItemType SymbolicLink -Path "assets\merged_catalog.json" -Target "C:\path\to\dexpi-sfiles-mcp-server\src\visualization\symbols\assets\merged_catalog.json"
New-Item -ItemType SymbolicLink -Path "assets\NOAKADEXPI" -Target "C:\path\to\dexpi-sfiles-mcp-server\src\visualization\symbols\assets\NOAKADEXPI"
New-Item -ItemType SymbolicLink -Path "assets\DISCDEXPI" -Target "C:\path\to\dexpi-sfiles-mcp-server\src\visualization\symbols\assets\DISCDEXPI"
```

### For Distribution (Copy)

For standalone installations, copy the asset files directly:

```bash
# Create assets directory
mkdir -p vendor/visualization/symbols/assets/

# Copy catalog files
cp /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/merged_catalog.json vendor/visualization/symbols/assets/
cp /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/catalog.json vendor/visualization/symbols/assets/

# Copy symbol directories
cp -r /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/NOAKADEXPI vendor/visualization/symbols/assets/
cp -r /path/to/dexpi-sfiles-mcp-server/src/visualization/symbols/assets/DISCDEXPI vendor/visualization/symbols/assets/
```

### Expected Directory Structure

After setup, the vendor assets should look like:
```
vendor/visualization/symbols/assets/
├── merged_catalog.json       # Full symbol metadata (858KB)
├── catalog.json              # Simplified catalog
├── NOAKADEXPI/               # SVG symbols organized by category
│   ├── Pumps/
│   ├── Valves/
│   ├── Tanks/
│   ├── Equipment/
│   └── ...
└── DISCDEXPI/                # Alternative symbol library
```

### Verifying Symbol Setup

In FreeCAD's Python console:
```python
from PIDWorkbench.backend.symbol_backend import SymbolBackend
backend = SymbolBackend()
print(f"Loaded {len(backend.registry)} symbols")
# Should show 272+ if assets are properly installed
```

---

## Optional: ELK Layout Service

For professional orthogonal pipe routing, install the ELK layout service:

```bash
cd <FreeCAD User Dir>/Mod/PIDWorkbench/layout_service/
npm install
```

The workbench automatically detects and uses ELK when available, falling back to NetworkX spring layout otherwise.

---

## Troubleshooting

### Workbench Not Appearing

1. **Check file structure**: Ensure `Init.py` and `InitGui.py` are directly in the `PIDWorkbench` folder
2. **Check Python errors**: Open **View → Panels → Report view** and look for import errors
3. **Verify path**: In Python console, run:
   ```python
   import sys
   print([p for p in sys.path if 'Mod' in p])
   ```

### Import Errors for pydexpi/lxml/networkx

1. **Check installation location**: Packages must be installed where FreeCAD's Python can find them
2. **AppImage users**: Use the in-console installation method above
3. **Check Python version**: FreeCAD 0.21+ requires Python 3.10+

### "No module named 'vendor'" Error

Ensure the `vendor/` folder is copied into your `PIDWorkbench/` installation directory alongside `Init.py`.

### XML Export Fails

- Ensure `lxml` is installed (required for Proteus XML 4.2 export)
- Check that `pydexpi` version is 0.2.0 or later

### Layout Looks Wrong

- Without ELK, the workbench uses spring (force-directed) layout
- For orthogonal routing, install Node.js and run `npm install` in the `layout_service/` folder

---

## Uninstalling

1. Close FreeCAD
2. Delete the `PIDWorkbench` folder from your FreeCAD Mod directory
3. Optionally remove Python packages:
   ```bash
   pip uninstall pydexpi lxml networkx
   ```

---

## Getting Help

- **Issues**: [GitHub Issues](https://github.com/circleh2o/freecad-pid-workbench/issues)
- **FreeCAD Forum**: Post in the Workbenches subforum with tag `[P&ID]`

---

## License

This workbench is licensed under AGPL-3.0-or-later. See [LICENSE](LICENSE) for details.
