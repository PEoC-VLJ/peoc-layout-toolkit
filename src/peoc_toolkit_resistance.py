"""Pure-Python DC sheet conductor solver for PEoC v0.1.6.

Educational single-sheet finite-volume resistor grid, NOT KLayout PEX and NOT FEM.
Terminal side electrodes impose equipotential boundary nodes at 1 V and 0 V.
No transistor, vertical contacts, vias, thermal, AC, 3D current crowding, or calibration.
No SciPy/Numpy runtime dependency. Geometry sampling via klayout.db.Region.area.
"""
from collections import deque
from math import ceil, hypot, isfinite, sqrt
import csv
import json
from pathlib import Path

MAX_NODES = 5000


def validate_physics(rho_ohm_m, thickness_um, voltage=1.0):
    rho, thick, v = float(rho_ohm_m), float(thickness_um), float(voltage)
    if not all(isfinite(x) for x in (rho, thick, v)) or rho <= 0 or thick <= 0 or v <= 0:
        raise ValueError('Resistivity, thickness, and applied voltage must be finite and positive.')
    return rho, thick, v


def grid_from_mask(mask, step_um=1., origin_um=(0., 0.)):
    """`mask[y][x]` bool. Exact grid model independent of physical geometry source."""
    if not mask or not mask[0] or any(len(row) != len(mask[0]) for row in mask):
        raise ValueError('Mask must be a non-empty rectangular grid.')
    return {'mask': [[bool(x) for x in row] for row in mask],
            'step_um': float(step_um), 'origin_um': tuple(origin_um)}


def rasterize_klayout(db, layout, cell, layer_id, target_cells=36, coverage=0.5):
    """Flatten selected conductor to Region and sample area coverage in square pixels.

    Pixel threshold is explicitly approximate; narrow wires may be lost. Uses
    Region.area(Box), documented by KLayout, avoiding a third-party rasterizer.
    """
    try:
        layer, datatype = (int(part) for part in str(layer_id).split('/'))
    except Exception as exc:
        raise ValueError('Layer must have the form number/datatype, e.g. 34/0.') from exc
    index = None
    for idx in layout.layer_indexes():
        info = layout.get_info(idx)
        if int(info.layer) == layer and int(info.datatype) == datatype:
            index = idx
            break
    if index is None or cell.begin_shapes_rec(index).at_end():
        raise ValueError('No geometry in selected conductor layer ' + layer_id)
    region = db.Region(cell.begin_shapes_rec(index))
    box = region.bbox()
    width, height = box.right - box.left, box.top - box.bottom
    if width <= 0 or height <= 0:
        raise ValueError('Selected metal geometry has zero area.')
    target_cells = max(12, min(70, int(target_cells)))
    step = max(1, int(ceil(max(width, height) / target_cells)))
    nx, ny = int(ceil(width / step)), int(ceil(height / step))
    if nx * ny > MAX_NODES * 2:
        raise ValueError('Too many grid pixels. Reduce resolution.')
    mask = []
    for j in range(ny):
        row = []
        y0 = box.bottom + j * step
        for i in range(nx):
            x0 = box.left + i * step
            area = region.area(db.Box(x0, y0, x0 + step, y0 + step))
            row.append(area >= coverage * step * step)
        mask.append(row)
    dbu = float(layout.dbu)  # micron / integer database unit
    return grid_from_mask(mask, step * dbu,
                          (box.left * dbu, box.bottom * dbu))


def _boundary(mask, which):
    coordinates = [(x, y) for y, row in enumerate(mask) for x, filled in enumerate(row) if filled]
    if not coordinates:
        raise ValueError('No occupied pixels; try increasing mesh resolution.')
    if which == 'left':
        extreme = min(x for x, y in coordinates)
        return {p for p in coordinates if p[0] == extreme}
    if which == 'right':
        extreme = max(x for x, y in coordinates)
        return {p for p in coordinates if p[0] == extreme}
    if which == 'bottom':
        extreme = min(y for x, y in coordinates)
        return {p for p in coordinates if p[1] == extreme}
    if which == 'top':
        extreme = max(y for x, y in coordinates)
        return {p for p in coordinates if p[1] == extreme}
    raise ValueError('Electrode must be left, right, top or bottom.')


def _cg_solve(free, neighbours, fixed, rtol=1e-9, max_iter=5000):
    """Jacobi-preconditioned Conjugate Gradient on weighted graph Laplacian."""
    lookup = {node: i for i, node in enumerate(free)}
    n = len(free)
    if not n:
        return {}, 0
    diag, off, rhs = [], [], []
    for p in free:
        ns = neighbours[p]
        diag.append(len(ns))
        off.append([lookup[q] for q in ns if q in lookup])
        rhs.append(sum(fixed[q] for q in ns if q in fixed))
    def matvec(x):
        return [diag[i] * x[i] - sum(x[j] for j in off[i]) for i in range(n)]
    x = [0.5] * n
    ax = matvec(x)
    r = [rhs[i] - ax[i] for i in range(n)]
    z = [r[i] / diag[i] for i in range(n)]
    p = z[:]
    rz = sum(r[i] * z[i] for i in range(n))
    base = max(sqrt(sum(b*b for b in rhs)), 1.)
    for iteration in range(1, max_iter+1):
        if sqrt(sum(v*v for v in r)) <= rtol * base:
            return dict(zip(free, x)), iteration-1
        ap = matvec(p)
        pap = sum(p[i] * ap[i] for i in range(n))
        if pap <= 0:
            raise ArithmeticError('DC solver lost positive definiteness.')
        alpha = rz / pap
        x = [x[i] + alpha * p[i] for i in range(n)]
        r = [r[i] - alpha * ap[i] for i in range(n)]
        z = [r[i] / diag[i] for i in range(n)]
        next_rz = sum(r[i] * z[i] for i in range(n))
        beta = next_rz / rz if rz else 0
        p = [z[i] + beta * p[i] for i in range(n)]
        rz = next_rz
    raise ArithmeticError('DC solver did not converge. Try a coarser mesh.')


