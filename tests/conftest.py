"""Pytest configuration for PID workbench tests.

Sets up Python path to allow imports from workbench and vendor directories.
"""
import sys
from pathlib import Path

# Add project root to path for imports
# Project root now contains PIDWorkbench/ and vendor/ as siblings
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
