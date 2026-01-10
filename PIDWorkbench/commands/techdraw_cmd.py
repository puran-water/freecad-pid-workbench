"""Command for exporting P&ID to TechDraw engineering drawing.

TechDraw is FreeCAD's technical drawing module that produces vector-quality
PDF/SVG output suitable for engineering deliverables.

WORKFLOW:
1. Create TechDraw::DrawPage with P&ID template
2. For each PIDComponent: Create TechDraw::DrawViewSymbol with raw SVG
3. For each PIDLine: Create TechDraw::DrawViewDraft or annotate polyline
4. Export to PDF/SVG

NOTE: TechDraw is OUTPUT-ONLY, not for live editing. Use Coin3D ViewProviders
for interactive editing in the 3D view.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import freecad_available, gui_available, get_icon_path

_logger = logging.getLogger(__name__)


class TechDrawExporter:
    """Export P&ID projects to TechDraw engineering drawings.

    Creates vector-quality PDF/SVG output using FreeCAD's TechDraw module
    with embedded SVG symbols from the P&ID symbol library.
    """

    # Default template (will use built-in if not found)
    DEFAULT_TEMPLATE = "A3_Landscape_ISO7200_Pep.svg"

    # Scale for P&ID drawing (1:1 in drawing units = mm)
    DEFAULT_SCALE = 1.0

    def __init__(self) -> None:
        """Initialize TechDraw exporter."""
        self._svg_renderer = None
        self._symbol_backend = None

    @property
    def svg_renderer(self):
        """Lazy-load SVGRenderer."""
        if self._svg_renderer is None:
            try:
                from ..backend.svg_renderer import SVGRenderer
                self._svg_renderer = SVGRenderer()
            except ImportError:
                _logger.warning("SVGRenderer not available")
        return self._svg_renderer

    @property
    def symbol_backend(self):
        """Lazy-load SymbolBackend."""
        if self._symbol_backend is None:
            try:
                from ..backend.symbol_backend import SymbolBackend
                self._symbol_backend = SymbolBackend()
            except ImportError:
                _logger.warning("SymbolBackend not available")
        return self._symbol_backend

    def export_to_techdraw(
        self,
        project: Any,
        output_path: Optional[str | Path] = None,
        template: Optional[str] = None,
        scale: float = 1.0,
        title: Optional[str] = None,
        drawing_number: Optional[str] = None,
        sheet_name: str = "PID_Sheet",
    ) -> Tuple[Any, Optional[Path]]:
        """Export PIDProject to TechDraw page.

        Args:
            project: FreeCAD PIDProject object
            output_path: Optional path to export PDF/SVG (None = just create page)
            template: TechDraw template path (uses default if None)
            scale: Drawing scale (default 1.0)
            title: Title block title
            drawing_number: Title block drawing number
            sheet_name: Name for the TechDraw page object

        Returns:
            Tuple of (TechDraw page object, exported file Path or None)

        Raises:
            ImportError: If TechDraw module not available
            ValueError: If project invalid
        """
        if not freecad_available():
            raise ImportError("FreeCAD not available")

        import FreeCAD as App

        doc = project.Document
        if not doc:
            raise ValueError("Project has no associated document")

        # Create TechDraw page
        page = self._create_page(doc, sheet_name, template)

        # Add components as DrawViewSymbol
        self._add_components(project, page, scale)

        # Add lines as annotations
        self._add_lines(project, page, scale)

        # Update title block
        if title or drawing_number:
            self._update_title_block(page, title, drawing_number)

        # Recompute
        doc.recompute()

        # Export if path provided
        exported_path = None
        if output_path:
            output_path = Path(output_path)
            exported_path = self._export_page(page, output_path)

        return page, exported_path

    def _create_page(
        self,
        doc: Any,
        page_name: str,
        template: Optional[str] = None,
    ) -> Any:
        """Create TechDraw DrawPage with template.

        Args:
            doc: FreeCAD document
            page_name: Name for the page object
            template: Template path (uses default if None)

        Returns:
            TechDraw::DrawPage object
        """
        import FreeCAD as App

        # Create page
        page = doc.addObject("TechDraw::DrawPage", page_name)

        # Set template
        template_path = self._find_template(template)
        if template_path:
            page.Template = doc.addObject("TechDraw::DrawSVGTemplate", f"{page_name}_Template")
            page.Template.Template = str(template_path)
            _logger.info("Using TechDraw template: %s", template_path)
        else:
            _logger.warning("No TechDraw template found, using default")

        return page

    def _find_template(self, template: Optional[str]) -> Optional[Path]:
        """Find TechDraw template file.

        Args:
            template: Template name or path

        Returns:
            Path to template file or None
        """
        if template:
            template_path = Path(template)
            if template_path.exists():
                return template_path

        # Search FreeCAD's template directories
        import FreeCAD as App
        template_dirs = [
            Path(App.getResourceDir()) / "Mod" / "TechDraw" / "Templates",
            Path.home() / ".FreeCAD" / "Templates",
        ]

        # Also check our workbench templates
        workbench_templates = Path(__file__).parent.parent / "resources" / "templates"
        if workbench_templates.exists():
            template_dirs.insert(0, workbench_templates)

        search_names = [
            template or self.DEFAULT_TEMPLATE,
            "A3_Landscape_ISO7200_Pep.svg",
            "A4_Landscape_ISO7200_Pep.svg",
        ]

        for template_dir in template_dirs:
            if not template_dir.exists():
                continue
            for name in search_names:
                path = template_dir / name
                if path.exists():
                    return path

        return None

    def _add_components(self, project: Any, page: Any, scale: float) -> None:
        """Add PIDComponent objects to TechDraw page as symbols.

        Args:
            project: PIDProject object
            page: TechDraw::DrawPage object
            scale: Drawing scale
        """
        import FreeCAD as App

        doc = project.Document
        components = getattr(project, "Components", []) or []

        for comp in components:
            # Get component info
            tag = getattr(comp, "TagName", comp.Label)
            dexpi_class = getattr(comp, "DexpiClass", None)

            # Get position
            x, y = 0.0, 0.0
            if hasattr(comp, "Placement") and comp.Placement:
                x = comp.Placement.Base.x * scale
                y = comp.Placement.Base.y * scale
            elif hasattr(comp, "PositionX"):
                x = getattr(comp, "PositionX", 0) * scale
                y = getattr(comp, "PositionY", 0) * scale

            # Get SVG content for symbol
            svg_content = self._get_svg_for_component(dexpi_class)

            if svg_content:
                # Create DrawViewSymbol
                symbol = doc.addObject("TechDraw::DrawViewSymbol", f"Symbol_{tag}")
                symbol.Symbol = svg_content
                symbol.X = x
                symbol.Y = y
                page.addView(symbol)
                _logger.debug("Added TechDraw symbol for %s at (%s, %s)", tag, x, y)
            else:
                # Fallback: create a simple annotation
                self._add_placeholder(doc, page, tag, x, y)

    def _get_svg_for_component(self, dexpi_class: Optional[str]) -> Optional[str]:
        """Get SVG content for a component's DEXPI class.

        Args:
            dexpi_class: DEXPI equipment class name

        Returns:
            SVG content string or None
        """
        if not dexpi_class:
            return None

        if not self.symbol_backend or not self.svg_renderer:
            return None

        try:
            # Get symbol info
            symbol = self.symbol_backend.get_symbol_for_class(dexpi_class, strict=False)
            if not symbol or symbol.get("_placeholder"):
                return None

            symbol_id = symbol.get("id")
            if not symbol_id:
                return None

            # Get raw SVG content
            svg_content = self.svg_renderer.get_svg_content(symbol_id)
            return svg_content

        except Exception as exc:
            _logger.warning("Failed to get SVG for %s: %s", dexpi_class, exc)
            return None

    def _add_placeholder(
        self,
        doc: Any,
        page: Any,
        tag: str,
        x: float,
        y: float,
    ) -> None:
        """Add a placeholder annotation for components without symbols.

        Args:
            doc: FreeCAD document
            page: TechDraw page
            tag: Component tag name
            x, y: Position
        """
        # Create a simple annotation with the tag name
        try:
            anno = doc.addObject("TechDraw::DrawViewAnnotation", f"Placeholder_{tag}")
            anno.Text = [tag]
            anno.X = x
            anno.Y = y
            anno.Scale = 1.0
            page.addView(anno)
            _logger.debug("Added placeholder annotation for %s", tag)
        except Exception as exc:
            _logger.warning("Failed to add placeholder for %s: %s", tag, exc)

    def _add_lines(self, project: Any, page: Any, scale: float) -> None:
        """Add PIDLine objects to TechDraw page.

        Args:
            project: PIDProject object
            page: TechDraw::DrawPage object
            scale: Drawing scale
        """
        import FreeCAD as App

        doc = project.Document
        lines = getattr(project, "Lines", []) or []

        for line in lines:
            tag = getattr(line, "TagName", line.Label)
            waypoints = getattr(line, "Waypoints", []) or []

            if len(waypoints) < 2:
                continue

            # Convert waypoints to scaled coordinates
            points = []
            for wp in waypoints:
                if hasattr(wp, "x"):
                    points.append((wp.x * scale, wp.y * scale))
                elif isinstance(wp, (list, tuple)) and len(wp) >= 2:
                    points.append((wp[0] * scale, wp[1] * scale))
                elif isinstance(wp, dict):
                    points.append((wp.get("x", 0) * scale, wp.get("y", 0) * scale))

            if len(points) < 2:
                continue

            # Create polyline annotation
            # Note: TechDraw doesn't have a direct polyline view, so we use
            # leader lines or cosmetic edges
            try:
                # Use first and last point for a simple line annotation
                # For more complex paths, would need TechDraw::DrawViewMulti
                anno = doc.addObject("TechDraw::DrawViewAnnotation", f"Line_{tag}")
                anno.Text = [tag]
                # Position at midpoint
                mid_x = (points[0][0] + points[-1][0]) / 2
                mid_y = (points[0][1] + points[-1][1]) / 2
                anno.X = mid_x
                anno.Y = mid_y
                anno.Scale = 0.5  # Smaller text for line labels
                page.addView(anno)
            except Exception as exc:
                _logger.warning("Failed to add line %s: %s", tag, exc)

    def _update_title_block(
        self,
        page: Any,
        title: Optional[str],
        drawing_number: Optional[str],
    ) -> None:
        """Update TechDraw title block fields.

        Args:
            page: TechDraw page
            title: Drawing title
            drawing_number: Drawing number
        """
        template = getattr(page, "Template", None)
        if not template:
            return

        try:
            # TechDraw templates use editable text fields
            if title and hasattr(template, "setEditableText"):
                # Common field names in ISO templates
                template.setEditableText("TITLE", title)

            if drawing_number and hasattr(template, "setEditableText"):
                template.setEditableText("DRAWING_NUMBER", drawing_number)

        except Exception as exc:
            _logger.warning("Failed to update title block: %s", exc)

    def _export_page(self, page: Any, output_path: Path) -> Path:
        """Export TechDraw page to PDF or SVG.

        Args:
            page: TechDraw page
            output_path: Output file path

        Returns:
            Path to exported file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        suffix = output_path.suffix.lower()

        try:
            if suffix == ".pdf":
                page.exportPdf(str(output_path))
            elif suffix == ".svg":
                page.exportSvg(str(output_path))
            else:
                # Default to PDF
                output_path = output_path.with_suffix(".pdf")
                page.exportPdf(str(output_path))

            _logger.info("Exported TechDraw to %s", output_path)
            return output_path

        except Exception as exc:
            _logger.error("Failed to export TechDraw: %s", exc)
            raise


