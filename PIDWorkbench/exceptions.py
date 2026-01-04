"""Exception classes for PIDWorkbench.

FAIL LOUDLY PHILOSOPHY:
When a critical dependency is missing or a required operation cannot be performed,
we raise clear, descriptive exceptions rather than silently returning None or
falling back to degraded behavior. This helps users understand exactly what's
wrong and how to fix it.

Exception Hierarchy:
- PIDWorkbenchError (base)
  - MissingDependencyError: Required package not installed
  - FreeCADNotAvailableError: FreeCAD runtime not present
  - DexpiLoadError: Failed to load/parse DEXPI model
  - LayoutComputationError: Layout engine failed
  - SymbolNotFoundError: Symbol registry lookup failed
  - ExportError: Export operation failed
  - ValidationError: Model validation failed
"""
from __future__ import annotations

from typing import Optional, Sequence


class PIDWorkbenchError(Exception):
    """Base exception for all PIDWorkbench errors.

    All exceptions include:
    - A clear description of what went wrong
    - Suggestions for how to fix it (when applicable)
    """

    def __init__(self, message: str, suggestion: Optional[str] = None) -> None:
        self.suggestion = suggestion
        if suggestion:
            full_message = f"{message}\n\nSuggestion: {suggestion}"
        else:
            full_message = message
        super().__init__(full_message)


class MissingDependencyError(PIDWorkbenchError):
    """Raised when a required Python package is not installed.

    Examples:
        >>> raise MissingDependencyError("pydexpi", "pip install pydexpi")
        MissingDependencyError: Required dependency 'pydexpi' is not installed.
        Suggestion: Install it with: pip install pydexpi
    """

    def __init__(
        self,
        package_name: str,
        install_command: Optional[str] = None,
        required_for: Optional[str] = None,
    ) -> None:
        self.package_name = package_name
        self.install_command = install_command or f"pip install {package_name}"
        self.required_for = required_for

        message = f"Required dependency '{package_name}' is not installed."
        if required_for:
            message += f"\nThis package is required for: {required_for}"

        suggestion = f"Install it with: {self.install_command}"
        super().__init__(message, suggestion)


class FreeCADNotAvailableError(PIDWorkbenchError):
    """Raised when FreeCAD is required but not available.

    This typically means the code is running outside of FreeCAD's Python
    environment (e.g., in a standalone test or script).
    """

    def __init__(self, operation: str) -> None:
        self.operation = operation
        message = f"FreeCAD is required for: {operation}"
        suggestion = (
            "Run this code within FreeCAD's Python environment, "
            "or install FreeCAD and ensure it's on your PYTHONPATH."
        )
        super().__init__(message, suggestion)


class DexpiLoadError(PIDWorkbenchError):
    """Raised when a DEXPI model cannot be loaded or parsed.

    Includes details about what went wrong during loading.
    """

    def __init__(
        self,
        message: str,
        file_path: Optional[str] = None,
        original_error: Optional[Exception] = None,
    ) -> None:
        self.file_path = file_path
        self.original_error = original_error

        full_message = message
        if file_path:
            full_message = f"{message}\nFile: {file_path}"
        if original_error:
            full_message += f"\nOriginal error: {type(original_error).__name__}: {original_error}"

        suggestion = None
        if "xml" in message.lower():
            suggestion = "Ensure the file is valid Proteus XML 4.2 format."
        elif "json" in message.lower():
            suggestion = "Ensure the file is valid DEXPI JSON format."

        super().__init__(full_message, suggestion)


class LayoutComputationError(PIDWorkbenchError):
    """Raised when layout computation fails.

    This can happen when:
    - ELK Node.js worker is not available
    - Graph structure is invalid for layout
    - Layout algorithm encounters an error
    """

    def __init__(
        self,
        message: str,
        algorithm: Optional[str] = None,
        original_error: Optional[Exception] = None,
    ) -> None:
        self.algorithm = algorithm
        self.original_error = original_error

        full_message = message
        if algorithm:
            full_message = f"Layout computation failed (algorithm: {algorithm}): {message}"
        if original_error:
            full_message += f"\nOriginal error: {type(original_error).__name__}: {original_error}"

        suggestion = None
        if "elk" in message.lower() or "node" in message.lower():
            suggestion = (
                "ELK layout requires Node.js. Install it with:\n"
                "  1. Install Node.js: https://nodejs.org/\n"
                "  2. cd layout_service && npm install"
            )

        super().__init__(full_message, suggestion)


class SymbolNotFoundError(PIDWorkbenchError):
    """Raised when a symbol cannot be found in the registry.

    Unlike silent fallbacks, this alerts the user that a symbol is missing
    so they can add it to the registry or fix a typo.
    """

    def __init__(
        self,
        symbol_id: str,
        available_symbols: Optional[Sequence[str]] = None,
    ) -> None:
        self.symbol_id = symbol_id
        self.available_symbols = available_symbols

        message = f"Symbol '{symbol_id}' not found in registry."
        suggestion = None

        if available_symbols:
            # Find similar symbols for suggestion
            similar = [s for s in available_symbols if symbol_id.lower() in s.lower()]
            if similar:
                suggestion = f"Did you mean one of: {', '.join(similar[:5])}"
            else:
                suggestion = f"Available symbols include: {', '.join(list(available_symbols)[:10])}"

        super().__init__(message, suggestion)


class ExportError(PIDWorkbenchError):
    """Raised when export to a format fails.

    Includes details about the export target and what went wrong.
    """

    def __init__(
        self,
        message: str,
        export_format: Optional[str] = None,
        file_path: Optional[str] = None,
        original_error: Optional[Exception] = None,
    ) -> None:
        self.export_format = export_format
        self.file_path = file_path
        self.original_error = original_error

        full_message = message
        if export_format:
            full_message = f"Export to {export_format} failed: {message}"
        if file_path:
            full_message += f"\nTarget file: {file_path}"
        if original_error:
            full_message += f"\nOriginal error: {type(original_error).__name__}: {original_error}"

        super().__init__(full_message)


class ValidationError(PIDWorkbenchError):
    """Raised when model validation fails.

    Includes details about what validation rules were violated.
    """

    def __init__(
        self,
        message: str,
        violations: Optional[Sequence[str]] = None,
    ) -> None:
        self.violations = violations or []

        full_message = message
        if violations:
            full_message += "\n\nViolations:\n" + "\n".join(f"  - {v}" for v in violations)

        super().__init__(full_message)


# Convenience function for checking dependencies
def require_dependency(
    module_name: str,
    install_command: Optional[str] = None,
    required_for: Optional[str] = None,
):
    """Import a module or raise MissingDependencyError with helpful message.

    Usage:
        pydexpi = require_dependency("pydexpi", required_for="DEXPI XML import")

    Raises:
        MissingDependencyError: If the module cannot be imported
    """
    try:
        return __import__(module_name)
    except ImportError as e:
        raise MissingDependencyError(
            module_name,
            install_command=install_command,
            required_for=required_for,
        ) from e


def require_freecad(operation: str):
    """Check that FreeCAD is available or raise FreeCADNotAvailableError.

    Usage:
        require_freecad("creating PIDProject objects")
        import FreeCAD as App  # Now safe

    Raises:
        FreeCADNotAvailableError: If FreeCAD cannot be imported
    """
    try:
        import FreeCAD  # noqa: F401
    except ImportError as e:
        raise FreeCADNotAvailableError(operation) from e
