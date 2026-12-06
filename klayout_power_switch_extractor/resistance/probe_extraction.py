"""Marker-defined probe-to-probe passive resistance extraction (SA-002).

Workflow
  1. Read marker shapes (default 9000/0 = A, 9001/0 = B) through the cell
     hierarchy (instance transformations applied by KLayout's recursive iterator).
  2. Bind each probe to exactly one conductor layer: an explicit layer, or the only
     conductor the marker overlaps. Several overlapped conductors are AMBIGUOUS;
     they are never shorted together.
  3. Terminal footprint = exact Boolean intersection of marker and the bound
     conductor. Touching more than one conductor island is refused unless a
     common terminal is explicitly allowed.
  4. Island connectivity through cuts is checked before meshing. If A and B are
     not connected through supported conductors and cuts, the result is OPEN;
     if they would be connected through Contact + Activ/GatPoly it is
     OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH.
  5. Only the islands connected to the probes are meshed. Footprint contours are
     recovered as mesh edges (build_network refinement), and their meshed area is
     checked against the Boolean footprint area.
  6. Sparse P1 FEM, V_A = 1 V, V_B = 0 V, R_eff = (V_A - V_B) / I_A.
     The 1 V is a normalisation. Fields for a physical excitation are obtained by
     linear scaling.

The GDS file is only read.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import math
import time

import numpy as np

from ..geometry.layout_loader import LayoutLoader
from ..geometry.mesh import pya as db, extract_polygon_coordinates
from ..geometry.physical_layout import GeometrySnapshot, PolygonDomain
from ..geometry.contact_footprints import QUANTUM_UM
from .physical_network import ElectrodeGroup, build_network
from .sparse_fem import assemble_network, solve_dirichlet, conservation, environment, _peak_memory_bytes

DEFAULT_PROBE_A = '9000/0'
DEFAULT_PROBE_B = '9001/0'


@dataclass(frozen=True)
class ProbeSpec:
    marker: str = DEFAULT_PROBE_A        # 'layer/datatype' of the marker
    layer: str | None = None             # conductor name in the stack, or None = unambiguous auto binding


class ProbeConfigurationError(ValueError):
    def __init__(self, code, message, details=None):
        super().__init__(f'{code}: {message}')
        self.code = code
        self.details = details or {}


def _ld(text):
    layer, dt = (int(x) for x in str(text).split('/'))
    return layer, dt


def _region_um(polys_um):
    out = db.Region()
    for outer, holes in polys_um:
        p = db.Polygon([db.Point(round(x / QUANTUM_UM), round(y / QUANTUM_UM)) for x, y in outer])
        for h in holes:
            p.insert_hole([db.Point(round(x / QUANTUM_UM), round(y / QUANTUM_UM)) for x, y in h])
        out.insert(p)
    return out


def _um(poly):
    """Polygon (Boolean grid) -> (outer, holes) in um, rounded to 12 decimals.

    The mesh generator keys nodes by coordinates rounded to 12 decimals. Rounding
    here as well makes footprint and landing vertices identical to the mesh nodes,
    so point-in-footprint tests on the boundary are exact (e.g. 3980000 * 1e-5
    = 39.800000000000004 would otherwise miss the node at 39.8)."""
    outer, holes = extract_polygon_coordinates(poly, QUANTUM_UM)
    r = lambda ring: tuple((round(x, 12), round(y, 12)) for x, y in ring)
    return r(outer), tuple(r(h) for h in holes)


def _pieces(region):
    return [_um(p) for p in region.each()]


def _area_um2(region):
    return region.area() * QUANTUM_UM * QUANTUM_UM


class _Layout:
    """Layer regions in a common fine grid (QUANTUM_UM), flattened through hierarchy."""

    def __init__(self, layout_input, cell_name):
        self.loader = layout_input if isinstance(layout_input, LayoutLoader) else LayoutLoader(layout_input)
        self.cell = self.loader.get_cell(cell_name)
        self.dbu = self.loader.dbu
        self.scale = int(round(self.dbu / QUANTUM_UM))
        if abs(self.scale * QUANTUM_UM - self.dbu) > 1e-15:
            raise ValueError(f'DBU {self.dbu} um is not a multiple of the {QUANTUM_UM} um Boolean grid')
        self._cache = {}

    def region(self, gds, merged=True):
        key = (gds, merged)
        if key not in self._cache:
            r = self.loader.get_region(self.cell, *_ld(gds))
            r = r.transformed(db.ICplxTrans(self.scale)) if self.scale != 1 else r
            self._cache[key] = r.merged() if merged else r
        return self._cache[key]

    def islands(self, gds):
        return list(self.region(gds).each())

    def cuts(self, gds):
        return list(self.region(gds, merged=False).each())


def _bbox_overlaps(a, b):
    return a.left < b.right and b.left < a.right and a.bottom < b.top and b.bottom < a.top


class _Islands:
    """Union-find over (layer, island index) through cut shapes."""

    def __init__(self):
        self.parent = {}

    def add(self, k):
        self.parent.setdefault(k, k)

    def find(self, k):
        while self.parent[k] != k:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _hits(cut_poly, islands):
    cr = db.Region(cut_poly)
    cb = cut_poly.bbox()
    return [i for i, isl in enumerate(islands) if _bbox_overlaps(cb, isl.bbox()) and not (cr & db.Region(isl)).is_empty()]


def _connectivity(lay, layers, bridges):
    """layers: {key: gds}; bridges: [(cut_gds, lower_key, upper_key, tag)].
    Returns union-find, island polygons per key, per-cut landing list."""
    uf = _Islands()
    islands = {k: lay.islands(g) for k, g in layers.items()}
    for k, polys in islands.items():
        for i in range(len(polys)):
            uf.add((k, i))
    landings = []
    for cut_gds, lo, up, tag in bridges:
        for cpoly in lay.cuts(cut_gds):
            a = _hits(cpoly, islands[lo]); b = _hits(cpoly, islands[up])
            landings.append(dict(cut=cut_gds, tag=tag, lower=[(lo, i) for i in a], upper=[(up, i) for i in b], poly=cpoly))
            for i in a:
                for j in b:
                    uf.union((lo, i), (up, j))
    return uf, islands, landings


def _bind(lay, stack, spec, name):
    from ..profiles.technology import process_roles, layer_id
    roles = process_roles(stack)                   # SA-009-C1: integer (layer, datatype) identity, not the spelling
    pair = layer_id(spec.marker)
    if pair is None:
        raise ProbeConfigurationError('INVALID_MARKER', f'Probe {name}: marker {spec.marker!r} is not a layer/datatype pair such as 9000/0')
    if pair in roles:
        raise ProbeConfigurationError('MARKER_COLLISION', f'Probe {name}: marker layer {spec.marker} ({pair[0]}/{pair[1]}) is the process layer '
                                      f'{roles[pair]} of profile {stack.profile_id}; draw the terminal on a separate marker layer')
    marker = lay.region(spec.marker)
    if marker.is_empty():
        raise ProbeConfigurationError('MISSING_MARKER', f'Probe {name}: no shapes on marker layer {spec.marker}')
    hits = {}
    for cname, c in stack.conductors.items():
        inter = marker & lay.region(c.gds)
        if not inter.is_empty():
            hits[cname] = inter
    if spec.layer is not None:
        if spec.layer not in stack.conductors:
            raise ProbeConfigurationError('UNKNOWN_LAYER', f'Probe {name}: conductor {spec.layer!r} not in technology stack')
        if spec.layer not in hits:
            raise ProbeConfigurationError('EMPTY_INTERSECTION', f'Probe {name}: marker {spec.marker} does not overlap {spec.layer}',
                                          dict(overlapped_layers=sorted(hits)))
        layer = spec.layer
        binding = 'explicit'
    else:
        if not hits:
            raise ProbeConfigurationError('EMPTY_INTERSECTION', f'Probe {name}: marker {spec.marker} overlaps no conductor of the stack')
        if len(hits) > 1:
            raise ProbeConfigurationError('AMBIGUOUS_LAYER', f'Probe {name}: marker overlaps {sorted(hits)}; select the conductor layer explicitly',
                                          dict(overlapped_layers=sorted(hits)))
        layer = next(iter(hits))
        binding = 'automatic (only overlapped conductor)'
    footprint = hits[layer]
    islands = lay.islands(stack.conductors[layer].gds)
    touched = [i for i, isl in enumerate(islands) if not (footprint & db.Region(isl)).is_empty()]
    markers = len(list(marker.each()))
    return dict(name=name, marker=spec.marker, layer=layer, gds=stack.conductors[layer].gds, binding=binding,
                footprint=footprint, islands=touched, marker_shapes=markers,
                overlapped_layers=sorted(hits), footprint_area_um2=_area_um2(footprint),
                marker_area_um2=_area_um2(marker))


def extract_probe_resistance(layout_input, stack, probe_a=ProbeSpec(DEFAULT_PROBE_A), probe_b=ProbeSpec(DEFAULT_PROBE_B), *,
                             cell_name=None, mesh_size_um=0.5, method='direct', allow_common_terminal=False,
                             excitation=None, keep_fields=False, diagnostic_on_mismatch=False):
    """Return a result dict. Configuration problems are reported as status codes,
    not exceptions, so the UI can show them. excitation: None, {'current_a': I} or
    {'voltage_v': V} for scaled physical fields (the resistance does not depend on it).

    SA-008 (F-C2): the meshed equipotential patch of each probe must conform to the drawn footprint
    (resistance.footprint_conformity). Otherwise status FOOTPRINT_MISMATCH / FOOTPRINT_TOPOLOGY, no
    'resistance' and no field; with diagnostic_on_mismatch=True the solve still runs and its values are
    returned only under result['diagnostic_only'] (labelled NOT VALID)."""
    t_start = time.perf_counter()
    timings = {}
    result = dict(schema='peoc.probe_extraction/1', status=None, diagnostics=[], warnings=[])
    try:
        t0 = time.perf_counter()
        lay = _Layout(layout_input, cell_name)
        file = lay.loader.file_path
        result['layout'] = dict(path=str(file) if file else None,
                                sha256=hashlib.sha256(Path(file).read_bytes()).hexdigest() if file else None,
                                cell=lay.cell.name, dbu_um=lay.dbu, hierarchy='flattened read-only via recursive shape iterator')
        result['technology'] = dict(profile_id=stack.profile_id, classification=stack.classification, value_set=stack.value_set,
                                    conductors={n: dict(gds=c.gds, sheet_resistance_ohm_sq=c.sheet_resistance_ohm_sq, thickness_um=c.thickness_um, source=c.source) for n, c in stack.conductors.items()},
                                    cuts={n: dict(gds=k.gds, lower=k.lower, upper=k.upper, resistance_ohm=k.resistance_ohm, source=k.source) for n, k in stack.cuts.items()},
                                    provenance={k: v for k, v in stack.provenance.items()})
        if stack.classification == 'ILLUSTRATIVE':
            result['warnings'].append(f'ILLUSTRATIVE technology values ({stack.provenance.get("note")}); result is a geometry/workflow test, not a physical extraction.')
        elif stack.classification not in ('CANONICAL', 'CANONICAL_VERIFIED'):    # SA-009: label by the actual validation state
            result['warnings'].append(f'{stack.classification} technology profile {stack.profile_id}: values are not verified by this project; '
                                      'the result is only as good as the profile.')
        result['configuration'] = dict(probe_a=asdict(probe_a), probe_b=asdict(probe_b), mesh_size_um=mesh_size_um, method=method,
                                       allow_common_terminal=allow_common_terminal, normalisation=dict(V_A=1.0, V_B=0.0),
                                       excitation=excitation)
        a = _bind(lay, stack, probe_a, 'A'); b = _bind(lay, stack, probe_b, 'B')
        for p in (a, b):
            if len(p['islands']) > 1 and not allow_common_terminal:
                raise ProbeConfigurationError('MULTIPLE_ISLANDS', f"Probe {p['name']}: footprint touches {len(p['islands'])} disconnected {p['layer']} islands; "
                                              'confirm an intentional common terminal (allow_common_terminal=True)', dict(islands=p['islands']))
            if p['marker_shapes'] > 1:
                result['warnings'].append(f"Probe {p['name']}: {p['marker_shapes']} marker shapes are merged into one ideal terminal.")
        if a['layer'] == b['layer'] and not (a['footprint'] & b['footprint']).is_empty():
            raise ProbeConfigurationError('CONFLICTING_TERMINALS', 'Probe A and B footprints overlap on the same conductor')
        if not (lay.region(probe_a.marker) & lay.region(probe_b.marker)).is_empty():
            result['warnings'].append('Marker A and marker B overlap in XY (allowed only because they are bound to different layers).')
        result['probes'] = {p['name']: {k: v for k, v in p.items() if k not in ('footprint',)} for p in (a, b)}
        timings['read_and_bind_s'] = time.perf_counter() - t0

        # --- connectivity through supported conductors and cuts, before meshing
        t0 = time.perf_counter()
        layers = {n: c.gds for n, c in stack.conductors.items()}
        bridges = [(k.gds, k.lower, k.upper, n) for n, k in stack.cuts.items()]
        uf, islands, landings = _connectivity(lay, layers, bridges)
        ca = {uf.find((a['layer'], i)) for i in a['islands']}
        cb = {uf.find((b['layer'], i)) for i in b['islands']}
        timings['connectivity_s'] = time.perf_counter() - t0
        component_keys = {k for k in uf.parent if uf.find(k) in ca}
        result['connectivity'] = dict(
            same_island=bool(a['layer'] == b['layer'] and set(a['islands']) & set(b['islands'])),
            islands_in_probe_component=len(component_keys),
            islands_total=len(uf.parent),
            cuts_total=len(landings),
            dangling_cuts=sum(1 for l in landings if not l['lower'] or not l['upper']))
        if not ca & cb:
            status = 'OPEN'
            message = 'No path between A and B through the supported conductors and cuts.'
            if stack.semiconductor and stack.semiconductor_cuts:
                semi_layers = dict(layers, **{f'semi:{n}': g for n, g in stack.semiconductor.items()})
                lowest = next(iter(stack.conductors))
                semi_bridges = bridges + [(g, f'semi:{s}', lowest, n) for n, g in stack.semiconductor_cuts.items() for s in stack.semiconductor]
                uf2, _, _ = _connectivity(lay, semi_layers, semi_bridges)
                if {uf2.find((a['layer'], i)) for i in a['islands']} & {uf2.find((b['layer'], i)) for i in b['islands']}:
                    status = 'OPEN_UNSUPPORTED_SEMICONDUCTOR_PATH'
                    message = ('The passive network is open, but A and B are connected through Contact and a semiconductor layer '
                               f'({", ".join(stack.semiconductor)}): diffusion, a MOS channel or poly. Not supported by the passive solver.')
            result['status'] = status
            result['diagnostics'].append(message)
            return _finish(result, timings, t_start)

        # --- restrict to the probe component and mesh
        t0 = time.perf_counter()
        domains = []
        for key in sorted(component_keys):
            lname, i = key
            outer, holes = _um(islands[lname][i])
            domains.append(PolygonDomain(layers[lname], f'{layers[lname]}:{i}', outer, holes))
        cuts = []
        for idx, l in enumerate(landings):
            if l['lower'] and l['upper'] and uf.find(l['lower'][0]) in ca:
                outer, holes = _um(l['poly'])
                cuts.append(PolygonDomain(l['cut'], f"{l['cut']}:{idx}", outer, holes))
        snap = GeometrySnapshot(tuple(domains), tuple(cuts), dict(source='GDS' if file else 'KLayout_database', cell=lay.cell.name,
                                dbu_um=lay.dbu, gds_sha256=result['layout']['sha256'], units='um', warnings=[]))
        electrical = stack.electrical()
        electrical['bridges'] = [br for br in electrical['bridges'] if any(c.layer == br['cut'] for c in cuts)]
        ea = ElectrodeGroup(a['gds'], tuple(_pieces(a['footprint'])), 'A')
        eb = ElectrodeGroup(b['gds'], tuple(_pieces(b['footprint'])), 'B')
        network = build_network(snap, electrical, eb, ea, mesh_size_um)  # source=B (0 V), drain=A (1 V)
        timings['mesh_s'] = time.perf_counter() - t0
        if network.source == network.drain:
            result['status'] = 'SHORT'
            result['diagnostics'].append('A and B footprints are joined by ideal equipotential patches (e.g. one via landing touches both).')
            return _finish(result, timings, t_start)

        system = assemble_network(network)
        timings['assembly_s'] = system.assembly_s
        ia_idx, ib_idx = system.index[network.drain], system.index[network.source]
        from . import footprint_conformity as fpc
        conf = fpc.check(system, {p['name']: dict(row=idx, layer=p['gds'], layer_name=p['layer'], pieces=_pieces(p['footprint']))
                                  for idx, p in ((ia_idx, a), (ib_idx, b))}, fpc.landing_patches(network, system))
        result['footprint_conformity'] = conf
        mismatch = conf['status'] != fpc.STATUS_OK
        if mismatch:
            result['status'] = conf['status']
            result['diagnostics'].append(fpc.message(conf, lambda n: f'probe {n}'))
            if not diagnostic_on_mismatch:
                return _finish(result, timings, t_start)
        sol = solve_dirichlet(system.matrix, {'A': ([ia_idx], 1.0), 'B': ([ib_idx], 0.0)}, method=method)
        timings.update({f'{k}_s': v for k, v in sol.timings_s.items() if k != 'factor_nnz'})
        result['numerics'] = dict(method=sol.method, converged=sol.converged, iterations=sol.iterations,
                                  relative_residual=sol.relative_residual, matrix_dim=int(system.matrix.shape[0]),
                                  matrix_nnz=int(system.matrix.nnz), reduced_dim=sol.n_free, reduced_nnz=sol.nnz_reduced,
                                  triangles=int(sum(len(b['tri']) for b in system.element_blocks)),
                                  vias=len(system.lumped), floating_nodes=sol.floating_nodes,
                                  floating_components=sol.floating_components, peak_memory_bytes=sol.peak_memory_bytes,
                                  factor_nnz=int(sol.timings_s['factor_nnz']) if 'factor_nnz' in sol.timings_s else None)
        if sol.status != 'SOLVED':
            result['status'] = 'NOT_CONVERGED' if sol.status == 'NOT_CONVERGED' else sol.status
            result['diagnostics'].append(f'Linear solve status {sol.status}.')
            return _finish(result, timings, t_start)
        ia = sol.terminal_currents['A']
        cons = conservation(system, sol, {'A': [ia_idx], 'B': [ib_idx]})
        p_term = 1.0 * ia
        cons['p_terminal_w'] = p_term
        cons['power_balance_relative'] = abs(cons['p_metal_w'] + cons['p_vias_w'] - p_term) / p_term
        result['conservation'] = cons
        result['footprint_check'] = _footprint_check(system, {'A': (ia_idx, a), 'B': (ib_idx, b)})
        r_eff = 1.0 / ia
        result['resistance'] = dict(R_eff_ohm=r_eff, I_A_at_1V_A=ia, I_B_at_1V_A=sol.terminal_currents['B'],
                                    definition='R_eff = (V_A - V_B) / I_A with V_A = 1 V, V_B = 0 V (normalisation)')
        scale = 1.0
        if excitation:
            if 'current_a' in excitation:
                scale = float(excitation['current_a']) / ia
            elif 'voltage_v' in excitation:
                scale = float(excitation['voltage_v'])
            result['physical_excitation'] = dict(excitation, scale=scale, V_AB_v=scale, I_A_a=scale * ia,
                                                 power_w=scale * scale * p_term)
        result['fields'] = _field_summary(system, sol, stack, scale, keep_fields)
        if keep_fields:
            from .field_analysis import FieldSolution
            if not excitation:
                exc = dict(kind='normalised', V_AB_v=1.0, note='1 V numerical normalisation: not a physical excitation')
            elif 'current_a' in excitation:
                exc = dict(kind='current', I_A_a=float(excitation['current_a']), V_AB_v=scale, scale_from_1V=scale)
            else:
                exc = dict(kind='voltage', V_AB_v=float(excitation['voltage_v']), scale_from_1V=scale)
            result['_field'] = FieldSolution(network, system, sol.potentials * scale, stack, 'passive_linear', exc,
                                             {'A': ia_idx, 'B': ib_idx},
                                             dict(mode='PASSIVE', scaling='linear scaling of the 1 V solution (linear operator, fixed '
                                                  'material values at the reference temperature)' if excitation else None,
                                                  gds_sha256=result['layout']['sha256'], mesh_size_um=mesh_size_um,
                                                  net_names={'A': 'A-B net'}))
        if mismatch:                          # diagnostic-only: never a quantitative result
            diag = {k: result.pop(k) for k in ('resistance', 'fields', 'physical_excitation', '_field') if k in result}
            diag['label'] = 'NOT VALID: terminal footprint not represented by the mesh (diagnostic only, not a result)'
            result['diagnostic_only'] = diag
            return _finish(result, timings, t_start)
        result['status'] = 'OK'
        if result['connectivity']['same_island']:
            result['diagnostics'].append('A and B lie on the same conductor island.')
        return _finish(result, timings, t_start)
    except ProbeConfigurationError as exc:
        result['status'] = exc.code
        result['diagnostics'].append(str(exc))
        if exc.details:
            result['diagnostic_details'] = exc.details
        return _finish(result, timings, t_start)
    except (ValueError, ArithmeticError) as exc:  # geometry/mesh/solver refusal from the reused core
        result['status'] = 'GEOMETRY_OR_SOLVER_ERROR'
        result['diagnostics'].append(f'{type(exc).__name__}: {exc}')
        return _finish(result, timings, t_start)


def _footprint_check(system, terminals):
    out = {}
    for name, (idx, probe) in terminals.items():
        area = 0.0
        for blk in system.element_blocks:
            if blk['layer'] != probe['gds']:
                continue
            m = blk['map'][blk['tri']]
            area += float(blk['area'][(m == idx).all(axis=1)].sum())
        exact = probe['footprint_area_um2']
        out[name] = dict(boolean_area_um2=exact, meshed_area_um2=area, relative_difference=abs(area - exact) / exact)
    return out


def _field_summary(system, sol, stack, scale, keep):
    v = np.where(sol.active, sol.potentials, 0.0) * scale
    by_layer = {}
    blocks = []
    for blk in system.element_blocks:
        ve = v[blk['map']][blk['tri']]
        gx = np.einsum('ij,ij->i', blk['bx'], ve); gy = np.einsum('ij,ij->i', blk['by'], ve)
        kx, ky = -gx / blk['sheet_rho'], -gy / blk['sheet_rho']
        kmag = np.hypot(kx, ky)  # A/um
        cond = stack.conductor_by_gds(blk['layer'])
        entry = by_layer.setdefault(cond.name if cond else blk['layer'], dict(max_sheet_current_mA_per_um=0.0, thickness_um=cond.thickness_um if cond else None))
        entry['max_sheet_current_mA_per_um'] = max(entry['max_sheet_current_mA_per_um'], float(kmag.max(initial=0.0)) * 1e3)
        if keep:
            blocks.append(dict(layer=blk['layer'], nodes_um=blk['xy'], triangles=blk['tri'], potential_v=v[blk['map']],
                               sheet_current_a_per_um=np.stack([kx, ky], axis=1)))
    for entry in by_layer.values():
        t = entry['thickness_um']
        entry['max_current_density_MA_per_cm2'] = None if not t else entry['max_sheet_current_mA_per_um'] * 1e-3 / t * 1e8 / 1e6
    via_currents = []
    for i, j, g, rec in system.lumped:
        via_currents.append(abs(g * (v[i] - v[j])))
    out = dict(scale_applied=scale, per_layer=by_layer,
               max_via_current_mA=float(max(via_currents) * 1e3) if via_currents else None,
               note='Peak values of a P1 field are mesh dependent near corners; EM limits apply with width conditions (see profile).')
    if keep:
        out['blocks'] = blocks
    return out


def _finish(result, timings, t_start):
    timings['total_s'] = time.perf_counter() - t_start
    result['timings'] = timings
    result['environment'] = environment()
    result['peak_memory_bytes'] = _peak_memory_bytes()
    return result


def to_json(result, path=None):
    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items() if k != 'blocks' and not str(k).startswith('_')}
        if isinstance(o, (list, tuple)):
            return [clean(x) for x in o]
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, float) and not math.isfinite(o):
            return str(o)
        return o
    text = json.dumps(clean(result), indent=2)
    if path:
        Path(path).write_text(text, encoding='utf8')
    return text