class PIDTechDrawCommand:
    """FreeCAD command: Export to TechDraw"""

    def GetResources(self):  # pragma: no cover - FreeCAD runtime hook
        return {
            "MenuText": "Export to TechDraw...",
            "ToolTip": "Create a TechDraw engineering drawing from the P&ID",
            "Pixmap": get_icon_path("PIDTechDraw.svg"),
        }

    def IsActive(self):  # pragma: no cover - FreeCAD runtime hook
        if not freecad_available():
            return False
        import FreeCAD as App

        doc = App.ActiveDocument
        if not doc:
            return False
        # Check for PIDProject with components
        for obj in doc.Objects:
            if hasattr(obj, "DexpiJson") and hasattr(obj, "Components"):
                return True
        return False

    def Activated(self):  # pragma: no cover - FreeCAD runtime hook
        if not (freecad_available() and gui_available()):
            return

        import FreeCAD as App
        from PySide import QtGui

        doc = App.ActiveDocument
        if not doc:
            return

        # Find PIDProject
        project = next(
            (o for o in doc.Objects if hasattr(o, "DexpiJson") and hasattr(o, "Components")),
            None,
        )
        if not project:
            QtGui.QMessageBox.warning(
                None,
                "PIDWorkbench",
                "No PIDProject found in the active document.\n\n"
                "Create or import a P&ID project first.",
            )
            return

        # Ask for export options
        dialog = TechDrawExportDialog(project)
        if dialog.exec_() != QtGui.QDialog.Accepted:
            return

        # Get options
        output_path = dialog.output_path
        title = dialog.title
        drawing_number = dialog.drawing_number

        # Export
        try:
            exporter = TechDrawExporter()
            page, exported = exporter.export_to_techdraw(
                project,
                output_path=output_path,
                title=title,
                drawing_number=drawing_number,
            )

            if exported:
                QtGui.QMessageBox.information(
                    None,
                    "Export Complete",
                    f"Successfully exported TechDraw to:\n{exported}",
                )
            else:
                QtGui.QMessageBox.information(
                    None,
                    "TechDraw Created",
                    f"Created TechDraw page: {page.Label}\n\n"
                    "Use File > Export to save as PDF/SVG.",
                )

        except Exception as e:
            _logger.exception("TechDraw export error")
            QtGui.QMessageBox.critical(
                None,
                "Export Failed",
                f"TechDraw export failed:\n\n{type(e).__name__}: {e}",
            )


