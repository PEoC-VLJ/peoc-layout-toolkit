"""Unstructured 2D Boundary-Conforming Delaunay Meshing Engine for Arbitrary Metal Geometries.

Discretizes arbitrary 2D layout polygons (pya.Polygon, pya.Region, or vertex coordinates)
into boundary-conforming 2D triangular meshes with cotangent-weighted conductance edge networks
for finite-element electrical resistance modeling.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union

try:
    import numpy as np
except ImportError:
    np = None  # Advanced FEM, EM and electro-thermal solvers require NumPy.

# Try importing scipy Delaunay; fallback if unavailable
try:
    from scipy.spatial import Delaunay
    HAS_SCIPY_DELAUNAY = True
except ImportError:
    HAS_SCIPY_DELAUNAY = False

# Safe headless import of KLayout pya
try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None


def point_in_polygon(x: float, y: float, poly: Sequence[Tuple[float, float]]) -> bool:
    """Ray casting point-in-polygon test.
    
    Returns True if point (x, y) is strictly inside or on the boundary of poly.
    """
    n = len(poly)
    if n < 3:
        return False

    inside = False
    p1x, p1y = poly[0]
    for i in range(1, n + 1):
        p2x, p2y = poly[i % n]
        # Check if point lies exactly on horizontal segment
        if p1y == p2y == y and min(p1x, p2x) <= x <= max(p1x, p2x):
            return True
        if min(p1y, p2y) <= y <= max(p1y, p2y):
            # Check edge intersection with horizontal ray extending to +infinity
            if y > min(p1y, p2y):
                if y <= max(p1y, p2y):
                    if p1y != p2y:
                        x_inters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                        if abs(x - x_inters) < 1e-12:
                            return True  # on edge
                        if x < x_inters:
                            inside = not inside
        p1x, p1y = p2x, p2y

    return inside


def point_in_polygon_with_holes(
    x: float,
    y: float,
    outer_boundary: Sequence[Tuple[float, float]],
    holes: Optional[Sequence[Sequence[Tuple[float, float]]]] = None,
) -> bool:
    """Test if point is inside outer boundary and outside all interior holes."""
    if not point_in_polygon(x, y, outer_boundary):
        return False
    if holes:
        for hole in holes:
            if point_in_polygon(x, y, hole):
                return False
    return True


def points_in_polygon(xs, ys, poly):
    """Vectorised point_in_polygon (SA-005): identical decisions, element by element.

    Same edge loop, same on-edge rules (exact horizontal-edge test, |x - x_inters| < 1e-12)
    and the same floating-point expression for x_inters, so the result equals
    [point_in_polygon(x, y, poly) for x, y in zip(xs, ys)] bit for bit."""
    xs = np.asarray(xs, dtype=float); ys = np.asarray(ys, dtype=float)
    n = len(poly)
    inside = np.zeros(xs.shape, bool)
    if n < 3 or xs.size == 0:
        return inside
    on = np.zeros(xs.shape, bool)
    p1x, p1y = (float(v) for v in poly[0])
    for i in range(1, n + 1):
        p2x, p2y = (float(v) for v in poly[i % n])
        if p1y == p2y:
            on |= (ys == p1y) & (min(p1x, p2x) <= xs) & (xs <= max(p1x, p2x))
        else:
            m = np.flatnonzero((ys > min(p1y, p2y)) & (ys <= max(p1y, p2y)))
            if m.size:
                xi = (ys[m] - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                on[m] |= np.abs(xs[m] - xi) < 1e-12
                inside[m] ^= xs[m] < xi
        p1x, p1y = p2x, p2y
    return on | inside


def points_in_polygon_with_holes(xs, ys, outer_boundary, holes=None):
    """Vectorised point_in_polygon_with_holes (same decisions)."""
    res = points_in_polygon(xs, ys, outer_boundary)
    for hole in holes or ():
        idx = np.flatnonzero(res)
        if idx.size:
            res[idx[points_in_polygon(np.asarray(xs, float)[idx], np.asarray(ys, float)[idx], hole)]] = False
    return res


def sample_polygon_boundary(
    boundary_points: Sequence[Tuple[float, float]],
    max_edge_length: Optional[float] = None,
) -> List[Tuple[float, float]]:
    """Refine boundary polygon by inserting uniform points on segments longer than max_edge_length."""
    n = len(boundary_points)
    if n < 2:
        return list(boundary_points)

    refined: List[Tuple[float, float]] = []
    for i in range(n):
        p1 = boundary_points[i]
        p2 = boundary_points[(i + 1) % n]
        refined.append(p1)

        if max_edge_length is not None and max_edge_length > 0:
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            dist = math.hypot(dx, dy)
            if dist > max_edge_length:
                num_sub = int(math.ceil(dist / max_edge_length))
                for s in range(1, num_sub):
                    t = s / num_sub
                    refined.append((p1[0] + t * dx, p1[1] + t * dy))

    return refined


def extract_polygon_coordinates(shape: Any, dbu: float = 0.001):
    """Return (hull, holes) in um. Reject multi-island Regions explicitly."""
    if not math.isfinite(dbu) or dbu <= 0:
        raise ValueError("dbu must be finite and positive")
    def prop(obj, name):
        value=getattr(obj,name)
        return value() if callable(value) else value
    if isinstance(shape,(list,tuple)):
        return [(float(p[0]),float(p[1])) for p in shape], []
    if hasattr(shape,"each") and not hasattr(shape,"each_point_hull"):
        polygons=list(shape.each())
        if len(polygons)!=1:
            raise ValueError("Single-polygon mesh requires exactly one island; use multilayer network API")
        return extract_polygon_coordinates(polygons[0],dbu)
    if hasattr(shape,"each_point_hull"):
        # Native GUI iterators may expose transient point wrappers. Copy scalar
        # coordinates while iterating, never retain those wrappers in a list.
        pts=[(p.x,p.y) for p in shape.each_point_hull()]
        if not pts: raise ValueError("Empty polygon")
        scale=dbu if isinstance(pts[0][0],int) else 1.0
        outer=[(float(x)*scale,float(y)*scale) for x,y in pts]
        holes=[[(float(p.x)*scale,float(p.y)*scale) for p in shape.each_point_hole(i)]
               for i in range(int(prop(shape,"holes")))]
        return outer,holes
    if all(hasattr(shape,k) for k in ("left","bottom","right","top")):
        vals=[prop(shape,k) for k in ("left","bottom","right","top")]
        scale=dbu if isinstance(vals[0],int) else 1.0
        l,b,r,t=[float(v)*scale for v in vals]
        return [(l,b),(r,b),(r,t),(l,t)],[]
    raise ValueError(f"Unsupported polygon format: {type(shape)}")


def cotangent_edges(nodes, triangles, sheet_rho):
    """{(i, j): G_ij} of the P1 operator in cotangent form, in the SA-004 insertion order
    (triangle by triangle, edges (b,c), (c,a), (a,b)). Each value is the sum of at most two
    triangle terms, so the result does not depend on summation order."""
    nodes = np.asarray(nodes, dtype=float); tri = np.asarray(triangles, dtype=np.int64)
    if not len(tri):
        return {}
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    pa, pb, pc = nodes[a], nodes[b], nodes[c]
    ab = pb - pa; ac = pc - pa
    twice = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    us = np.stack([b, c, a], axis=1); vs = np.stack([c, a, b], axis=1); os_ = np.stack([a, b, c], axis=1)
    du = nodes[us] - nodes[os_]; dv = nodes[vs] - nodes[os_]
    cot = (du[..., 0] * dv[..., 0] + du[..., 1] * dv[..., 1]) / twice[:, None]
    lo = np.minimum(us, vs).ravel(); hi = np.maximum(us, vs).ravel()
    g = (0.5 * cot / sheet_rho).ravel()
    n = len(nodes)
    codes = lo * n + hi
    uniq, first, inv = np.unique(codes, return_index=True, return_inverse=True)
    sums = np.bincount(inv, weights=g, minlength=len(uniq))
    order = np.argsort(first, kind='stable')
    return {(int(uniq[k] // n), int(uniq[k] % n)): float(sums[k]) for k in order}


@dataclass
class PolygonMesh2D:
    """Boundary-conforming 2D triangular mesh with electrical conductance network."""
    nodes: np.ndarray  # Shape: (N, 2), coordinates in um
    triangles: np.ndarray  # Shape: (M, 3), vertex indices
    _edges: Optional[Dict[Tuple[int, int], float]] = None  # (min_i, max_i) -> conductance (S); built on first use (SA-005)
    _adjacency: Optional[Dict[int, List[Tuple[int, float]]]] = None  # i -> [(j, G_ij), ...]; built on first use
    sheet_rho: float = 1.0  # Sheet resistance in Ohm/sq
    outer_boundary: List[Tuple[float, float]] = field(default_factory=list)
    holes: List[List[Tuple[float, float]]] = field(default_factory=list)

    provenance: Dict[str, Any] = field(default_factory=dict)

    @property
    def edges(self) -> Dict[Tuple[int, int], float]:
        """Cotangent edge conductances of the P1 operator (lazy, SA-005: large meshes on the
        sparse-matrix path never need this Python dictionary)."""
        if self._edges is None:
            self._edges = cotangent_edges(self.nodes, self.triangles, self.sheet_rho)
        return self._edges

    @property
    def adjacency(self) -> Dict[int, List[Tuple[int, float]]]:
        if self._adjacency is None:
            adjacency = {i: [] for i in range(len(self.nodes))}
            for (u, v), g in self.edges.items():
                adjacency[u].append((v, g)); adjacency[v].append((u, g))
            self._adjacency = adjacency
        return self._adjacency

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def triangle_count(self) -> int:
        return len(self.triangles)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def find_nodes_near_segment(
        self,
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        tol: float = 1e-4,
    ) -> List[int]:
        """Find node indices lying along line segment p1-p2 within tolerance tol."""
        x1, y1 = p1
        x2, y2 = p2
        dx = x2 - x1
        dy = y2 - y1
        length_sq = dx * dx + dy * dy

        matches = []
        for i, (x, y) in enumerate(self.nodes):
            if length_sq < 1e-14:
                dist = math.hypot(x - x1, y - y1)
            else:
                # Project (x, y) onto segment
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length_sq))
                proj_x = x1 + t * dx
                proj_y = y1 + t * dy
                dist = math.hypot(x - proj_x, y - proj_y)

            if dist <= tol:
                matches.append(i)

        return matches

    def find_nodes_by_predicate(self, predicate: Callable[[float, float], bool]) -> List[int]:
        """Find node indices whose coordinates satisfy predicate(x, y)."""
        matches = []
        for i, (x, y) in enumerate(self.nodes):
            if predicate(float(x), float(y)):
                matches.append(i)
        return matches

    def find_nodes_in_box(
        self,
        xmin: float,
        ymin: float,
        xmax: float,
        ymax: float,
        tol: float = 1e-5,
    ) -> List[int]:
        """Find node indices within an axis-aligned bounding box."""
        return self.find_nodes_by_predicate(
            lambda x, y: (xmin - tol <= x <= xmax + tol) and (ymin - tol <= y <= ymax + tol)
        )


class MeshGenerator2D:
    """Generates boundary-conforming triangular meshes for arbitrary 2D layout shapes."""

    @classmethod
    def create_polygon_mesh(cls, polygon_input, holes=None, max_edge_length=None,
                            sheet_rho=1.0, dbu=0.001, interior_refinement=True,
                            provenance=None, refinement_regions=(), budget=None, refinement_groups=None):
        """Conforming linear triangular FEM; no synthetic or fan fallback.

        Negative cotangent weights are retained: clipping them changes the FEM
        operator. Positive definiteness follows from element stiffness assembly.
        """
        if np is None or not HAS_SCIPY_DELAUNAY:
            raise RuntimeError("NumPy and SciPy are required for conforming meshing")
        if sheet_rho<=0 or not math.isfinite(sheet_rho):
            raise ValueError("sheet_rho must be positive and finite")
        outer,embedded=extract_polygon_coordinates(polygon_input,dbu)
        all_holes=embedded+list(holes or [])
        from .conforming import triangulate, signed_area
        for ring in [outer]+all_holes:
            if len(ring)<3 or not all(math.isfinite(v) for pt in ring for v in pt):
                raise ValueError("Contours require at least three finite points")
            if abs(signed_area(ring))<=1e-20: raise ValueError("Degenerate contour")
        xs,ys=zip(*outer)
        step=max_edge_length if max_edge_length is not None else max(max(xs)-min(xs),max(ys)-min(ys))/18
        if not math.isfinite(step) or step<=0: raise ValueError("max_edge_length must be finite and positive")
        if refinement_regions:
            from types import SimpleNamespace
            from .contact_footprints import intersections
            domain=SimpleNamespace(outer=tuple(outer),holes=tuple(all_holes))
            labels=list(refinement_groups) if refinement_groups is not None and len(refinement_groups)==len(refinement_regions) else None
            pieces,plabels=[],[]
            for k,(hull,voids) in enumerate(refinement_regions):
                for piece in intersections(hull,voids,domain):
                    pieces.append(piece); plabels.append(labels[k] if labels else None)
            refinement_regions=tuple(pieces); refinement_groups=tuple(plabels) if labels else None
        tinfo={'refinement_groups':refinement_groups if refinement_regions else None}   # input via info: signature unchanged
        nodes,triangles,area=triangulate(outer,all_holes,step,interior_refinement,refinement_regions,budget=budget,info=tinfo)
        meta=dict(provenance or {})
        if tinfo.get('fallback'):meta['mesh_fallback']=tinfo['fallback']
        meta.update(mesh_size_um=step,area_um2=area,contours_verified=True,units="um",
                    local_refinement_regions=len(refinement_regions),
                    algorithm="conforming Delaunay segment recovery + P1 FEM")
        meta.setdefault("source","explicit_polygon")
        return PolygonMesh2D(nodes,triangles,None,None,sheet_rho,outer,all_holes,meta)
