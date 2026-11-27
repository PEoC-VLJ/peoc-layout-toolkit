"""Polygon rasterization, grid mask generation, and island graph decomposition."""
from __future__ import annotations
from collections import deque
import math
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore

from klayout_power_switch_extractor.core.models import ConductorGrid, DeviceTopology

MAX_NODES = 10000


def grid_from_mask(
    mask: List[List[bool]],
    step_um: float = 1.0,
    origin_um: Tuple[float, float] = (0.0, 0.0),
) -> ConductorGrid:
    """Create a validated ConductorGrid object from a 2D boolean mask matrix."""
    if not mask or not mask[0] or any(len(row) != len(mask[0]) for row in mask):
        raise ValueError("Mask must be a non-empty rectangular grid matrix.")
    if step_um <= 0 or not math.isfinite(step_um):
        raise ValueError(f"step_um must be positive and finite: {step_um}")
    return ConductorGrid(
        mask=[[bool(c) for c in row] for row in mask],
        step_um=float(step_um),
        origin_um=tuple(origin_um),
    )


def extract_boundary_nodes(mask: List[List[bool]], electrode: str) -> Set[Tuple[int, int]]:
    """Identify boundary grid points at specified outer edges ('left', 'right', 'top', 'bottom')."""
    occupied = [(x, y) for y, row in enumerate(mask) for x, active in enumerate(row) if active]
    if not occupied:
        raise ValueError("No occupied cells in grid mask.")
    which = electrode.lower().strip()
    if which == "left":
        min_x = min(x for x, y in occupied)
        return {p for p in occupied if p[0] == min_x}
    elif which == "right":
        max_x = max(x for x, y in occupied)
        return {p for p in occupied if p[0] == max_x}
    elif which == "bottom":
        min_y = min(y for x, y in occupied)
        return {p for p in occupied if p[1] == min_y}
    elif which == "top":
        max_y = max(y for x, y in occupied)
        return {p for p in occupied if p[1] == max_y}
    raise ValueError(f"Electrode position must be 'left', 'right', 'top', or 'bottom', got: {electrode}")


def find_connected_islands(mask: List[List[bool]]) -> List[Set[Tuple[int, int]]]:
    """Segment occupied pixels into distinct, 4-way connected disjoint conductor islands."""
    occupied = {(x, y) for y, row in enumerate(mask) for x, val in enumerate(row) if val}
    unvisited = set(occupied)
    islands: List[Set[Tuple[int, int]]] = []

    while unvisited:
        seed = next(iter(unvisited))
        component: Set[Tuple[int, int]] = {seed}
        unvisited.remove(seed)
        queue = deque([seed])
        while queue:
            cx, cy = queue.popleft()
            for neighbor in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if neighbor in unvisited:
                    unvisited.remove(neighbor)
                    component.add(neighbor)
                    queue.append(neighbor)
        islands.append(component)

    # Sort islands from left-to-right (primary) and bottom-to-top (secondary) by geometric centroid
    islands.sort(key=lambda c: (sum(x for x, y in c) / len(c), sum(y for x, y in c) / len(c)))
    return islands


def find_closest_edge_points(
    island_a: Set[Tuple[int, int]],
    island_b: Set[Tuple[int, int]],
) -> Tuple[Tuple[int, int], Tuple[int, int]]:
    """Locate the closest pair of pixel coordinates bridging two adjacent conductor islands."""
    sample_a = sorted(island_a, key=lambda p: -p[0])[:max(15, int(len(island_a) * 0.15))]
    sample_b = sorted(island_b, key=lambda p: p[0])[:max(15, int(len(island_b) * 0.15))]
    return min(
        ((p1, p2) for p1 in sample_a for p2 in sample_b),
        key=lambda pair: (pair[0][0] - pair[1][0]) ** 2 + (pair[0][1] - pair[1][1]) ** 2,
    )


def build_finger_topology(
    mask: List[List[bool]],
    source_parity: int = 1,
    gate_count: Optional[int] = None,
) -> DeviceTopology:
    """Derive multi-finger source/drain landing island partitioning from a layout mask."""
    islands = find_connected_islands(mask)
    if len(islands) < 2 or len(islands) > 32:
        raise ValueError(f"Need between 2 and 32 separate landing islands, detected {len(islands)}.")
    if gate_count is not None and gate_count != len(islands) - 1:
        raise ValueError(
            f"Gate/active intersections ({gate_count}) do not match adjacent metal gaps ({len(islands) - 1})."
        )

    # Central centroid pin per island
    pins = [
        min(
            c,
            key=lambda p: (p[0] - sum(x for x, y in c) / len(c)) ** 2
            + (p[1] - sum(y for x, y in c) / len(c)) ** 2,
        )
        for c in islands
    ]

    source_pins = [pins[i] for i in range(len(islands)) if i % 2 == source_parity]
    drain_pins = [pins[i] for i in range(len(islands)) if i % 2 != source_parity]
    links = [find_closest_edge_points(islands[i], islands[i + 1]) for i in range(len(islands) - 1)]

    return DeviceTopology(
        islands=islands,
        source_pins=source_pins,
        drain_pins=drain_pins,
        device_links=links,
        island_pins=pins,
        fingers=len(links),
        source_island_ids=[i + 1 for i in range(len(islands)) if i % 2 == source_parity],
        drain_island_ids=[i + 1 for i in range(len(islands)) if i % 2 != source_parity],
    )


def rasterize_region(
    region: Any,
    dbu: float = 0.001,
    target_cells: int = 40,
    coverage: float = 0.2,
) -> ConductorGrid:
    """Flatten and sample a pya.Region into a square-pixel ConductorGrid."""
    if pya is None:
        raise RuntimeError("pya or klayout.db required for region rasterization.")
    if region.is_empty():
        raise ValueError("Cannot rasterize empty geometry region.")
    box = region.bbox()
    width, height = box.right - box.left, box.top - box.bottom
    if width <= 0 or height <= 0:
        raise ValueError("Region bounding box has zero area.")
    target_cells = max(10, min(80, int(target_cells)))
    step = max(1, int(math.ceil(max(width, height) / target_cells)))
    nx = int(math.ceil(width / step))
    ny = int(math.ceil(height / step))
    mask = []
    for j in range(ny):
        row = []
        y0 = box.bottom + j * step
        for i in range(nx):
            x0 = box.left + i * step
            area = region.area(pya.Box(x0, y0, x0 + step, y0 + step))
            row.append(area >= coverage * step * step)
        mask.append(row)
    return grid_from_mask(mask, step_um=step * dbu, origin_um=(box.left * dbu, box.bottom * dbu))


def generate_finger_grid_and_topology(
    finger_count: int,
    island_width_cells: int = 3,
    island_height_cells: int = 10,
    gap_cells: int = 1,
    step_um: float = 0.2,
    source_parity: int = 1,
) -> Tuple[ConductorGrid, DeviceTopology]:
    """Generate a regular interdigitated multi-finger grid and connectivity topology."""
    num_islands = finger_count + 1
    total_width = num_islands * island_width_cells + finger_count * gap_cells
    mask: List[List[bool]] = []

    for _ in range(island_height_cells):
        row: List[bool] = []
        for island_idx in range(num_islands):
            row.extend([True] * island_width_cells)
            if island_idx < num_islands - 1:
                row.extend([False] * gap_cells)
        mask.append(row)

    grid = grid_from_mask(mask, step_um=step_um)
    topology = build_finger_topology(mask, source_parity=source_parity, gate_count=finger_count)
    return grid, topology