class TechDrawExportDialog:
    """Dialog for TechDraw export options."""

    def __init__(self, project: Any):
        """Initialize dialog.

        Args:
            project: PIDProject object
        """
        from PySide import QtGui, QtCore

        self.project = project
        self.output_path: Optional[str] = None
        self.title: str = ""
        self.drawing_number: str = ""

        # Build dialog
        self.dialog = QtGui.QDialog()
        self.dialog.setWindowTitle("Export to TechDraw")
        self.dialog.setMinimumWidth(400)

        layout = QtGui.QVBoxLayout(self.dialog)

        # Title
        title_layout = QtGui.QHBoxLayout()
        title_layout.addWidget(QtGui.QLabel("Title:"))
        self.title_edit = QtGui.QLineEdit()
        self.title_edit.setText(getattr(project, "ProjectName", "P&ID"))
        title_layout.addWidget(self.title_edit)
        layout.addLayout(title_layout)

        # Drawing number
        number_layout = QtGui.QHBoxLayout()
        number_layout.addWidget(QtGui.QLabel("Drawing #:"))
        self.number_edit = QtGui.QLineEdit()
        self.number_edit.setText(getattr(project, "DrawingNumber", ""))
        number_layout.addWidget(self.number_edit)
        layout.addLayout(number_layout)

        # Output path
        path_layout = QtGui.QHBoxLayout()
        path_layout.addWidget(QtGui.QLabel("Output:"))
        self.path_edit = QtGui.QLineEdit()
        self.path_edit.setPlaceholderText("(Optional) Leave blank to create page only")
        path_layout.addWidget(self.path_edit)
        browse_btn = QtGui.QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_output)
        path_layout.addWidget(browse_btn)
        layout.addLayout(path_layout)

        # Buttons
        button_layout = QtGui.QHBoxLayout()
        cancel_btn = QtGui.QPushButton("Cancel")
        cancel_btn.clicked.connect(self.dialog.reject)
        button_layout.addWidget(cancel_btn)
        ok_btn = QtGui.QPushButton("Export")
        ok_btn.clicked.connect(self._accept)
        ok_btn.setDefault(True)
        button_layout.addWidget(ok_btn)
        layout.addLayout(button_layout)

    def _browse_output(self):
        """Open file browser for output path."""
        from PySide import QtGui

        filename, _ = QtGui.QFileDialog.getSaveFileName(
            self.dialog,
            "Export TechDraw",
            "pid_drawing.pdf",
            "PDF (*.pdf);;SVG (*.svg);;All files (*)",
        )
        if filename:
            self.path_edit.setText(filename)

    def _accept(self):
        """Accept dialog and capture values."""
        self.title = self.title_edit.text()
        self.drawing_number = self.number_edit.text()
        self.output_path = self.path_edit.text() or None
        self.dialog.accept()

    def exec_(self) -> int:
        """Show dialog and return result."""
        return self.dialog.exec_()