def solve_sheet(grid, resistivity_ohm_m, thickness_um, positive='left', negative='right', voltage=1.0):
    rho, thick, vapp = validate_physics(resistivity_ohm_m, thickness_um, voltage)
    mask = grid['mask']
    step_um = float(grid['step_um'])
    if step_um <= 0:
        raise ValueError('Grid pixel width must be positive.')
    coords = {(x, y) for y, row in enumerate(mask) for x, occupied in enumerate(row) if occupied}
    if len(coords) > MAX_NODES:
        raise ValueError('Grid too large for the built-in solver (max 5000 occupied pixels).')
    if len(coords) < 3:
        raise ValueError('Too few occupied pixels to solve.')
    pos, neg = _boundary(mask, positive), _boundary(mask, negative)
    if pos & neg:
        raise ValueError('Source and sink electrodes overlap. Use a different pair of sides.')
    neighbours = {}
    for x, y in coords:
        neighbours[(x, y)] = [q for q in ((x-1,y), (x+1,y), (x,y-1), (x,y+1)) if q in coords]
    reached = set(pos)
    queue = deque(pos)
    while queue:
        for q in neighbours[queue.popleft()]:
            if q not in reached:
                reached.add(q)
                queue.append(q)
    active_pos = pos & reached
    active_neg = neg & reached
    if not active_neg:
        raise ValueError('Open circuit: no metal path between the two electrodes.')
    # Only the component connected to the positive electrodes is energized.
    # If there are disconnected negative electrodes, those islands are left unpowered.
    fixed = {p: vapp for p in active_pos}
    fixed.update({p: 0. for p in active_neg})
    free = sorted(reached - set(fixed))
    solution, iterations = _cg_solve(free, neighbours, fixed)
    volts = {**fixed, **solution}
    sheet_g = (thick * 1.e-6) / rho
    current = sum(sheet_g * (vapp - volts[q])
                  for node in active_pos for q in neighbours[node] if q in volts and q not in active_pos)
    if current <= 0:
        raise ValueError('No current between electrodes.')
    power = sum(sheet_g * (volts[p] - volts[q])**2
                for p in reached for q in neighbours[p] if p < q)
    jmap = {}
    spacing_m = step_um * 1e-6
    for x, y in reached:
        p = (x, y)
        def grad(axis):
            plus, minus = ((x+1, y), (x-1, y)) if axis == 0 else ((x, y+1), (x, y-1))
            if plus in volts and minus in volts:
                return (volts[plus] - volts[minus]) / (2*spacing_m)
            if plus in volts:
                return (volts[plus] - volts[p]) / spacing_m
            if minus in volts:
                return (volts[p] - volts[minus]) / spacing_m
            return 0.0
        jmap[p] = hypot(grad(0), grad(1)) / rho
    return {
        'schema': 1, 'solver': 'DC 2D square-pixel resistor network, finite volume',
        'sheet_resistance_ohm_per_square': rho / (thick * 1e-6),
        'resistivity_ohm_m': rho, 'thickness_um': thick,
        'voltage_applied_V': vapp, 'total_current_A': current,
        'resistance_ohm': vapp / current, 'power_W': power,
        'power_IV_W': vapp * current, 'iterations': iterations,
        'positive':positive, 'negative':negative, 'nodes':len(reached),
        'pixel_um':step_um, 'origin_um':list(grid['origin_um']),
        'voltages_V':volts, 'current_density_A_per_m2':jmap,
        'mask':mask,
        'notes': ['Single metal only. No vias, devices, contact resistance, thermal or AC effects.',
                  'Pixel discretization and edge electrodes are approximations.',
                  'Current density is in-plane thickness-averaged; mesh convergence required.']
    }


def result_serializable(result):
    compact = {key: val for key, val in result.items()
               if key not in ('voltages_V', 'current_density_A_per_m2')}
    compact['field'] = [
        {'x': x, 'y': y, 'V': v,
         'J_A_per_m2': result['current_density_A_per_m2'].get((x,y), 0.)}
        for (x, y), v in sorted(result['voltages_V'].items())
    ]
    return compact


def save_results(result, directory, prefix='PEoC_sheet_DC'):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    doc = result_serializable(result)
    path = directory / (prefix + '.json')
    path.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    csv_path = directory / (prefix + '.csv')
    with csv_path.open('w', encoding='utf-8', newline='') as fp:
        writer = csv.writer(fp)
        writer.writerow(['x_um','y_um','voltage_V','J_A_per_m2'])
        ox, oy = result['origin_um']
        step = result['pixel_um']
        for point in doc['field']:
            writer.writerow([ox+(point['x']+0.5)*step, oy+(point['y']+0.5)*step,
                             point['V'], point['J_A_per_m2']])
    return path, csv_path
