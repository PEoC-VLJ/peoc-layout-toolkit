"""Consistent sheet-resistance perturbation of an assembled production system (SA-013 adjoint verification).

The pilot's first FD re-solves replaced only the solver operator; the post-solve audit (passive power) and the field object
read `sheet_rho` from the element blocks, which were left unperturbed, so the conservation audit failed by construction.
`perturbed_sheet` scales a layer's sheet resistance everywhere the production code reads it:
  - element_blocks[k]['sheet_rho']  (passive power audit, FieldSolution: K, J, P, energy)
  - system.matrix                    (assembled operator)
  - problem.reduction                (FullOperator used by the partitioned Newton solve and the recovered-KCL audit)
and restores the original objects afterwards. The operator change is exact: K(f) = K + (1/f - 1) * G_layer, where G_layer
is the sum of the element matrices of the layer's blocks (G proportional to 1/rho_s). Geometry, mesh, node maps, vias,
devices and solver tolerances are untouched. Experimental (SA-013); not used by any production path.
"""
from __future__ import annotations

import contextlib

import numpy as np
import scipy.sparse as sp


def block_matrix(blk, n):
    """Assembled conductance matrix (n x n, CSR) of one element block at its current sheet resistance."""
    bx, by, area = blk['bx'], blk['by'], blk['area']
    ge = (area / float(blk['sheet_rho']))[:, None, None] * (bx[:, :, None] * bx[:, None, :] + by[:, :, None] * by[:, None, :])
    loc = blk['map'][blk['tri']]
    r = np.repeat(loc, 3, axis=1).ravel(); c = np.tile(loc, (1, 3)).ravel()
    m = sp.coo_matrix((ge.ravel(), (r, c)), shape=(n, n)).tocsr()
    m.sum_duplicates()
    return m


def layer_matrix(system, layer):
    n = system.matrix.shape[0]
    blocks = [b for b in system.element_blocks if str(b['layer']) == str(layer)]
    if not blocks:
        raise ValueError(f'no element block on layer {layer}')
    return sum(block_matrix(b, n) for b in blocks).tocsr(), len(blocks)


@contextlib.contextmanager
def perturbed_sheet(problem, system, layer, factor):
    """Scale the sheet resistance of every element block on `layer` by `factor` (> 0) consistently (see module doc).
    Yields a dict with the perturbed operator and bookkeeping; restores blocks, system.matrix and problem.reduction."""
    from klayout_power_switch_extractor.resistance.partitioned_newton import FullOperator
    if not (factor > 0 and np.isfinite(factor)):
        raise ValueError('factor must be finite and > 0')
    red0 = problem.reduction
    mat0 = system.matrix
    K0 = red0.matrix.tocsr()
    if K0.shape != mat0.shape or abs(K0 - mat0).max() > 1e-9 * max(abs(mat0).max(), 1.0):
        raise RuntimeError('problem.reduction.matrix is not the assembled system matrix; perturbation would be inconsistent')
    G, nblk = layer_matrix(system, layer)
    K1 = (K0 + (1.0 / factor - 1.0) * G).tocsr()
    blocks = [b for b in system.element_blocks if str(b['layer']) == str(layer)]
    rho0 = [b['sheet_rho'] for b in blocks]
    try:
        for b in blocks:
            b['sheet_rho'] = b['sheet_rho'] * factor
        system.matrix = K1
        problem.reduction = FullOperator(K1, dict(red0.port_index))
        yield dict(layer=str(layer), factor=float(factor), blocks=nblk, operator=K1, G_layer=G,
                   check=float(abs(K1 - sum(block_matrix(b, K1.shape[0]) for b in system.element_blocks)
                                   - _lumped_matrix(system, K1.shape[0])).max()))
    finally:
        for b, r in zip(blocks, rho0):
            b['sheet_rho'] = r
        system.matrix = mat0
        problem.reduction = red0


def _lumped_matrix(system, n):
    r, c, v = [], [], []
    for i, j, g, _ in system.lumped:
        r += [i, j, i, j]; c += [i, j, j, i]; v += [g, g, -g, -g]
    m = sp.coo_matrix((v, (r, c)), shape=(n, n)).tocsr()
    m.sum_duplicates()
    return m
