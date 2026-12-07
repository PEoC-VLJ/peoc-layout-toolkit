"""Reusable common-mesh passive operator on real layout geometry (SA-011 Checkpoint 2).

Separation of the physical operator from pair-specific excitation
    The production network (resistance.physical_network.build_network) receives the two probe electrodes before
    meshing: their footprints seed the mesh AND are contracted into single nodes. The explorer needs one operator
    for a whole declared candidate set, so this adapter reproduces build_network step by step with one difference:
    candidate footprints are refinement regions only (every candidate is its own refinement group 'el:<stable_id>',
    exactly like a production electrode) and are NOT contracted. Their node sets are recorded instead and the
    pair-specific equipotential constraint is imposed per query. Permanent physical constraints are kept unchanged:
    every via cut landing is an ideal equipotential patch on each layer (contracted, as in production) joined by one
    lumped cut resistance. The mesher, the element assembly and the solver are the production modules, unchanged.

    Equivalence check (P3): with the candidate list [B, A] the adapter receives the same domains, cuts, refinement
    regions and groups in the same order as the production call build_network(snapshot, electrical, B, A, h), so the
    mesh is identical and R must agree to round-off. With more candidates the mesh changes (other footprints seed
    it); that difference is a discretisation effect and is reported separately.

Domain
    Every conductor island of the supported stack in the selected cell (hierarchy flattened by KLayout's recursive
    shape iterator, instance transforms applied) is classified into electrical connected components through the
    stack's cuts. The operator contains every component that holds at least one valid candidate. Components without
    a candidate carry no current in any pair query (no injection, no coupling) and are listed, not meshed. The search
    ROI never crops this domain.

Identity
    identity() hashes the source GDS bytes, cell, profile digest and value set, the electrical values, mesh settings,
    candidate footprints and the code of the assembly path. A cached model is reused only when the stored identity is
    equal to the requested one and the GDS file still has the recorded hash; otherwise StaleOperator is raised.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import pickle
import time
from pathlib import Path

import numpy as np

from ..geometry.contact_footprints import QUANTUM_UM, intersections, region
from ..geometry.mesh import MeshGenerator2D, pya as db
from ..geometry.physical_layout import GeometrySnapshot, PolygonDomain
from ..resistance import physical_network as pn
from ..resistance.probe_extraction import _Layout, _connectivity, _pieces, _um, _region_um
from ..resistance.sparse_fem import assemble_network
from .contract import Candidate, ContractError

ROOT = Path(__file__).resolve().parents[2]
CODE_FILES = ('klayout_power_switch_extractor/explorer/assembly.py',
              'klayout_power_switch_extractor/resistance/physical_network.py',
              'klayout_power_switch_extractor/resistance/sparse_fem.py',
              'klayout_power_switch_extractor/geometry/mesh.py',
              'klayout_power_switch_extractor/geometry/conforming.py',
              'klayout_power_switch_extractor/geometry/contact_footprints.py')


class StaleOperator(RuntimeError):
    """A cached operator does not match the requested identity or its source changed."""


def code_digest():
    h = hashlib.sha256()
    for rel in CODE_FILES:
        h.update(rel.encode()); h.update((ROOT / rel).read_bytes())
    return h.hexdigest()


def gds_key(layer):
    return f'{int(layer[0])}/{int(layer[1])}'


def layer_tuple(gds):
    a, b = str(gds).split('/')
    return int(a), int(b)


# ================================================================================================ layout scope
class LayoutScope:
    """Read-only view of one cell of a GDS file with one technology stack."""

    def __init__(self, path, stack, cell=None):
        self.path = Path(path)
        self.sha256 = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.stack = stack
        self.lay = _Layout(str(self.path), cell)
        self.cell_name = self.lay.cell.name
        self.layers = {n: c.gds for n, c in stack.conductors.items()}
        self.bridges = [(k.gds, k.lower, k.upper, n) for n, k in stack.cuts.items()]
        self._conn = None

    def name_of(self, gds):
        for n, g in self.layers.items():
            if g == gds:
                return n
        return None

    def conductor_region(self, gds):
        return self.lay.region(gds)

    def connectivity(self):
        if self._conn is None:
            self._conn = _connectivity(self.lay, self.layers, self.bridges)
        return self._conn

    def hierarchy(self):
        cell = self.lay.cell
        layout = self.lay.loader.layout
        insts = 0
        it = db.RecursiveInstanceIterator(layout, cell) if hasattr(db, 'RecursiveInstanceIterator') else None
        if it is not None:
            while not it.at_end():
                insts += 1; it.next()
        return dict(cell=self.cell_name, child_cells=int(cell.child_cells()), instances_recursive=insts,
                    dbu_um=self.lay.dbu, flattening='KLayout recursive shape iterator (instance transforms applied)')

    def texts(self, gds):
        """Text labels on one layer through the hierarchy, in top-cell um (instance transforms applied)."""
        layout = self.lay.loader.layout
        li = layout.find_layer(*layer_tuple(gds))
        if li is None:
            return []
        out = []
        it = self.lay.cell.begin_shapes_rec(li)
        while not it.at_end():
            sh = it.shape()
            if sh.is_text():
                t = sh.text.transformed(it.trans())
                out.append((t.string, t.x * self.lay.dbu, t.y * self.lay.dbu))
            it.next()
        return out

    def provenance(self):
        return dict(path=self.path.name, sha256=self.sha256, cell=self.cell_name, dbu_um=self.lay.dbu,
                    profile_id=self.stack.profile_id, classification=self.stack.classification,
                    value_set=self.stack.value_set, profile_digest=self.stack.provenance.get('profile_digest'))


# ================================================================================================ candidates on layout
def candidate_region(cand: Candidate):
    return region(list(cand.footprint))


@dataclass
class BoundCandidate:
    cand: Candidate
    gds: str
    layer_name: str | None
    pieces: tuple                       # footprint AND conductor, (outer, holes) in um
    islands: tuple                      # (layer_name, island index)
    component: object | None
    status: str                         # VALID | INVALID | INACCESSIBLE
    reason: str = ''
    area_um2: float = 0.0
    rows: np.ndarray | None = None      # operator rows (after via-landing contraction), set by the model
    conformity: dict | None = None


def bind(scope: LayoutScope, cands, allow_common_terminal=False):
    uf, islands, _ = scope.connectivity()
    out = []
    for c in cands:
        gds = gds_key(c.layer)
        lname = scope.name_of(gds)
        if lname is None:
            out.append(BoundCandidate(c, gds, None, (), (), None, 'INVALID',
                                      f'layer {gds} is not a conductor of profile {scope.stack.profile_id}'))
            continue
        fp = candidate_region(c)
        inter = fp & scope.conductor_region(gds)
        if inter.is_empty():
            out.append(BoundCandidate(c, gds, lname, (), (), None, 'INVALID', 'footprint does not overlap its conductor'))
            continue
        touched = tuple((lname, i) for i, isl in enumerate(islands[lname]) if not (inter & db.Region(isl)).is_empty())
        comps = {uf.find(k) for k in touched}
        area = inter.area() * QUANTUM_UM * QUANTUM_UM
        if len(touched) > 1 and not allow_common_terminal:
            out.append(BoundCandidate(c, gds, lname, tuple(_pieces(inter)), touched, None, 'INVALID',
                                      f'footprint touches {len(touched)} islands (ambiguous terminal)', area))
            continue
        if len(comps) != 1:
            out.append(BoundCandidate(c, gds, lname, tuple(_pieces(inter)), touched, None, 'INVALID',
                                      'footprint spans several electrical components', area))
            continue
        status = 'VALID' if c.accessible else 'INACCESSIBLE'
        out.append(BoundCandidate(c, gds, lname, tuple(_pieces(inter)), touched, comps.pop(), status,
                                  '' if c.accessible else 'candidate marked not accessible', area))
    return out


# ================================================================================================ common network
def common_network(snapshot, electrical, electrodes, mesh_size_um, *, budget=None, mesh_size_by_layer=None):
    """build_network without contraction of the candidate electrodes.

    electrodes: ordered [(name, gds, pieces)] with pieces = ((outer, holes), ...). Returns (ResistiveNetwork with
    source = drain = -1 and no electrodes, {name: sorted unique contracted node ids}). The refinement, meshing and
    via-landing contraction statements follow physical_network.build_network (SA-008 revision) line by line."""
    from ..geometry.conforming import DEFAULT_BUDGET, MeshResourceError, _closed_member
    tm = {}
    t0 = time.perf_counter()
    budget = budget or DEFAULT_BUDGET
    h_of = dict(mesh_size_by_layer or {})
    layers = electrical['layers']; bridges = electrical.get('bridges', [])
    for lid, r in layers.items():
        if not math.isfinite(float(r)) or float(r) <= 0:
            raise ValueError(f'Invalid sheet resistance: {lid}')
    meshes = {}
    uf = pn._UnionFind()
    domain_nodes = {}
    refinements = {d.polygon_id: [] for d in snapshot.domains}
    refine_groups = {d.polygon_id: [] for d in snapshot.domains}
    dom_by_layer = {}
    for d in snapshot.domains:
        dom_by_layer.setdefault(d.layer, []).append((d, pn._bbox(d.outer)))
    for name, gds, pieces in electrodes:
        for index, (outer, holes) in enumerate(pieces):
            hit = False; pb = pn._bbox(outer)
            for domain, db_ in dom_by_layer.get(gds, ()):
                if not pn._overlap(pb, db_):
                    continue
                ps = intersections(outer, holes, domain)
                hit = hit or bool(ps)
                if ps and not (region(domain.outer, domain.holes) - region(outer, holes)).is_empty():
                    refinements[domain.polygon_id].extend(ps)
                    refine_groups[domain.polygon_id].extend(['el:' + str(name)] * len(ps))
            if not hit:
                raise ValueError(f'Unresolved electrode footprint {name} patch {index}: no physical metal overlap')
    for rule in bridges:
        for cut in snapshot.cuts:
            if cut.layer != rule['cut']:
                continue
            cb = pn._bbox(cut.outer)
            for layer in (rule['lower'], rule['upper']):
                landed = False
                for domain, db_ in dom_by_layer.get(layer, ()):
                    if not pn._overlap(cb, db_):
                        continue
                    ps = intersections(cut.outer, cut.holes, domain)
                    landed = landed or bool(ps)
                    refinements[domain.polygon_id].extend(ps)
                    refine_groups[domain.polygon_id].extend(['cut:' + str(cut.polygon_id)] * len(ps))
                if not landed:
                    raise ValueError(f'Missing physical landing for cut {cut.polygon_id} on {layer}; not a mesh-resolution failure')
    estimate = 0
    for d in snapshot.domains:
        h = float(h_of.get(d.layer, mesh_size_um))
        ring = list(d.outer)
        a = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))) / 2
        estimate += int(1.2 * a / (h * h)) + 36 * len(refinements[d.polygon_id])
    if estimate > budget.max_total_nodes:
        raise MeshResourceError(f'Estimated {estimate} mesh nodes > network budget {budget.max_total_nodes}',
                                stage='network_estimate', requested=estimate, budget=budget.max_total_nodes)
    tm['refinement_footprints_s'] = time.perf_counter() - t0; t0 = time.perf_counter()
    for d in snapshot.domains:
        if d.layer not in layers:
            raise ValueError(f'No material for layer {d.layer}')
        h = float(h_of.get(d.layer, mesh_size_um))
        mesh = MeshGenerator2D.create_polygon_mesh(list(d.outer), holes=[list(h_) for h_ in d.holes],
            max_edge_length=h, sheet_rho=float(layers[d.layer]),
            provenance={**snapshot.provenance, 'layer': d.layer, 'polygon_id': d.polygon_id},
            refinement_regions=tuple(refinements[d.polygon_id]), refinement_groups=tuple(refine_groups[d.polygon_id]),
            budget=budget)
        start = uf.extend(mesh.node_count)
        ids = np.arange(start, start + mesh.node_count, dtype=np.int64)
        domain_nodes[d.polygon_id] = (d, mesh, ids); meshes[d.polygon_id] = mesh
        if len(uf.parent) > budget.max_total_nodes:
            raise MeshResourceError(f'{len(uf.parent)} mesh nodes > network budget {budget.max_total_nodes}',
                                    stage='network_mesh', requested=int(len(uf.parent)), budget=budget.max_total_nodes)
    tm['triangulation_s'] = time.perf_counter() - t0; t0 = time.perf_counter()
    layer_nodes = {}
    for d, mesh, ids in domain_nodes.values():
        layer_nodes.setdefault(d.layer, []).append((ids, np.asarray(mesh.nodes, dtype=float)))
    layer_nodes = {k: (np.concatenate([i for i, _ in v]), np.concatenate([x for _, x in v])) for k, v in layer_nodes.items()}
    layer_order = {k: np.argsort(xy[:, 0], kind='stable') for k, (_, xy) in layer_nodes.items()}
    layer_sx = {k: layer_nodes[k][1][o, 0] for k, o in layer_order.items()}

    def patch_nodes(layer, outer, holes=()):
        outer = pn._round_ring(outer); holes = tuple(pn._round_ring(h) for h in holes)
        if layer not in layer_nodes:
            return []
        ids, xy = layer_nodes[layer]
        x0, y0, x1, y1 = pn._bbox(outer)
        o = layer_order[layer]; sx = layer_sx[layer]
        c = o[np.searchsorted(sx, x0 - 1e-9, 'left'):np.searchsorted(sx, x1 + 1e-9, 'right')]
        c = np.sort(c[(xy[c, 1] >= y0 - 1e-9) & (xy[c, 1] <= y1 + 1e-9)])
        if not c.size:
            return []
        ins = _closed_member(xy[c, 0], xy[c, 1], [(list(outer), [list(h) for h in holes])])
        return ids[c[ins]].tolist()

    raw_electrode_nodes = {}
    for name, gds, pieces in electrodes:
        nodes = []
        for index, (outer, holes) in enumerate(pieces):
            ids = patch_nodes(gds, list(outer), holes)
            if not ids:
                raise ValueError(f'Unresolved electrode footprint {name} patch {index}: refine mesh or correct port/layer')
            nodes.extend(ids)
        raw_electrode_nodes[name] = sorted(set(nodes))
    via_records = []; connected_cuts = []
    for rule in bridges:
        r = float(rule['resistance_ohm_per_cut'])
        if not math.isfinite(r) or r <= 0:
            raise ValueError('Cut resistance must be finite and positive')
        for cut in snapshot.cuts:
            if cut.layer != rule['cut']:
                continue
            lower = patch_nodes(rule['lower'], list(cut.outer), cut.holes)
            upper = patch_nodes(rule['upper'], list(cut.outer), cut.holes)
            if not lower or not upper:
                raise ValueError(f'Insufficient mesh resolution for physical cut landing {cut.polygon_id}; adaptive seeding failed')
            lo, up = uf.union(lower), uf.union(upper)
            connected_cuts.append(cut.polygon_id)
            via_records.append(dict(cut_id=cut.polygon_id, cut_layer=cut.layer, lower_layer=rule['lower'], upper_layer=rule['upper'],
                center_um=[sum(p[i] for p in cut.outer) / len(cut.outer) for i in (0, 1)], outer=[tuple(p) for p in cut.outer],
                lower_node=int(uf.find([lower[0]])[0]), upper_node=int(uf.find([upper[0]])[0]), conductance_s=1 / r, resistance_ohm=r))
    root = uf.find(np.arange(len(uf.parent), dtype=np.int64))
    find = lambda n: int(root[n])
    tm['contraction_s'] = time.perf_counter() - t0
    electrode_nodes = {k: sorted(set(int(root[n]) for n in v)) for k, v in raw_electrode_nodes.items()}
    provenance = {**snapshot.provenance,
        'profile_sha256': hashlib.sha256(json.dumps(electrical, sort_keys=True).encode()).hexdigest(),
        'mesh_size_um': mesh_size_um, 'mesh_size_by_layer_um': dict(h_of), 'connected_cuts': connected_cuts,
        'device_channels': 'disabled', 'feature_boolean_grid_um': QUANTUM_UM,
        'refinement_method': 'feature-local interior seeding and recovered ideal-landing union contour constraints',
        'candidate_electrodes': 'refinement regions only; NOT contracted (pair-specific constraints imposed per query)',
        'meshes': {pid: {**m.provenance, 'node_count': m.node_count, 'triangle_count': m.triangle_count} for pid, m in meshes.items()},
        'material_metadata': electrical.get('material_metadata', {}),
        'passive_layer_mapping': dict(layers=layers, bridges=bridges), 'quantity': 'passive operator (no excitation)',
        'mesh_budget': dict(max_domain_points=budget.max_domain_points, max_local_points=budget.max_local_points,
                            max_total_nodes=budget.max_total_nodes), 'mesh_node_estimate': estimate, 'timings_s': tm,
        'warnings': snapshot.provenance.get('warnings', []) + [
            'Ideal equipotential cut landing patches with lumped cut resistance (permanent constraints).',
            'Candidate footprints are ideal equipotential only for the selected pair of a query.',
            'MOS, junction and semiconductor conduction are not inferred; passive layer mapping only.']}
    provenance['via_branches'] = [{**v, 'lower_node': find(v['lower_node']), 'upper_node': find(v['upper_node'])} for v in via_records]
    maps = {pid: root[ids] for pid, (_, _, ids) in domain_nodes.items()}
    doms = {pid: dict(layer=dm.layer, outer=tuple(dm.outer), holes=tuple(tuple(h) for h in dm.holes))
            for pid, (dm, _, _) in domain_nodes.items()}
    nodes = set(np.unique(root).tolist())
    net = pn.ResistiveNetwork({}, nodes, -1, -1, meshes, provenance, {}, {}, maps, doms, {})
    return net, electrode_nodes


# ================================================================================================ common model
@dataclass
class CommonModel:
    scope_prov: dict
    mesh: dict
    bound: list
    network: object
    system: object
    meshed_components: list
    unmeshed_components: int
    identity_record: dict
    timings_s: dict = field(default_factory=dict)

    @property
    def identity(self):
        return hashlib.sha256(json.dumps(self.identity_record, sort_keys=True).encode()).hexdigest()

    @property
    def n(self):
        return int(self.system.matrix.shape[0])

    def candidate(self, sid):
        for b in self.bound:
            if b.cand.stable_id == sid:
                return b
        raise KeyError(sid)

    def valid(self):
        return [b for b in self.bound if b.status == 'VALID']

    def unique_contact_rows(self, bound=None):
        bs = self.valid() if bound is None else bound
        return np.unique(np.concatenate([b.rows for b in bs])) if bs else np.zeros(0, np.int64)

    def summary(self):
        return dict(identity=self.identity, nodes=self.n, nnz=int(self.system.matrix.nnz),
                    mesh_nodes=int(sum(m.node_count for m in self.network.meshes.values())),
                    triangles=int(sum(len(b['tri']) for b in self.system.element_blocks)), vias=len(self.system.lumped),
                    candidates=len(self.bound), valid=len(self.valid()),
                    unique_contact_rows=int(len(self.unique_contact_rows())),
                    meshed_components=len(self.meshed_components), unmeshed_components=self.unmeshed_components,
                    mesh=self.mesh, timings_s=self.timings_s)


def identity_record(scope, bound_list, mesh_size_um, mesh_size_by_layer, budget):
    st = scope.stack
    return dict(gds_sha256=scope.sha256, cell=scope.cell_name, profile_id=st.profile_id,
                profile_digest=st.provenance.get('profile_digest'), value_set=st.value_set,
                electrical=st.electrical()['layers'], cuts={n: [k.gds, k.lower, k.upper, k.resistance_ohm] for n, k in st.cuts.items()},
                mesh_size_um=mesh_size_um, mesh_size_by_layer=dict(mesh_size_by_layer or {}),
                budget=None if budget is None else [budget.max_domain_points, budget.max_local_points, budget.max_total_nodes],
                candidates=[[b.cand.stable_id, b.gds, [list(p) for p in b.cand.footprint], b.cand.contact.convention]
                            for b in bound_list],
                constraints='via landings ideal equipotential patches + lumped cut resistance; candidates uncontracted',
                code=code_digest())


def build_model(scope: LayoutScope, candidates, mesh_size_um, *, mesh_size_by_layer=None, budget=None,
                allow_common_terminal=False, ledger=None, fixture=None, conformity=True):
    """One common-mesh assembly (charged to the ledger as a common-mesh assembly)."""
    t_all = time.perf_counter()
    bound = bind(scope, candidates, allow_common_terminal)
    rec = identity_record(scope, bound, mesh_size_um, mesh_size_by_layer, budget)
    if ledger is not None:
        ledger.charge('common_mesh_assemblies', fixture=fixture, note=f'h={mesh_size_um}')
    uf, islands, landings = scope.connectivity()
    comps = sorted({b.component for b in bound if b.status in ('VALID', 'INACCESSIBLE')}, key=str)
    all_comps = {uf.find(k) for k in uf.parent}
    keys = sorted(k for k in uf.parent if uf.find(k) in set(comps))
    domains = []
    for lname, i in keys:
        outer, holes = _um(islands[lname][i])
        domains.append(PolygonDomain(scope.layers[lname], f'{scope.layers[lname]}:{i}', outer, holes))
    cuts = []
    for idx, l in enumerate(landings):
        if l['lower'] and l['upper'] and uf.find(l['lower'][0]) in set(comps):
            outer, holes = _um(l['poly'])
            cuts.append(PolygonDomain(l['cut'], f"{l['cut']}:{idx}", outer, holes))
    snap = GeometrySnapshot(tuple(domains), tuple(cuts), dict(source='GDS', cell=scope.cell_name, dbu_um=scope.lay.dbu,
                                                              gds_sha256=scope.sha256, units='um', warnings=[]))
    electrical = scope.stack.electrical()
    electrical['bridges'] = [br for br in electrical['bridges'] if any(c.layer == br['cut'] for c in cuts)]
    meshed = [b for b in bound if b.status in ('VALID', 'INACCESSIBLE')]
    t0 = time.perf_counter()
    net, enodes = common_network(snap, electrical, [(b.cand.stable_id, b.gds, b.pieces) for b in meshed], mesh_size_um,
                                 budget=budget, mesh_size_by_layer=mesh_size_by_layer)
    t_mesh = time.perf_counter() - t0
    mesh_nodes = int(sum(m.node_count for m in net.meshes.values()))
    if ledger is not None:
        ledger.register_mesh(fixture, f'h={mesh_size_um}', mesh_nodes)
    t0 = time.perf_counter()
    system = assemble_network(net)
    t_asm = time.perf_counter() - t0
    for b in meshed:
        b.rows = np.unique(system.index.rows(enodes[b.cand.stable_id]))
    model = CommonModel(scope.provenance(), dict(mesh_size_um=mesh_size_um, mesh_size_by_layer=dict(mesh_size_by_layer or {})),
                        bound, net, system, [str(c) for c in comps], len(all_comps) - len(comps), rec,
                        dict(mesh_s=t_mesh, assembly_s=t_asm, **net.provenance['timings_s']))
    if conformity:
        t0 = time.perf_counter()
        for b in meshed:
            b.conformity = footprint_conformity(model, b)
            if b.conformity['status'] != 'CONFORMING':
                b.status = 'INVALID'; b.reason = f"footprint not represented by the mesh ({b.conformity['status']})"
        model.timings_s['conformity_s'] = time.perf_counter() - t0
    model.timings_s['total_s'] = time.perf_counter() - t_all
    return model


def footprint_conformity(model, b: BoundCandidate):
    """SA-008 gate applied to an uncontracted candidate: the candidate's rows are mapped to one sentinel row in a
    shallow view of the system, so the represented patch is the set of triangles whose three nodes all belong to the
    candidate (via landings contracted into those rows count as model-merged landings, as in production)."""
    from ..resistance import footprint_conformity as fpc
    from ..resistance.sparse_fem import SparseSystem
    sys0 = model.system
    sentinel = sys0.matrix.shape[0]
    member = np.zeros(sentinel + 1, bool); member[b.rows] = True
    blocks = []
    for blk in sys0.element_blocks:
        if blk['layer'] != b.gds:
            continue
        m = blk['map'].copy(); m[member[m]] = sentinel
        blocks.append(dict(blk, map=m))
    view = SparseSystem(sys0.matrix, sys0.node_ids, sys0.index, blocks, [], 0.0)
    landings = [dict(l, row=sentinel) for l in fpc.landing_patches(model.network, sys0) if member[l['row']]]
    res = fpc.check(view, {'C': dict(row=sentinel, layer=b.gds, layer_name=b.layer_name, pieces=list(b.pieces))}, landings)
    t = res['terminals']['C']
    return dict(status=res['status'], area_deficit_relative=t['area_deficit_relative'],
                max_piece_symmetric_difference_relative=t['max_piece_symmetric_difference_relative'],
                model_merged_landings=t['model_merged_landings'], topology_issues=t['topology_issues'])


# ================================================================================================ cache
class OperatorCache:
    """Disk cache of common models keyed by identity; fail closed on any mismatch."""

    def __init__(self, directory):
        self.dir = Path(directory); self.dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0; self.misses = 0

    def _path(self, ident):
        return self.dir / f'{ident}.pkl'

    def get(self, scope, candidates, mesh_size_um, *, mesh_size_by_layer=None, budget=None, allow_common_terminal=False):
        bound = bind(scope, candidates, allow_common_terminal)
        rec = identity_record(scope, bound, mesh_size_um, mesh_size_by_layer, budget)
        ident = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
        p = self._path(ident)
        if not p.is_file():
            self.misses += 1
            return None, ident
        with open(p, 'rb') as fh:
            model = pickle.load(fh)
        self.verify(model, rec, scope)
        self.hits += 1
        return model, ident

    def verify(self, model, rec, scope):
        if model.identity_record != rec:
            diff = sorted(k for k in set(rec) | set(model.identity_record) if rec.get(k) != model.identity_record.get(k))
            raise StaleOperator(f'cached operator identity differs in {diff}')
        now = hashlib.sha256(Path(scope.path).read_bytes()).hexdigest()
        if now != model.identity_record['gds_sha256']:
            raise StaleOperator('source GDS changed since the operator was assembled')

    def put(self, model):
        with open(self._path(model.identity), 'wb') as fh:
            pickle.dump(model, fh, protocol=pickle.HIGHEST_PROTOCOL)
