"""Pytest configuration for PID workbench tests.

Sets up Python path to allow imports from addon and vendor directories.
"""
import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Add addon directory to path for PIDWorkbench imports
addon_path = project_root / "addon"
sys.path.insert(0, str(addon_path))

# Add vendor directory to path for vendor module imports
vendor_path = project_root / "vendor"
sys.path.insert(0, str(vendor_path))
