"""SVG Symbol Renderer - Convert SVG symbols to Coin3D geometry.

This module extracts geometry from SVG files and converts it to Coin3D-compatible
coordinate arrays for 2D rendering in FreeCAD view providers.

Key responsibilities:
- Load SVG from merged_catalog.json file_path
- Parse SVG paths using xml.etree
- Convert paths to Coin3D SoCoordinate3 + SoLineSet data
- Cache parsed geometry per symbol ID
- Provide raw SVG content for TechDraw export

The geometry extraction focuses on:
1. Path elements (<path d="...">) - most complex shapes
2. Line elements (<line x1, y1, x2, y2>)
3. Polyline elements (<polyline points="...">)
4. Circle elements (<circle cx, cy, r>)
5. Rect elements (<rect x, y, width, height>)
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_logger = logging.getLogger(__name__)

# SVG namespace
SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


@dataclass
class Point:
    """2D point."""
    x: float
    y: float


@dataclass
class CoinGeometry:
    """Coin3D-compatible geometry data.

    Contains coordinate arrays and line indices for rendering
    SVG symbols as 2D line sets in Coin3D scene graph.
    """
    # Flat list of (x, y, z) coordinates for SoCoordinate3
    # Z is always 0 for 2D symbols
    coordinates: List[Tuple[float, float, float]] = field(default_factory=list)

    # Line segment indices for SoLineSet numVertices
    # Each entry is the number of vertices in a polyline
    # -1 terminates each polyline (Coin convention)
    line_counts: List[int] = field(default_factory=list)

    # Bounding box for centering
    min_x: float = 0.0
    max_x: float = 0.0
    min_y: float = 0.0
    max_y: float = 0.0

    # Original SVG viewBox for scaling
    viewbox: Tuple[float, float, float, float] = (0, 0, 100, 100)

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y

    @property
    def center(self) -> Tuple[float, float]:
        return ((self.min_x + self.max_x) / 2, (self.min_y + self.max_y) / 2)


@dataclass
class SVGData:
    """Parsed SVG data container."""
    symbol_id: str
    file_path: str
    raw_content: str
    geometry: CoinGeometry
    # Port positions from merged_catalog
    ports: List[Dict[str, Any]] = field(default_factory=list)


class SVGPathParser:
    """Parse SVG path 'd' attribute into line segments.

    Supports a subset of SVG path commands:
    - M/m: moveto
    - L/l: lineto
    - H/h: horizontal lineto
    - V/v: vertical lineto
    - Z/z: closepath
    - C/c: curveto (approximated as line)
    - Q/q: quadratic curveto (approximated as line)
    - A/a: arc (approximated as line)
    """

    # Command regex - matches command letter + coordinate data
    CMD_RE = re.compile(r'([MmLlHhVvZzCcQqSsTtAa])([^MmLlHhVvZzCcQqSsTtAa]*)')
    # Number regex for extracting coordinates
    NUM_RE = re.compile(r'-?[\d.]+(?:e-?\d+)?')

    def __init__(self):
        self.current_x = 0.0
        self.current_y = 0.0
        self.start_x = 0.0
        self.start_y = 0.0
        self.points: List[Point] = []
        self.polylines: List[List[Point]] = []

    def parse(self, d: str) -> List[List[Point]]:
        """Parse SVG path data string into polylines.

        Args:
            d: SVG path 'd' attribute value

        Returns:
            List of polylines, each polyline is a list of Points
        """
        self.points = []
        self.polylines = []
        self.current_x = 0.0
        self.current_y = 0.0

        for match in self.CMD_RE.finditer(d):
            cmd = match.group(1)
            args_str = match.group(2).strip()
            args = [float(n) for n in self.NUM_RE.findall(args_str)]

            self._process_command(cmd, args)

        # Add final polyline if any points remain
        if self.points:
            self.polylines.append(self.points)

        return self.polylines

    def _process_command(self, cmd: str, args: List[float]):
        """Process a single path command."""
        is_relative = cmd.islower()
        cmd_upper = cmd.upper()

        if cmd_upper == 'M':
            # Moveto - start new polyline
            if self.points:
                self.polylines.append(self.points)
                self.points = []

            # First pair is moveto, rest are implicit lineto
            i = 0
            while i < len(args) - 1:
                x, y = args[i], args[i + 1]
                if is_relative:
                    x += self.current_x
                    y += self.current_y

                if i == 0:
                    self.start_x = x
                    self.start_y = y

                self.current_x = x
                self.current_y = y
                self.points.append(Point(x, y))
                i += 2

        elif cmd_upper == 'L':
            # Lineto
            i = 0
            while i < len(args) - 1:
                x, y = args[i], args[i + 1]
                if is_relative:
                    x += self.current_x
                    y += self.current_y
                self.current_x = x
                self.current_y = y
                self.points.append(Point(x, y))
                i += 2

        elif cmd_upper == 'H':
            # Horizontal lineto
            for val in args:
                x = val
                if is_relative:
                    x += self.current_x
                self.current_x = x
                self.points.append(Point(self.current_x, self.current_y))

        elif cmd_upper == 'V':
            # Vertical lineto
            for val in args:
                y = val
                if is_relative:
                    y += self.current_y
                self.current_y = y
                self.points.append(Point(self.current_x, self.current_y))

        elif cmd_upper == 'Z':
            # Closepath - line back to start
            if self.points:
                self.points.append(Point(self.start_x, self.start_y))
                self.current_x = self.start_x
                self.current_y = self.start_y

        elif cmd_upper in ('C', 'S'):
            # Cubic bezier - approximate with endpoint
            # C: x1 y1 x2 y2 x y (control1, control2, endpoint)
            # S: x2 y2 x y (smooth continuation)
            step = 6 if cmd_upper == 'C' else 4
            i = 0
            while i + step - 1 < len(args):
                # Just take the endpoint
                x = args[i + step - 2]
                y = args[i + step - 1]
                if is_relative:
                    x += self.current_x
                    y += self.current_y
                self.current_x = x
                self.current_y = y
                self.points.append(Point(x, y))
                i += step

        elif cmd_upper in ('Q', 'T'):
            # Quadratic bezier - approximate with endpoint
            # Q: x1 y1 x y (control, endpoint)
            # T: x y (smooth continuation)
            step = 4 if cmd_upper == 'Q' else 2
            i = 0
            while i + step - 1 < len(args):
                x = args[i + step - 2]
                y = args[i + step - 1]
                if is_relative:
                    x += self.current_x
                    y += self.current_y
                self.current_x = x
                self.current_y = y
                self.points.append(Point(x, y))
                i += step

        elif cmd_upper == 'A':
            # Arc - just use endpoint
            # A: rx ry x-axis-rotation large-arc-flag sweep-flag x y
            i = 0
            while i + 6 < len(args):
                x = args[i + 5]
                y = args[i + 6]
                if is_relative:
                    x += self.current_x
                    y += self.current_y
                self.current_x = x
                self.current_y = y
                self.points.append(Point(x, y))
                i += 7


class SVGRenderer:
    """Render SVG symbols to Coin3D geometry.

    This class loads SVG files from the symbol library, parses their geometry,
    and provides Coin3D-compatible coordinate arrays for 2D rendering.

    Usage:
        renderer = SVGRenderer()

        # Get Coin3D geometry for a symbol
        coin_geom = renderer.get_coin_geometry("PP001A")
        # Use coin_geom.coordinates with SoCoordinate3
        # Use coin_geom.line_counts with SoLineSet

        # Get raw SVG for TechDraw
        svg_content = renderer.get_svg_content("PP001A")
    """

    def __init__(self, assets_dir: Optional[Path] = None):
        """Initialize SVG renderer.

        Args:
            assets_dir: Path to symbol assets directory. If None, auto-detected.
        """
        self._assets_dir = assets_dir
        self._cache: Dict[str, SVGData] = {}
        self._path_parser = SVGPathParser()

        # Load SymbolRegistry for file path resolution
        self._symbol_registry = None
        try:
            from .symbol_backend import get_symbol_registry
            self._symbol_registry = get_symbol_registry()
            if self._symbol_registry:
                self._assets_dir = self._symbol_registry.assets_dir
        except ImportError:
            pass

    def load_symbol(self, symbol_id: str) -> Optional[SVGData]:
        """Load and parse an SVG symbol.

        Args:
            symbol_id: Symbol ID (e.g., 'PP001A', 'PP001A_Detail')

        Returns:
            SVGData with parsed geometry, or None if not found
        """
        # Check cache
        if symbol_id in self._cache:
            return self._cache[symbol_id]

        # Get file path
        svg_path = self._get_svg_path(symbol_id)
        if not svg_path or not svg_path.exists():
            _logger.warning("SVG file not found for symbol '%s'", symbol_id)
            return None

        try:
            # Read raw content
            raw_content = svg_path.read_text(encoding='utf-8')

            # Parse geometry
            geometry = self._parse_svg(raw_content)

            # Get ports from registry
            ports = []
            if self._symbol_registry:
                info = self._symbol_registry._symbols.get(symbol_id)
                if info and info.ports:
                    ports = [
                        {"id": p.id, "x": p.x, "y": p.y, "type": p.type}
                        for p in info.ports
                    ]

            svg_data = SVGData(
                symbol_id=symbol_id,
                file_path=str(svg_path),
                raw_content=raw_content,
                geometry=geometry,
                ports=ports,
            )

            self._cache[symbol_id] = svg_data
            return svg_data

        except Exception as exc:
            _logger.error("Failed to load SVG for '%s': %s", symbol_id, exc)
            return None

    def get_coin_geometry(self, symbol_id: str) -> Optional[CoinGeometry]:
        """Get Coin3D-compatible geometry for a symbol.

        Args:
            symbol_id: Symbol ID

        Returns:
            CoinGeometry with coordinates and line counts
        """
        svg_data = self.load_symbol(symbol_id)
        return svg_data.geometry if svg_data else None

    def get_svg_content(self, symbol_id: str) -> Optional[str]:
        """Get raw SVG content for TechDraw export.

        Args:
            symbol_id: Symbol ID

        Returns:
            Raw SVG XML content string
        """
        svg_data = self.load_symbol(symbol_id)
        return svg_data.raw_content if svg_data else None

    def get_connection_points(self, symbol_id: str) -> List[Dict[str, Any]]:
        """Get port/connection points for a symbol.

        Args:
            symbol_id: Symbol ID

        Returns:
            List of port dictionaries with id, x, y, type
        """
        svg_data = self.load_symbol(symbol_id)
        return svg_data.ports if svg_data else []

    def _get_svg_path(self, symbol_id: str) -> Optional[Path]:
        """Resolve symbol ID to SVG file path."""
        if self._symbol_registry:
            path = self._symbol_registry.get_symbol_path(symbol_id)
            if path:
                return path

        # Fallback: search common locations
        if self._assets_dir:
            for subdir in ["DISCDEXPI/Detail", "DISCDEXPI/Simple", "NOAKADEXPI"]:
                candidates = [
                    self._assets_dir / subdir / f"{symbol_id}.svg",
                    self._assets_dir / subdir / f"{symbol_id}_Detail.svg",
                    self._assets_dir / subdir / f"{symbol_id}_Simple.svg",
                ]
                for candidate in candidates:
                    if candidate.exists():
                        return candidate

        return None

    def _parse_svg(self, content: str) -> CoinGeometry:
        """Parse SVG content into Coin3D geometry.

        Args:
            content: Raw SVG XML content

        Returns:
            CoinGeometry with coordinates and line data
        """
        geometry = CoinGeometry()

        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            _logger.error("Failed to parse SVG: %s", exc)
            return geometry

        # Parse viewBox for scaling
        viewbox = root.get("viewBox")
        if viewbox:
            parts = viewbox.split()
            if len(parts) == 4:
                geometry.viewbox = tuple(float(p) for p in parts)

        # Collect all polylines from SVG elements
        all_polylines: List[List[Point]] = []

        # Process all elements recursively
        self._process_element(root, all_polylines)

        # Convert polylines to Coin3D format
        min_x = float('inf')
        max_x = float('-inf')
        min_y = float('inf')
        max_y = float('-inf')

        for polyline in all_polylines:
            if len(polyline) < 2:
                continue

            for pt in polyline:
                # Flip Y axis (SVG Y goes down, Coin3D Y goes up)
                geometry.coordinates.append((pt.x, -pt.y, 0.0))
                min_x = min(min_x, pt.x)
                max_x = max(max_x, pt.x)
                min_y = min(min_y, pt.y)
                max_y = max(max_y, pt.y)

            geometry.line_counts.append(len(polyline))

        # Set bounding box (with flipped Y)
        if min_x != float('inf'):
            geometry.min_x = min_x
            geometry.max_x = max_x
            geometry.min_y = -max_y  # Flipped
            geometry.max_y = -min_y  # Flipped

        return geometry

    def _process_element(self, elem: ET.Element, polylines: List[List[Point]], transform: Optional[str] = None):
        """Process an SVG element and its children.

        Args:
            elem: XML element
            polylines: List to append extracted polylines
            transform: Parent transform (for nested groups)
        """
        # Get tag name without namespace
        tag = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag

        if tag == 'path':
            d = elem.get('d')
            if d:
                parsed = self._path_parser.parse(d)
                polylines.extend(parsed)

        elif tag == 'line':
            x1 = float(elem.get('x1', 0))
            y1 = float(elem.get('y1', 0))
            x2 = float(elem.get('x2', 0))
            y2 = float(elem.get('y2', 0))
            polylines.append([Point(x1, y1), Point(x2, y2)])

        elif tag == 'polyline' or tag == 'polygon':
            points_str = elem.get('points', '')
            points = self._parse_points(points_str)
            if points:
                if tag == 'polygon' and len(points) > 1:
                    # Close polygon
                    points.append(points[0])
                polylines.append(points)

        elif tag == 'rect':
            x = float(elem.get('x', 0))
            y = float(elem.get('y', 0))
            w = float(elem.get('width', 0))
            h = float(elem.get('height', 0))
            # Rectangle as closed polyline
            polylines.append([
                Point(x, y),
                Point(x + w, y),
                Point(x + w, y + h),
                Point(x, y + h),
                Point(x, y),  # Close
            ])

        elif tag == 'circle':
            cx = float(elem.get('cx', 0))
            cy = float(elem.get('cy', 0))
            r = float(elem.get('r', 0))
            # Approximate circle as 16-sided polygon
            import math
            points = []
            for i in range(17):  # 17 points to close
                angle = 2 * math.pi * i / 16
                px = cx + r * math.cos(angle)
                py = cy + r * math.sin(angle)
                points.append(Point(px, py))
            polylines.append(points)

        elif tag == 'ellipse':
            cx = float(elem.get('cx', 0))
            cy = float(elem.get('cy', 0))
            rx = float(elem.get('rx', 0))
            ry = float(elem.get('ry', 0))
            # Approximate ellipse as 16-sided polygon
            import math
            points = []
            for i in range(17):
                angle = 2 * math.pi * i / 16
                px = cx + rx * math.cos(angle)
                py = cy + ry * math.sin(angle)
                points.append(Point(px, py))
            polylines.append(points)

        # Process children (for groups, etc.)
        for child in elem:
            self._process_element(child, polylines)

    def _parse_points(self, points_str: str) -> List[Point]:
        """Parse SVG points attribute (space or comma separated).

        Args:
            points_str: SVG points attribute value

        Returns:
            List of Point objects
        """
        # Extract all numbers
        nums = re.findall(r'-?[\d.]+(?:e-?\d+)?', points_str)
        points = []
        for i in range(0, len(nums) - 1, 2):
            points.append(Point(float(nums[i]), float(nums[i + 1])))
        return points

    def clear_cache(self):
        """Clear the geometry cache."""
        self._cache.clear()


# Convenience function for quick access
def get_svg_renderer() -> SVGRenderer:
    """Get a singleton SVGRenderer instance."""
    global _svg_renderer
    if '_svg_renderer' not in globals():
        _svg_renderer = SVGRenderer()
    return _svg_renderer


_svg_renderer: Optional[SVGRenderer] = None
