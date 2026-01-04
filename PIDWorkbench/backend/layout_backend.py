"""Layout backend using ELK (Node.js) with a Python spring layout fallback.

The primary layout engine is `elkjs` executed via the Node worker living under
`layout_service/elk_worker.js`. When Node.js or elkjs are not available the
backend falls back to a force-directed spring layout using only Python.

POSITION PRESERVATION:
- If the model already has positions for all equipment, they are preserved
  without recomputation to prevent round-trip layout drift.

FAIL LOUDLY PHILOSOPHY:
- When ELK is required but not available, LayoutComputationError is raised
  with clear instructions on how to install Node.js and elkjs.
- When fallback to spring layout is used, a WARNING is logged so users know
  they're getting reduced functionality.
- When layout computation fails, the error includes the algorithm name and
  original exception details.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
from itertools import count
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..exceptions import LayoutComputationError

_logger = logging.getLogger(__name__)


class LayoutBackend:
    """Compute node/edge layout for P&ID diagrams.

    When ELK (Node.js) is available:
        - Professional orthogonal edge routing
        - Optimal node placement minimizing crossings
        - Port-aware connection routing

    When ELK is NOT available:
        - Spring/force-directed layout (good quality, pure Python)
        - Straight-line connections
        - WARNING logged about reduced functionality

    Position Preservation:
        - If all equipment already has positions, layout is not recomputed
        - This preserves imported layouts during round-trip
    """

    def __init__(
        self, worker_path: Path | None = None, require_elk: bool = False
    ) -> None:
        """Initialize the layout backend.

        Args:
            worker_path: Path to ELK Node.js worker script. If None, uses default.
            require_elk: If True, raise LayoutComputationError immediately if
                        Node.js or ELK worker is not available. Default False
                        allows fallback to grid layout with warnings.
        """
        base = Path(__file__).resolve().parents[2]
        self.worker_path = worker_path or base / "layout_service" / "elk_worker.js"
        self._require_elk = require_elk
        self._elk_available: Optional[bool] = None
        self._elk_check_error: Optional[str] = None

        if require_elk:
            self._check_elk_availability(raise_on_missing=True)

    @property
    def elk_available(self) -> bool:
        """Check if ELK layout engine is available."""
        if self._elk_available is None:
            self._check_elk_availability(raise_on_missing=False)
        return self._elk_available or False

    def _check_elk_availability(self, raise_on_missing: bool = False) -> bool:
        """Check if Node.js and ELK worker are available.

        Args:
            raise_on_missing: If True, raise LayoutComputationError if unavailable.

        Returns:
            True if ELK is available

        Raises:
            LayoutComputationError: If raise_on_missing=True and ELK unavailable
        """
        # Check for Node.js
        node_path = shutil.which("node")
        if not node_path:
            self._elk_available = False
            self._elk_check_error = "Node.js is not installed or not in PATH"
            if raise_on_missing:
                raise LayoutComputationError(
                    "Node.js is required for ELK layout but not found in PATH",
                    algorithm="ELK",
                )
            _logger.warning(
                "Node.js not found. ELK layout unavailable.\n"
                "Install Node.js for professional P&ID layout: https://nodejs.org/"
            )
            return False

        # Check for worker script
        if not self.worker_path.exists():
            self._elk_available = False
            self._elk_check_error = f"ELK worker script not found at {self.worker_path}"
            if raise_on_missing:
                raise LayoutComputationError(
                    f"ELK worker script not found at: {self.worker_path}",
                    algorithm="ELK",
                )
            _logger.warning(
                "ELK worker script not found at %s.\n"
                "Run 'cd layout_service && npm install' to set up ELK.",
                self.worker_path,
            )
            return False

        self._elk_available = True
        self._elk_check_error = None
        _logger.debug("ELK layout engine available via %s", self.worker_path)
        return True

    def require_elk(self, operation: str) -> None:
        """Ensure ELK is available or raise LayoutComputationError.

        Use this when an operation REQUIRES ELK and cannot fall back.

        Args:
            operation: Description of what operation needs ELK

        Raises:
            LayoutComputationError: If ELK is not available
        """
        if not self.elk_available:
            raise LayoutComputationError(
                f"ELK layout engine is required for: {operation}\n"
                f"Reason: {self._elk_check_error or 'Unknown'}",
                algorithm="ELK",
            )

    def compute_layout(self, model: Dict[str, Any]) -> Dict[str, Any]:
        """Compute layout positions for a DEXPI model.

        If the model already has positions for all equipment, returns those
        positions without recomputation to preserve imported layouts.

        Args:
            model: DEXPI model dictionary with 'equipment' and 'connections'

        Returns:
            Layout dictionary with 'positions' (node ID -> {x, y}) and
            'edges' (connection ID -> {waypoints})

        Raises:
            LayoutComputationError: If require_elk=True and ELK fails
        """
        equipment = model.get("equipment", [])
        connections = model.get("connections", [])

        # Short-circuit: if all equipment already has positions, preserve them
        existing_layout = self._extract_existing_layout(equipment, connections)
        if existing_layout:
            _logger.info(
                "Using existing layout from model (%d positions, %d edges)",
                len(existing_layout["positions"]),
                len(existing_layout["edges"]),
            )
            return existing_layout

        # Convert to graph format for layout engine
        nodes = self._equipment_to_nodes(equipment)
        edges = self._connections_to_edges(connections)

        payload = {"nodes": nodes, "edges": edges}

        # Try ELK worker first if available
        if self.elk_available:
            try:
                result = self._run_node_worker(payload)
                _logger.info(
                    "ELK layout computed: %d nodes, %d edges",
                    len(equipment),
                    len(connections),
                )
                return self._parse_elk_result(result, equipment, connections)
            except Exception as exc:
                if self._require_elk:
                    raise LayoutComputationError(
                        f"ELK layout computation failed: {exc}",
                        algorithm="ELK",
                        original_error=exc,
                    ) from exc
                _logger.warning(
                    "ELK worker failed, falling back to grid layout: %s\n"
                    "This may result in suboptimal edge routing.",
                    exc,
                )

        # Fallback to simple grid layout
        _logger.warning(
            "Using fallback grid layout (ELK not available).\n"
            "For professional P&ID layout, install Node.js and run:\n"
            "  cd layout_service && npm install"
        )
        return self._fallback_layout(equipment, connections)

    def compute_layout_raw(
        self, components: Iterable[Dict[str, Any]], lines: Iterable[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Return layouted graph with node coordinates and routed edges.

        Lower-level API for direct component/line iteration.

        Raises:
            LayoutComputationError: If require_elk=True and ELK fails
        """
        components = list(components)
        lines = list(lines)
        payload = {"nodes": components, "edges": lines}

        if self.elk_available:
            try:
                return self._run_node_worker(payload)
            except Exception as exc:
                if self._require_elk:
                    raise LayoutComputationError(
                        f"ELK layout computation failed: {exc}",
                        algorithm="ELK",
                        original_error=exc,
                    ) from exc
                _logger.warning(
                    "Node worker failed, falling back to grid layout: %s", exc
                )

        return self._fallback_layout_raw(components, lines)

    # -------------------------------------------------------------------------
    # Conversion helpers
    # -------------------------------------------------------------------------
    def _equipment_to_nodes(self, equipment: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert equipment list to ELK node format."""
        nodes = []
        for equip in equipment:
            node = {
                "id": equip.get("id", ""),
                "width": 40,  # Default symbol width
                "height": 40,  # Default symbol height
            }
            # Include existing position if available
            if "x" in equip:
                node["x"] = equip["x"]
            if "y" in equip:
                node["y"] = equip["y"]
            nodes.append(node)
        return nodes

    def _connections_to_edges(self, connections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert connections list to ELK edge format."""
        edges = []
        for conn in connections:
            edge = {
                "id": conn.get("id", ""),
                "source": conn.get("source", ""),
                "target": conn.get("target", ""),
            }
            edges.append(edge)
        return edges

    def _parse_elk_result(
        self,
        result: Dict[str, Any],
        equipment: List[Dict[str, Any]],
        connections: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Parse ELK layout result into standardized format."""
        positions = {}
        edges = {}

        # Extract node positions
        for node in result.get("nodes", []):
            node_id = node.get("id", "")
            positions[node_id] = {
                "x": node.get("x", 0),
                "y": node.get("y", 0),
            }

        # Extract edge routes
        for edge in result.get("edges", []):
            edge_id = edge.get("id", "")
            sections = edge.get("sections", [])
            waypoints = []
            for section in sections:
                if isinstance(section, list):
                    waypoints.extend(section)
                elif isinstance(section, dict):
                    # ELK section format
                    if "startPoint" in section:
                        waypoints.append(section["startPoint"])
                    for bp in section.get("bendPoints", []):
                        waypoints.append(bp)
                    if "endPoint" in section:
                        waypoints.append(section["endPoint"])
            edges[edge_id] = {"waypoints": waypoints}

        return {"positions": positions, "edges": edges}

    # -------------------------------------------------------------------------
    # ELK worker
    # -------------------------------------------------------------------------
    def _run_node_worker(self, payload: Dict[str, Any]) -> Dict[str, Any]:  # pragma: no cover - requires Node
        """Run the ELK Node.js worker and return layout result.

        Raises:
            LayoutComputationError: If Node.js process fails or returns invalid JSON
        """
        try:
            process = subprocess.run(
                ["node", str(self.worker_path)],
                input=json.dumps(payload).encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=60,  # 60 second timeout for large diagrams
            )
        except subprocess.TimeoutExpired as e:
            raise LayoutComputationError(
                "ELK layout computation timed out after 60 seconds.\n"
                "The diagram may be too complex. Try breaking it into smaller sections.",
                algorithm="ELK",
                original_error=e,
            ) from e
        except FileNotFoundError as e:
            raise LayoutComputationError(
                "Node.js executable not found.\n"
                "Install Node.js: https://nodejs.org/",
                algorithm="ELK",
                original_error=e,
            ) from e

        if process.returncode != 0:
            stderr = process.stderr.decode("utf-8", errors="ignore").strip()
            raise LayoutComputationError(
                f"ELK worker process failed with exit code {process.returncode}:\n{stderr}",
                algorithm="ELK",
            )

        try:
            return json.loads(process.stdout.decode("utf-8"))
        except json.JSONDecodeError as e:
            raise LayoutComputationError(
                f"ELK worker returned invalid JSON: {e}",
                algorithm="ELK",
                original_error=e,
            ) from e

    # -------------------------------------------------------------------------
    # Existing layout extraction
    # -------------------------------------------------------------------------
    def _extract_existing_layout(
        self, equipment: List[Dict[str, Any]], connections: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Extract existing layout if all equipment has positions.

        Returns None if any equipment is missing position data, which
        indicates layout computation is needed.
        """
        if not equipment:
            return None

        positions = {}
        for equip in equipment:
            equip_id = equip.get("id", "")
            if not equip_id:
                continue

            # Check if position exists
            if "x" not in equip or "y" not in equip:
                return None  # Need to compute layout

            positions[equip_id] = {
                "x": equip.get("x", 0),
                "y": equip.get("y", 0),
            }
            if "rotation" in equip:
                positions[equip_id]["rotation"] = equip["rotation"]

        # If we got here, all equipment has positions
        edges = {}
        for conn in connections:
            conn_id = conn.get("id", "")
            waypoints = conn.get("waypoints", [])
            edges[conn_id] = {"waypoints": waypoints}

        return {"positions": positions, "edges": edges}

    # -------------------------------------------------------------------------
    # Fallback layout (spring/force-directed)
    # -------------------------------------------------------------------------
    def _fallback_layout(
        self, equipment: List[Dict[str, Any]], connections: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Spring (force-directed) layout when ELK is not available.

        Uses a simple force-directed algorithm:
        - Repulsive forces between all nodes
        - Attractive forces along edges
        - Iterates until convergence or max iterations
        """
        import math
        import random

        positions = {}
        edges = {}

        if not equipment:
            return {"positions": positions, "edges": edges}

        # Initialize positions - use existing if available, else random
        random.seed(42)  # Deterministic for testing
        for equip in equipment:
            equip_id = equip.get("id", "")
            if "x" in equip and "y" in equip:
                positions[equip_id] = {"x": float(equip["x"]), "y": float(equip["y"])}
            else:
                positions[equip_id] = {
                    "x": random.uniform(50, 400),
                    "y": random.uniform(50, 400),
                }

        # Build adjacency from connections
        adjacency: Dict[str, List[str]] = {e.get("id", ""): [] for e in equipment}
        node_to_equip = {}  # Map nozzle IDs to equipment IDs

        # Build nozzle-to-equipment mapping
        for equip in equipment:
            equip_id = equip.get("id", "")
            for nozzle in equip.get("nozzles", []):
                nozzle_id = nozzle.get("id", "")
                if nozzle_id:
                    node_to_equip[nozzle_id] = equip_id

        # Build edges between equipment (not nozzles)
        edge_pairs = []
        for conn in connections:
            source = conn.get("source", "")
            target = conn.get("target", "")
            # Map nozzle IDs to equipment IDs
            source_equip = node_to_equip.get(source, source)
            target_equip = node_to_equip.get(target, target)
            if source_equip in adjacency and target_equip in adjacency:
                edge_pairs.append((source_equip, target_equip))
                adjacency[source_equip].append(target_equip)
                adjacency[target_equip].append(source_equip)

        # Spring layout parameters
        k = 100.0  # Optimal distance
        iterations = 50
        cooling = 0.95
        temp = 100.0

        equip_ids = [e.get("id", "") for e in equipment]

        for _ in range(iterations):
            forces = {eid: [0.0, 0.0] for eid in equip_ids}

            # Repulsive forces between all pairs
            for i, id1 in enumerate(equip_ids):
                for id2 in equip_ids[i + 1:]:
                    dx = positions[id1]["x"] - positions[id2]["x"]
                    dy = positions[id1]["y"] - positions[id2]["y"]
                    dist = max(math.sqrt(dx * dx + dy * dy), 1)
                    force = (k * k) / dist
                    fx = (dx / dist) * force
                    fy = (dy / dist) * force
                    forces[id1][0] += fx
                    forces[id1][1] += fy
                    forces[id2][0] -= fx
                    forces[id2][1] -= fy

            # Attractive forces along edges
            for src, tgt in edge_pairs:
                if src not in positions or tgt not in positions:
                    continue
                dx = positions[src]["x"] - positions[tgt]["x"]
                dy = positions[src]["y"] - positions[tgt]["y"]
                dist = max(math.sqrt(dx * dx + dy * dy), 1)
                force = (dist * dist) / k
                fx = (dx / dist) * force
                fy = (dy / dist) * force
                forces[src][0] -= fx
                forces[src][1] -= fy
                forces[tgt][0] += fx
                forces[tgt][1] += fy

            # Apply forces with temperature limiting
            for eid in equip_ids:
                dx, dy = forces[eid]
                dist = max(math.sqrt(dx * dx + dy * dy), 1)
                # Limit movement by temperature
                move = min(dist, temp)
                positions[eid]["x"] += (dx / dist) * move
                positions[eid]["y"] += (dy / dist) * move

            temp *= cooling

        # Normalize positions to start near origin with minimum spacing
        min_x = min(p["x"] for p in positions.values()) if positions else 0
        min_y = min(p["y"] for p in positions.values()) if positions else 0
        for pos in positions.values():
            pos["x"] = pos["x"] - min_x + 50
            pos["y"] = pos["y"] - min_y + 50

        # Create waypoints for connections (straight lines for fallback)
        for conn in connections:
            conn_id = conn.get("id", "")
            existing_waypoints = conn.get("waypoints", [])
            if existing_waypoints:
                edges[conn_id] = {"waypoints": existing_waypoints}
            else:
                # Create straight-line waypoints from source to target
                source = conn.get("source", "")
                target = conn.get("target", "")
                source_equip = node_to_equip.get(source, source)
                target_equip = node_to_equip.get(target, target)
                waypoints = []
                if source_equip in positions:
                    waypoints.append({"x": positions[source_equip]["x"], "y": positions[source_equip]["y"]})
                if target_equip in positions:
                    waypoints.append({"x": positions[target_equip]["x"], "y": positions[target_equip]["y"]})
                edges[conn_id] = {"waypoints": waypoints}

        _logger.info(
            "Spring layout computed: %d nodes, %d edges",
            len(positions), len(edges)
        )

        return {"positions": positions, "edges": edges}

    def _fallback_layout_raw(
        self, components: List[Dict[str, Any]], lines: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Very small deterministic grid layout used for testing."""
        positioned_nodes: List[Dict[str, Any]] = []
        spacing = 40
        x_iter = count(0)
        y = 0
        for idx, comp in enumerate(components):
            if idx and idx % 5 == 0:
                y += spacing
                x_iter = count(0)
            x = next(x_iter) * spacing
            node = {**comp, "x": comp.get("x", x), "y": comp.get("y", y)}
            positioned_nodes.append(node)
        routed_edges: List[Dict[str, Any]] = []
        for edge in lines:
            routed_edges.append({**edge, "sections": [edge.get("waypoints", [])]})
        return {"nodes": positioned_nodes, "edges": routed_edges}
