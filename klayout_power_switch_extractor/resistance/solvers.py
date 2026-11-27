"""Conjugate Gradient graph Laplacian solvers for 2D/3D electrical networks."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, TypeVar, Union

NodeKey = TypeVar("NodeKey")


@dataclass
class UnstructuredMeshSolveResult:
    """Solution of 2D/3D electrical mesh under boundary voltage potentials."""
    resistance_ohm: float
    current_A: float
    v_applied_V: float
    voltages: Dict[Any, float] = field(default_factory=dict)
    iterations: int = 0
    i_drain_A: float = 0.0
    i_source_A: float = 0.0
    conservation_error: float = 0.0


def solve_weighted_laplacian_cg(
    nodes: Set[NodeKey],
    adjacency: Dict[NodeKey, List[Tuple[NodeKey, float]]],
    fixed_voltages: Dict[NodeKey, float],
    rtol: float = 1e-9,
    max_iter: int = 8000,
) -> Tuple[Dict[NodeKey, float], int]:
    """Solve Kirchoff's Current Law (Laplacian) via Jacobi-preconditioned Conjugate Gradient.
    
    Returns:
        (solution_voltage_dict, iterations_completed)
    """
    free_nodes = sorted(nodes - set(fixed_voltages.keys()), key=lambda k: str(k))
    if not free_nodes:
        return dict(fixed_voltages), 0

    n = len(free_nodes)
    node_to_idx = {node: i for i, node in enumerate(free_nodes)}

    # Construct linear system A x = b (Laplacian on free nodes)
    diag: List[float] = []
    rhs: List[float] = []
    off_diag: List[List[Tuple[int, float]]] = []

    for u in free_nodes:
        neighbors = adjacency.get(u, [])
        d = sum(g for _, g in neighbors)
        if d <= 0:
            raise ValueError(f"Disconnected isolated node without boundary condition: {u}")
        diag.append(d)
        rhs_val = sum(g * fixed_voltages[v] for v, g in neighbors if v in fixed_voltages)
        rhs.append(rhs_val)
        off_diag.append([(node_to_idx[v], g) for v, g in neighbors if v in node_to_idx])

    def matvec(x: List[float]) -> List[float]:
        return [diag[i] * x[i] - sum(g * x[j] for j, g in off_diag[i]) for i in range(n)]

    # Initial guess: mean of fixed boundary potentials
    mean_v = sum(fixed_voltages.values()) / max(len(fixed_voltages), 1)
    x = [mean_v] * n
    ax = matvec(x)
    residual = [rhs[i] - ax[i] for i in range(n)]
    preconditioned_z = [residual[i] / diag[i] for i in range(n)]
    direction = preconditioned_z[:]
    rz = sum(residual[i] * preconditioned_z[i] for i in range(n))
    norm_base = max(math.sqrt(sum(b * b for b in rhs)), 1e-15)

    for iteration in range(1, max_iter + 1):
        norm_r = math.sqrt(sum(r * r for r in residual))
        if norm_r <= rtol * norm_base:
            return {**fixed_voltages, **dict(zip(free_nodes, x))}, iteration - 1

        ad = matvec(direction)
        direction_ad = sum(direction[i] * ad[i] for i in range(n))
        if direction_ad <= 0:
            raise ArithmeticError("CG solver lost positive definiteness.")

        alpha = rz / direction_ad
        x = [x[i] + alpha * direction[i] for i in range(n)]
        residual = [residual[i] - alpha * ad[i] for i in range(n)]
        preconditioned_z = [residual[i] / diag[i] for i in range(n)]
        rz_next = sum(residual[i] * preconditioned_z[i] for i in range(n))

        beta = rz_next / rz if rz else 0.0
        direction = [preconditioned_z[i] + beta * direction[i] for i in range(n)]
        rz = rz_next

    raise ArithmeticError(f"Conjugate gradient did not reach tolerance {rtol} after {max_iter} iterations.")


def solve_unstructured_mesh_resistance(
    mesh_or_nodes: Any,
    edges_with_conductance: Optional[Dict[Tuple[int, int], float]] = None,
    source_nodes: Optional[Sequence[int]] = None,
    drain_nodes: Optional[Sequence[int]] = None,
    v_ds: float = 1.0,
    rtol: float = 1e-9,
    max_iter: int = 10000,
) -> UnstructuredMeshSolveResult:
    """Solve electrical conduction and extract equivalent resistance on an unstructured mesh.
    
    Args:
        mesh_or_nodes: PolygonMesh2D object, or list/set of node indices.
        edges_with_conductance: (u, v) -> G_uv conductance mapping (if not passed as PolygonMesh2D).
        source_nodes: Node indices connected to Source potential (0.0 V).
        drain_nodes: Node indices connected to Drain potential (v_ds).
        v_ds: Operating bias voltage applied between Drain and Source.
        rtol: Relative residual convergence tolerance for CG solver.
        max_iter: Maximum CG solver iterations.
        
    Returns:
        UnstructuredMeshSolveResult with equivalent resistance, currents, voltages, and error.
    """
    if not math.isfinite(float(v_ds)) or v_ds <= 0:
        raise ValueError('v_ds must be finite and positive')
    # 1. Parse mesh inputs
    if edges_with_conductance is not None and isinstance(edges_with_conductance, dict):
        if hasattr(mesh_or_nodes, "nodes"):
            node_indices = list(range(len(mesh_or_nodes.nodes)))
        else:
            node_indices = list(mesh_or_nodes)
        adjacency = {n: [] for n in node_indices}
        for (u, v), g in edges_with_conductance.items():
            if u in adjacency and v in adjacency:
                adjacency[u].append((v, g))
                adjacency[v].append((u, g))
    elif hasattr(mesh_or_nodes, "nodes") and hasattr(mesh_or_nodes, "adjacency"):
        # Support positional calling: solve_unstructured_mesh_resistance(mesh, source_nodes, drain_nodes)
        if edges_with_conductance is not None and not isinstance(edges_with_conductance, dict):
            drain_nodes = source_nodes
            source_nodes = edges_with_conductance  # type: ignore
            edges_with_conductance = None
        node_indices = list(range(len(mesh_or_nodes.nodes)))
        adjacency = mesh_or_nodes.adjacency
    else:
        node_indices = list(mesh_or_nodes)
        edges = edges_with_conductance or {}
        adjacency = {n: [] for n in node_indices}
        for (u, v), g in edges.items():
            if u in adjacency and v in adjacency:
                adjacency[u].append((v, g))
                adjacency[v].append((u, g))

    # 2. Validate boundary conditions
    src_set = set(source_nodes or [])
    drn_set = set(drain_nodes or [])

    if not src_set or not drn_set:
        raise ValueError("source_nodes and drain_nodes must both be non-empty.")
    if src_set.intersection(drn_set):
        raise ValueError("source_nodes and drain_nodes must be disjoint sets.")

    fixed_voltages = {i: float(v_ds) for i in drn_set}
    fixed_voltages.update({i: 0.0 for i in src_set})

    # 3. Solve potential field V
    voltages, iters = solve_weighted_laplacian_cg(
        nodes=set(node_indices),
        adjacency=adjacency,
        fixed_voltages=fixed_voltages,
        rtol=rtol,
        max_iter=max_iter,
    )

    # 4. Compute total current injected and extracted
    # Current leaving drain nodes into network:
    i_drain = 0.0
    for d in drn_set:
        v_d = voltages[d]
        for neighbor, g in adjacency.get(d, []):
            if neighbor not in drn_set:
                i_drain += g * (v_d - voltages[neighbor])

    # Current entering source nodes from network:
    i_source = 0.0
    for s in src_set:
        v_s = voltages[s]
        for neighbor, g in adjacency.get(s, []):
            if neighbor not in src_set:
                i_source += g * (voltages[neighbor] - v_s)

    i_mean = 0.5 * (abs(i_drain) + abs(i_source))
    if i_mean <= 1e-15:
        raise ValueError("Zero current conducted through mesh (electrically disconnected).")

    conservation_err = abs(i_drain - i_source) / i_mean
    r_eq = v_ds / i_mean

    return UnstructuredMeshSolveResult(
        resistance_ohm=r_eq,
        current_A=i_mean,
        v_applied_V=v_ds,
        voltages=voltages,
        iterations=iters,
        i_drain_A=i_drain,
        i_source_A=i_source,
        conservation_error=conservation_err,
    )

