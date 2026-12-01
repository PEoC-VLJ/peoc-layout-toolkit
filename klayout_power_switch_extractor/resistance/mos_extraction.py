"""Marker-based MOSFET on-resistance extraction (SA-003).

Workflow (the GDS is only read)
  1. Drain / Source = the SA-002 marker probes (default 9000/0 = D, 9001/0 = S),
     bound to exactly one conductor of the canonical stack.
  2. Devices come from the pinned, unmodified IHP LVS deck (recognition run, no
     simplification): one record per finger with W, L, AS/AD/PS/PD and its G/D/S/B
     nets. Exact D/S Contact landings on Metal1 come from the LVS terminal shapes.
     Source and drain are NOT classified from geometry: each finger's LVS D/S pin is
     assigned the drain-side or source-side role by its metal connectivity to the
     external D or S probe.
  3. Gate and Body must be configured explicitly (marker on a conductor -> LVS net,
     an LVS net name, or 'all_recognised'). They are ideal equipotential bias nodes
     at the LVS net (not a physical metal route); location, net and the fingers they
     reach are reported. A body-to-source connection is never inferred.
  4. Passive network: only the metal islands connected to D or S are meshed
     (canonical stack: metals + inter-metal vias; no Contact, no diffusion). The
     drain/source footprints and every finger D/S landing are ideal patches.
  5. The assembled operator is Schur-reduced onto the external D/S and finger access
     nodes (exact, checked, field recoverable) and exported to the pinned ngspice with
     one unmodified sg13_lv_nmos PSP instance per finger at its own local nodes.
  6. Every DC point is verified (KCL with PSP currents, recovered-field KCL against
     the original matrix, terminal-current sum, power balance). R_DS(on) =
     (V_D - V_S) / I_D only for a verified, strong-inversion, nonzero-current point.

Production model boundary (directive SA-003 section 5): official PSP (RSW1 unchanged)
+ extracted metal layers + inter-metal vias. Contact/diffusion between the Metal1
landing and the compact-model terminals is not added (unresolved reference plane).
"""
from __future__ import annotations
from dataclasses import dataclass, asdict, field
from pathlib import Path
import hashlib
import json
import math
import shutil
import time

import numpy as np

from ..geometry.mesh import pya as db
from ..geometry.physical_layout import GeometrySnapshot, PolygonDomain
from .physical_network import ElectrodeGroup, build_network
from .probe_extraction import (ProbeSpec, ProbeConfigurationError, _Layout, _bind, _connectivity, _um, _pieces,
                               _field_summary, _area_um2)
from .sparse_fem import assemble_network, environment, _peak_memory_bytes
from ..geometry.conforming import MeshResourceError
from .mos_coupled import (PspRuntime, BackendUnavailable, CoupledProblem, FingerDevice, reduce_passive,
                          solve_operating_point, SPICE_OPTIONS)

ROOT = Path(__file__).resolve().parents[2]
PDK_ROOT = ROOT / 'third_party/ihp_sg13g2'
KLAYOUT_EXE = Path.home() / 'AppData/Roaming/KLayout/klayout_app.exe'
DEFAULT_DRAIN, DEFAULT_SOURCE, DEFAULT_GATE, DEFAULT_BODY = '9000/0', '9001/0', '9002/0', '9003/0'
SUPPORTED_MODELS = ('sg13_lv_nmos',)
SUPPORTED_CORNERS = ('mos_tt', 'mos_ss', 'mos_ff', 'mos_sf', 'mos_fs')
# Supported operating domain for this milestone (positive VDS, enhancement NMOS on-state).
# 1.2 V: nominal thin-oxide supply (SG13G2 process spec Rev. 1.2, s.1 and Attachment A.b1);
# s.2.1 states VGS <= 1.65 V @ 125 C as a limit, not as an operating point.
# Temperature: -40..125 C, the range of the IHP LV-NMOS model measurements (233-398 K).
DOMAIN = dict(vds_v=(0.0, 1.2), vgs_v=(0.0, 1.2), vbs_v=(-1.2, 0.0), temperature_c=(-40.0, 125.0),
              source='SG13G2 process spec Rev. 1.2 s.1, s.2.1, A.b1; libs.doc/meas/MOS (233-398 K)')


@dataclass(frozen=True)
class NetBinding:
    """How the ideal Gate/Body bias is attached.
    mode 'marker': marker shape on a conductor -> LVS net under it.
    mode 'lvs_net': LVS net name (e.g. a label 'G' or 'sub!').
    mode 'all_recognised': every recognised device terminal of that kind is biased
    (explicit assumption; used for fixtures whose gates are not routed)."""
    mode: str
    marker: str | None = None
    layer: str | None = None
    net: str | None = None


@dataclass(frozen=True)
class MosSetup:
    drain: ProbeSpec = ProbeSpec(DEFAULT_DRAIN)
    source: ProbeSpec = ProbeSpec(DEFAULT_SOURCE)
    gate: NetBinding | None = None
    body: NetBinding | None = None
    device_model: str = 'sg13_lv_nmos'
    corner: str = 'mos_tt'
    temperature_c: float = 27.0
    mesh_size_um: float = 0.3
    cell_name: str | None = None
    allow_unconnected_fingers: bool = False
    width_segments: int | str = 'contacts'   # SA-004 default (Test H): one segment per Contact row = the only level at which no
                                    # Metal1 region is forced equipotential; k: each finger -> k PSP instances (full W, m = 1/k)
                                    # on its own contact subset (k = 1 is the SA-003 lumped-terminal idealisation)
    beol_temperature_model: str = 'reference'   # 'reference' (published 27 C values) | 'tc1' (SA-004 s.6)
    mesh_size_by_layer: tuple = ()               # SA-005: ((gds, h_um), ...) per-layer mesh size; others use mesh_size_um
    mesh_budget: object = None                   # SA-005: geometry.conforming.MeshBudget (None -> DEFAULT_BUDGET)
    backend: str = 'auto'                        # SA-005: 'dense' (SA-003 global Schur) | 'sparse' (exact sparse condensation,
                                                 # coupled ngspice) | 'partitioned' (Newton on the original FEM, isolated PSP
                                                 # evaluations) | 'auto' (by port count)
    max_dense_ports: int = 1500                  # SA-005: 'auto' uses the dense Schur only up to this many ports
    max_ports: int = 100000                      # SA-005: controlled refusal (EXCESSIVE_PORTS) above this many ports
    max_coupled_ports: int = 6000                # SA-005: 'auto' uses the coupled ngspice netlist (sparse) up to this many ports,
                                                 #         the partitioned Newton backend above (ngspice Sparse 1.3 ordering cost)


class MosConfigurationError(ProbeConfigurationError):
    pass


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class MosOnResistanceExtraction:
    """prepare() once (LVS, mesh, Schur reduction); solve()/sweep() reuse it."""

    def __init__(self, layout_path, stack, setup: MosSetup, *, workdir, runtime=None, lvs_bundle=None,
                 klayout_exe=KLAYOUT_EXE, pdk_root=PDK_ROOT):
        self.layout_path = Path(layout_path).resolve()
        self.stack, self.setup = stack, setup
        self.workdir = Path(workdir); self.workdir.mkdir(parents=True, exist_ok=True)
        self.runtime = runtime
        self.lvs_bundle = lvs_bundle
        self.klayout_exe, self.pdk_root = Path(klayout_exe), Path(pdk_root)
        self.prepared = None
        self.problem = None
        self._count = 0

    # ------------------------------------------------------------------ prepare
    def prepare(self):
        t_start = time.perf_counter(); timings = {}
        rec = dict(schema='peoc.mos_extraction/1', mode='MOSFET_ON_RESISTANCE', status=None, diagnostics=[], warnings=[],
                   model_boundary=dict(production='official PSP (unmodified, RSW1 unchanged) + extracted metal layers + inter-metal vias',
                                       excluded='Contact and diffusion between the Metal1 landing and the PSP terminals (reference plane unresolved, SA-001 amendment)',
                                       gate_body='ideal equipotential bias at the bound LVS net; not a physical metal route'))
        try:
            s = self.setup
            before = _sha(self.layout_path)
            rec['layout'] = dict(path=str(self.layout_path), sha256=before, cell=s.cell_name)
            rec['configuration'] = dict(drain=asdict(s.drain), source=asdict(s.source),
                                        gate=asdict(s.gate) if s.gate else None, body=asdict(s.body) if s.body else None,
                                        device_model=s.device_model, corner=s.corner, temperature_c=s.temperature_c,
                                        mesh_size_um=s.mesh_size_um, mesh_size_by_layer_um=dict(s.mesh_size_by_layer),
                                        backend=s.backend, spice_options=SPICE_OPTIONS)
            st = self.stack
            rec['technology'] = dict(profile_id=st.profile_id, classification=st.classification, value_set=st.value_set)
            if st.classification == 'CANONICAL':
                from ..profiles.canonical import stack_at_temperature
                try:
                    st, rec['beol_temperature'] = stack_at_temperature(st, s.temperature_c, s.beol_temperature_model)
                except ValueError as exc:
                    raise MosConfigurationError('UNSUPPORTED_TEMPERATURE', str(exc))
                self.stack_used = st
            else:
                self.stack_used = st
            if st.classification != 'CANONICAL':
                rec['warnings'].append('ILLUSTRATIVE technology values: not a physical SG13G2 extraction.')
            if s.device_model not in SUPPORTED_MODELS:
                raise MosConfigurationError('UNSUPPORTED_DEVICE_TYPE', f'{s.device_model} is not supported in SA-003 (supported: {SUPPORTED_MODELS})')
            if s.corner not in SUPPORTED_CORNERS:
                raise MosConfigurationError('UNSUPPORTED_CORNER', f'corner {s.corner!r} not in {SUPPORTED_CORNERS}')
            lo, hi = DOMAIN['temperature_c']
            if not lo <= s.temperature_c <= hi:
                raise MosConfigurationError('UNSUPPORTED_TEMPERATURE', f'{s.temperature_c} C outside {lo}..{hi} C ({DOMAIN["source"]})')
            if s.gate is None:
                raise MosConfigurationError('MISSING_GATE_CONFIG', 'Gate connection not configured (marker, LVS net or all_recognised)')
            if s.body is None:
                raise MosConfigurationError('MISSING_BODY_CONFIG', 'Body connection not configured; a body-to-source tie is never inferred')
            # --- probes
            t0 = time.perf_counter()
            lay = _Layout(str(self.layout_path), s.cell_name)
            rec['layout']['cell'] = lay.cell.name
            d = _bind(lay, st, s.drain, 'D'); so = _bind(lay, st, s.source, 'S')
            for p in (d, so):
                if len(p['islands']) > 1:
                    raise MosConfigurationError('MULTIPLE_ISLANDS', f"Probe {p['name']} touches {len(p['islands'])} disconnected islands")
            if d['layer'] == so['layer'] and not (d['footprint'] & so['footprint']).is_empty():
                raise MosConfigurationError('CONFLICTING_TERMINALS', 'Drain and Source footprints overlap')
            rec['probes'] = {p['name']: {k: v for k, v in p.items() if k != 'footprint'} for p in (d, so)}
            timings['probes_s'] = time.perf_counter() - t0
            # --- LVS recognition (official deck)
            t0 = time.perf_counter()
            recognition, records, lvsdb = self._recognise(lay.cell.name)
            timings['lvs_s'] = time.perf_counter() - t0
            rec['lvs'] = {k: v for k, v in recognition.items() if k != 'devices'}
            unsupported = [r for r in records if r['model_key'] not in SUPPORTED_MODELS]
            if unsupported:
                raise MosConfigurationError('UNSUPPORTED_DEVICE_TYPE', 'Recognised devices outside the supported set: '
                                            + ', '.join(f"{r['device_id']} ({r['model_key']})" for r in unsupported))
            if not records:
                raise MosConfigurationError('NO_DEVICE', 'The official LVS deck recognised no MOS device in this cell')
            # --- nets of the probes (LVS)
            probe_net = {}
            for name, p in (('D', d), ('S', so)):
                probe_net[name] = self._lvs_net_at(lvsdb, recognition, p)
            if probe_net['D'] is not None and probe_net['D'] == probe_net['S']:
                raise MosConfigurationError('METALLIC_BYPASS', 'Drain and Source probes are on the same LVS net: a metal path joins them; '
                                            'this is not a MOSFET on-resistance')
            # --- gate / body binding
            bind = {}
            for term, cfg in (('G', s.gate), ('B', s.body)):
                bind[term] = self._bind_net(term, cfg, lay, lvsdb, recognition, records)
            for term in ('G', 'B'):
                for other in ('D', 'S'):
                    if bind[term]['cluster_id'] is not None and bind[term]['cluster_id'] == (probe_net[other] or {}).get('cluster_id'):
                        if term == 'G':
                            raise MosConfigurationError('CONFLICTING_TERMINALS', f'Gate binding resolves to the external {other} net')
                        bind[term]['tied_to_external'] = other
            rec['gate'], rec['body'] = bind['G'], bind['B']
            rec['probe_lvs_nets'] = probe_net
            # --- connectivity of the passive network
            t0 = time.perf_counter()
            layers = {n: c.gds for n, c in st.conductors.items()}
            bridges = [(k.gds, k.lower, k.upper, n) for n, k in st.cuts.items()]
            uf, islands, landings = _connectivity(lay, layers, bridges)
            comp = {nm: {uf.find((p['layer'], i)) for i in p['islands']} for nm, p in (('D', d), ('S', so))}
            if comp['D'] & comp['S']:
                raise MosConfigurationError('METALLIC_BYPASS', 'Drain and Source probes are connected through metal/vias')
            m1 = next(n for n, c in st.conductors.items() if c.gds == '8/0')
            m1_islands = islands[m1]
            fingers, unconnected, access = [], [], {}
            for r in records:
                sides = {}
                for t in ('D', 'S'):
                    patches = r['terminal_geometry'][t]['contact_patches']
                    reg = db.Region()
                    for outer, holes in patches:
                        poly = db.Polygon([db.Point(round(x / 1e-5), round(y / 1e-5)) for x, y in outer])
                        reg.insert(poly)
                    hit = [i for i, isl in enumerate(m1_islands) if not (reg & db.Region(isl)).is_empty()]
                    roots = {uf.find((m1, i)) for i in hit}
                    side = 'drain' if roots & comp['D'] else ('source' if roots & comp['S'] else None)
                    if roots & comp['D'] and roots & comp['S']:
                        side = 'both'
                    sides[t] = side
                    access[(r['device_id'], t)] = tuple(patches)
                r['_sides'] = sides
                if None in sides.values():
                    unconnected.append(dict(device_id=r['device_id'], sides=sides))
                else:
                    fingers.append(r)
            timings['connectivity_s'] = time.perf_counter() - t0
            if not any('drain' in r['_sides'].values() for r in records):
                raise MosConfigurationError('OPEN', 'The Drain probe reaches no recognised MOS diffusion terminal through metal/vias '
                                            '(disconnected drain routing or wrong terminal)')
            if not any('source' in r['_sides'].values() for r in records):
                raise MosConfigurationError('OPEN', 'The Source probe reaches no recognised MOS diffusion terminal through metal/vias '
                                            '(disconnected source routing or wrong terminal)')
            if unconnected and not s.allow_unconnected_fingers:
                raise MosConfigurationError('FINGER_UNCONNECTED', f'{len(unconnected)} finger(s) have a D/S terminal not reached by the '
                                            'external Drain/Source metal: ' + ', '.join(u['device_id'] for u in unconnected),
                                            dict(unconnected=unconnected))
            if unconnected:
                rec['warnings'].append(f'{len(unconnected)} unconnected finger(s) excluded by request: '
                                       + ', '.join(u['device_id'] for u in unconnected))
            for f in fingers:
                if set(f['_sides'].values()) != {'drain', 'source'}:
                    rec['warnings'].append(f"Finger {f['device_id']}: both diffusion terminals on the {f['_sides']['D']} side (no D-S voltage).")
                for key, v in (('width', f['width_um']), ('length', f['length_um'])):
                    lo_, hi_ = self._validity()[key]
                    if not lo_ - 1e-12 <= v <= hi_ + 1e-12:
                        raise MosConfigurationError('UNSUPPORTED_GEOMETRY', f"Finger {f['device_id']}: {key} {v} um outside the PSP card "
                                                    f'validity {lo_}..{hi_} um')
                for term in ('G', 'B'):
                    b = bind[term]
                    if b['mode'] != 'all_recognised' and f['terminals'][term]['cluster_id'] != b['cluster_id']:
                        code = 'GATE_NOT_CONNECTED' if term == 'G' else 'BODY_NOT_CONNECTED'
                        raise MosConfigurationError(code, f"Finger {f['device_id']}: {term} net {f['terminals'][term]['name']} is not the "
                                                    f"bound {term} net {b['net_name']}")
            # --- mesh the D/S components only
            t0 = time.perf_counter()
            keep = comp['D'] | comp['S']
            domains, cuts = [], []
            for key in sorted(k for k in uf.parent if uf.find(k) in keep):
                lname, i = key
                outer, holes = _um(islands[lname][i])
                domains.append(PolygonDomain(layers[lname], f'{layers[lname]}:{i}', outer, holes))
            for idx, l in enumerate(landings):
                if l['lower'] and l['upper'] and uf.find(l['lower'][0]) in keep:
                    outer, holes = _um(l['poly'])
                    cuts.append(PolygonDomain(l['cut'], f"{l['cut']}:{idx}", outer, holes))
            snap = GeometrySnapshot(tuple(domains), tuple(cuts), dict(source='GDS', cell=lay.cell.name, dbu_um=lay.dbu,
                                    gds_sha256=before, units='um', warnings=[]))
            electrical = st.electrical()
            electrical['bridges'] = [br for br in electrical['bridges'] if any(c.layer == br['cut'] for c in cuts)]
            eD = ElectrodeGroup(d['gds'], tuple(_pieces(d['footprint'])), 'D')
            eS = ElectrodeGroup(so['gds'], tuple(_pieces(so['footprint'])), 'S')
            if s.width_segments == 'contacts':
                counts = {len(access[(f['device_id'], t)]) for f in fingers for t in ('D', 'S')}
                if len(counts) != 1:
                    raise MosConfigurationError('INVALID_SEGMENTATION', f'Contact rows differ between fingers/terminals {sorted(counts)}; '
                                                'give an explicit segment count')
                k = counts.pop()
                rec['segmentation_basis'] = f'one width segment per Contact row ({k} rows per finger terminal)'
            else:
                try:
                    k = int(s.width_segments)
                except (TypeError, ValueError):
                    raise MosConfigurationError('INVALID_SEGMENTATION', f'width_segments {s.width_segments!r} is not an integer or "contacts"')
                rec['segmentation_basis'] = f'{k} equal width bins along each finger; Contact cuts assigned by their centre (never split)'
            if k < 1:
                raise MosConfigurationError('INVALID_SEGMENTATION', 'width_segments must be >= 1')
            segs = {f['device_id']: _segment_patches(access[(f['device_id'], 'D')], access[(f['device_id'], 'S')], k, f['device_id'])
                    for f in fingers}
            extra = {}
            for f in fingers:
                for j in range(k):
                    for t in ('D', 'S'):
                        extra[f'acc|{f["device_id"]}|{t}|{j}'] = ElectrodeGroup('8/0', tuple(_round_patches(segs[f['device_id']][t][j])),
                                                                              f'{f["device_id"]}:{t}:{j}')
            mesh_t = {}
            network = build_network(snap, electrical, eS, eD, s.mesh_size_um, extra_electrodes=extra, lean=True,
                                    budget=s.mesh_budget, mesh_size_by_layer=dict(s.mesh_size_by_layer), timings=mesh_t)
            timings['mesh_s'] = time.perf_counter() - t0
            timings['mesh_stages_s'] = mesh_t
            if network.source == network.drain:
                raise MosConfigurationError('SHORT', 'External Drain and Source footprints share one ideal node')
            # --- assemble and reduce
            t0 = time.perf_counter()
            system = assemble_network(network)
            timings['assembly_s'] = system.assembly_s
            node_of = {'D': network.drain, 'S': network.source}
            for f in fingers:
                for j in range(k):
                    for t in ('D', 'S'):
                        node_of[(f['device_id'], t, j)] = network.external_ports[f'acc|{f["device_id"]}|{t}|{j}']
            port_rows = {}
            port_name = {}
            for key, node in node_of.items():
                nm = 'pD' if key == 'D' else ('pS' if key == 'S' else f'p{node}')
                if node in (network.drain, network.source) and key not in ('D', 'S'):
                    raise MosConfigurationError('SHORT', f'Finger landing {key} coincides with an external probe footprint')
                port_name[key] = nm
                port_rows[nm] = system.index[int(node)]
            # SA-008 F-C2: every ideal terminal patch (external D/S probes, finger Contact groups) must conform
            from . import footprint_conformity as fpc
            terms = {'D': dict(row=system.index[network.drain], layer=d['gds'], layer_name=d['layer'], pieces=_pieces(d['footprint'])),
                     'S': dict(row=system.index[network.source], layer=so['gds'], layer_name=so['layer'], pieces=_pieces(so['footprint']))}
            for f in fingers:
                for j in range(k):
                    for t in ('D', 'S'):
                        terms[f'{f["device_id"]}:{t}:{j}'] = dict(row=system.index[int(node_of[(f['device_id'], t, j)])], layer='8/0',
                                                                 layer_name='Metal1', pieces=_round_patches(segs[f['device_id']][t][j]))
            conf = fpc.check(system, terms, fpc.landing_patches(network, system))
            rec['footprint_conformity'] = dict({x: conf[x] for x in ('status', 'failures', 'gate')},
                                               terminals={n: v for n, v in conf['terminals'].items() if n in ('D', 'S') or n in conf['failures']},
                                               finger_groups_checked=len(terms) - 2,
                                               finger_groups_max_symmetric_difference_relative=max(
                                                   (v['max_piece_symmetric_difference_relative'] or 0.0 for n, v in conf['terminals'].items()
                                                    if n not in ('D', 'S')), default=None))
            if conf['status'] != fpc.STATUS_OK:
                raise MosConfigurationError(conf['status'], fpc.message(conf, lambda n: {'D': 'drain probe', 'S': 'source probe'}.get(n, f'finger contact group {n}')))
            n_ports = len(port_rows)
            use = (s.backend if s.backend in ('dense', 'sparse', 'partitioned') else
                   ('dense' if n_ports <= s.max_dense_ports else ('sparse' if n_ports <= s.max_coupled_ports else 'partitioned')))
            if s.backend not in ('dense', 'sparse', 'partitioned', 'auto'):
                raise MosConfigurationError('INVALID_BACKEND', f'backend {s.backend!r} not in dense/sparse/auto')
            if use == 'dense' and n_ports > s.max_dense_ports and s.backend == 'dense':
                raise MosConfigurationError('EXCESSIVE_PORTS', f'{n_ports} retained ports exceed the dense-Schur limit '
                                            f'{s.max_dense_ports} (n^2 = {n_ports ** 2} couplings); use backend="sparse" or "auto"')
            if n_ports > s.max_ports:
                raise MosConfigurationError('EXCESSIVE_PORTS', f'{n_ports} retained ports exceed the configured limit {s.max_ports}')
            if use == 'dense':
                red = reduce_passive(system.matrix, port_rows)
            elif use == 'partitioned':
                from .partitioned_newton import FullOperator
                red = FullOperator(system.matrix, port_rows)
            else:
                from .sparse_reduction import reduce_sparse
                red = reduce_sparse(system.matrix, port_rows)
            rec['electrical_backend'] = dict(requested=s.backend, used=use, ports=n_ports, max_dense_ports=s.max_dense_ports,
                                             retained_nodes=len(red.ports))
            timings['reduction_s'] = time.perf_counter() - t0
            devs = []
            for f in fingers:
                drain_pin = 'D' if f['_sides']['D'] == 'drain' else 'S'
                for j in range(k):
                    pins = {'D': port_name[(f['device_id'], 'D', j)], 'S': port_name[(f['device_id'], 'S', j)], 'G': 'nG', 'B': 'nB'}
                    name = f['device_id'] if k == 1 else f'{f["device_id"]}#{j}'
                    devs.append(FingerDevice(name, pins, drain_pin, 'psp', f['model_key'], f['width_um'], f['length_um'],
                                             1, 1.0 / k, dict(f['parameters']), position_um=tuple(segs[f['device_id']]['centre'][j])))
            self.problem = CoupledProblem(red, devs, {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'}, system=system,
                                          meta=dict(network_nodes=len(network.nodes)))
            self.network, self.system, self.lay = network, system, lay
            self.k = k
            self.contacts_per_terminal = {f['device_id']: {t: len(access[(f['device_id'], t)]) for t in ('D', 'S')} for f in fingers}
            from ..geometry.multifinger_ports import audit_shared_junction_geometry
            audit = audit_shared_junction_geometry(fingers)
            rec['fingers'] = [dict(device_id=f['device_id'], model=f['model_key'], w_um=f['width_um'], l_um=f['length_um'],
                                   ng=1, m=1, position_um=f['position_um'], lvs_nets={t: f['terminals'][t]['name'] for t in ('D', 'G', 'S', 'B')},
                                   diffusion_geometry=dict(AS_um2=f['parameters']['AS'], AD_um2=f['parameters']['AD'],
                                                           PS_um=f['parameters']['PS'], PD_um=f['parameters']['PD']),
                                   roles=dict(drain_side_lvs_pin='D' if f['_sides']['D'] == 'drain' else 'S', sides=f['_sides']),
                                   access_ports={t: [port_name[(f['device_id'], t, j)] for j in range(k)] for t in ('D', 'S')},
                                   landing_area_um2={t: sum(_poly_area(o) for o, _ in access[(f['device_id'], t)]) for t in ('D', 'S')})
                             for f in fingers]
            rec['multiplier_semantics'] = ('Each LVS finger is one sg13_lv_nmos instance with w = finger width, ng = 1, m = 1 and its own '
                                           'LVS AS/AD/PS/PD (shared diffusions split by the official extractor, audited below).'
                                           + ('' if k == 1 else f' Width segmentation k = {k}: each finger is evaluated as {k} instances with '
                                              f'the full finger W, L, AS/AD/PS/PD and m = 1/{k}, each connected to the Contact landings of its '
                                              f'1/{k} of the finger width (exact for equal local bias; Test C).'))
            rec['terminal_idealisation'] = ('Each finger D/S terminal = ideal equipotential union of its Contact landings on Metal1'
                                            + (' (whole finger: the Metal1 stripe along the contacted width carries no current).' if k == 1 else
                                               f' per width segment (1/{k} of the finger); Metal1 between segments is resolved.'))
            rec['width_segments'] = k
            rec['contacts_per_finger_terminal'] = sorted({n for v in self.contacts_per_terminal.values() for n in v.values()})
            rec['shared_junction_audit'] = audit
            rec['numerics'] = dict(mesh_size_um=s.mesh_size_um, network_nodes=len(network.nodes), matrix_nnz=int(system.matrix.nnz),
                                   triangles=int(sum(len(b['tri']) for b in system.element_blocks)), vias=len(system.lumped),
                                   reduction=red.checks, conductors_meshed=sorted({dd.layer for dd in domains}))
            rec['status'] = 'PREPARED'
            if _sha(self.layout_path) != before:
                raise IOError('GDS changed during extraction')
            self.probe_nets = {t: (probe_net[t] or {}).get('name') for t in ('D', 'S')}
        except ProbeConfigurationError as exc:
            rec['status'] = exc.code; rec['diagnostics'].append(str(exc))
            if exc.details:
                rec['diagnostic_details'] = exc.details
        except BackendUnavailable as exc:
            rec['status'] = 'BACKEND_UNAVAILABLE'; rec['diagnostics'].append(str(exc))
        except MeshResourceError as exc:
            rec['status'] = exc.code; rec['diagnostics'].append(str(exc)); rec['diagnostic_details'] = exc.details
        except MemoryError as exc:
            rec['status'] = 'RESOURCE_LIMIT'; rec['diagnostics'].append(f'MemoryError: {exc}')
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            rec['status'] = 'GEOMETRY_OR_SOLVER_ERROR'; rec['diagnostics'].append(f'{type(exc).__name__}: {exc}')
        timings['prepare_total_s'] = time.perf_counter() - t_start
        rec['timings_s'] = timings
        self.prepared = rec
        return rec

    def _validity(self):
        meta = json.loads((self.pdk_root / 'manifest.json').read_text())
        return meta['model_validity_um']

    def _recognise(self, cell):
        from ..geometry.ihp_lvs import IhpLvsRunner, sha256
        from ..geometry.multifinger_ports import terminal_geometry
        out = self.workdir / 'lvs'
        if self.lvs_bundle:
            b = Path(self.lvs_bundle)
            recognition = json.loads((b / 'recognition.json').read_text())
            if recognition['gds_sha256'] != _sha(self.layout_path):
                raise MosConfigurationError('LVS_FAILED', 'Cached LVS recognition does not match the current GDS')
            if b.resolve() != out.resolve():
                out.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(b / 'recognition.json', out / 'recognition.json'); shutil.copyfile(b / 'layout.lvsdb', out / 'layout.lvsdb')
        else:
            if out.exists():
                shutil.rmtree(out, ignore_errors=True)
                if out.exists():
                    out = self.workdir / f'lvs_{int(time.time() * 1000)}'
            try:
                recognition = IhpLvsRunner(self.pdk_root, self.klayout_exe).recognize(self.layout_path, out, top_cell=cell)
            except (FileNotFoundError, RuntimeError) as exc:
                raise MosConfigurationError('LVS_FAILED', f'Official LVS recognition failed: {exc}')
        if not recognition['devices']:
            return recognition, [], None
        records = terminal_geometry(out / 'recognition.json', out / 'layout.lvsdb', self.pdk_root)
        lvsdb = db.LayoutVsSchematic(); lvsdb.read(str(out / 'layout.lvsdb'))
        self.lvs_dir = out
        return recognition, records, lvsdb

    def _lvs_net_at(self, lvsdb, recognition, probe):
        from ..geometry.terminal_ports import prop
        name = recognition['probe_layers'].get(probe['gds'])
        if lvsdb is None or name is None:
            return None
        layer = lvsdb.layer_by_name(name)
        pt = _interior_point(probe['footprint'])
        net = lvsdb.probe_net(layer, pt)
        if net is None:
            return None
        return dict(name=str(prop(net, 'expanded_name', prop(net, 'name', ''))), cluster_id=prop(net, 'cluster_id', None),
                    probe_point_um=[pt.x, pt.y], layer=probe['gds'])

    def _bind_net(self, term, cfg, lay, lvsdb, recognition, records):
        nets = {(r['terminals'][term]['cluster_id'], r['terminals'][term]['name']) for r in records}
        out = dict(terminal=term, mode=cfg.mode, ideal=True, location=None, net_name=None, cluster_id=None)
        if cfg.mode == 'all_recognised':
            out.update(net_name=sorted(n for _, n in nets), assumption=f'Every recognised {term} terminal is held at the applied '
                       f'{term} bias as an ideal node, whether or not the layout connects them ({len(nets)} distinct LVS net(s)).')
        elif cfg.mode == 'lvs_net':
            hit = [c for c, n in nets if n == cfg.net]
            if not hit:
                raise MosConfigurationError('GATE_NOT_CONNECTED' if term == 'G' else 'BODY_NOT_CONNECTED',
                                            f'No recognised device has its {term} on LVS net {cfg.net!r} (available: {sorted(n for _, n in nets)})')
            out.update(net_name=cfg.net, cluster_id=hit[0])
        elif cfg.mode == 'marker':
            spec = ProbeSpec(cfg.marker or (DEFAULT_GATE if term == 'G' else DEFAULT_BODY), cfg.layer)
            p = _bind(lay, self.stack, spec, term)
            net = self._lvs_net_at(lvsdb, recognition, p)
            if net is None:
                raise MosConfigurationError('GATE_NOT_CONNECTED' if term == 'G' else 'BODY_NOT_CONNECTED',
                                            f'{term} marker on {p["layer"]} is on no LVS net')
            out.update(net_name=net['name'], cluster_id=net['cluster_id'], location=dict(marker=spec.marker, layer=p['layer'],
                       footprint_area_um2=p['footprint_area_um2'], probe_point_um=net['probe_point_um']))
        else:
            raise MosConfigurationError('UNKNOWN_BINDING', f'Unknown {term} binding mode {cfg.mode!r}')
        out['fingers_reached'] = sum(1 for r in records if cfg.mode == 'all_recognised' or r['terminals'][term]['cluster_id'] == out['cluster_id'])
        return out

    # ------------------------------------------------------------------ solve
    def solve(self, vds_v, vgs_v, vbs_v=0.0, *, keep_fields=False, options=None, label=None, id_target_a=None, timeout_s=None):
        """One DC operating point. Fixed-voltage mode (default): external VDS, VGS, VBS.
        Fixed-current mode (SA-005, use solve_fixed_current): id_target_a drives the external
        drain with an ideal current source; ngspice solves the external VDS (vds_v ignored)."""
        if self.prepared is None:
            self.prepare()
        fixed_i = id_target_a is not None
        base = dict(schema='peoc.mos_extraction_point/1', mode='MOSFET_ON_RESISTANCE',
                    control='fixed_current' if fixed_i else 'fixed_voltage',
                    bias=dict(VDS_v=None if fixed_i else vds_v, VGS_v=vgs_v, VBS_v=vbs_v, VS_v=0.0, reference='external source = 0 V',
                              ID_target_a=id_target_a),
                    prepare_status=self.prepared['status'])
        if self.prepared['status'] != 'PREPARED':
            return dict(base, status=self.prepared['status'], diagnostics=self.prepared['diagnostics'], R_DS_on_ohm=None)
        checks = (('vgs_v', vgs_v), ('vbs_v', vbs_v)) if fixed_i else (('vds_v', vds_v), ('vgs_v', vgs_v), ('vbs_v', vbs_v))
        for key, val in checks:
            lo, hi = DOMAIN[key]
            bad = not (lo < val <= hi) if key != 'vbs_v' else not (lo <= val <= hi)
            if bad or not math.isfinite(val):
                return dict(base, status='UNSUPPORTED_BIAS', R_DS_on_ohm=None,
                            diagnostics=[f'{key} = {val} outside the supported domain {DOMAIN[key]} ({DOMAIN["source"]}).'])
        if self.prepared.get('body', {}).get('tied_to_external') == 'S' and vbs_v != 0.0:
            return dict(base, status='CONFLICTING_BIAS', R_DS_on_ohm=None,
                        diagnostics=['The bound Body net is the external Source net in the layout; VBS must be 0 V.'])
        try:
            if self.runtime is None:
                self.runtime = PspRuntime()
            self._count += 1
            kw = dict(timeout_s=timeout_s) if timeout_s else {}
            if getattr(self.problem.reduction, 'kind', None) == 'full_operator':
                from .partitioned_newton import solve_partitioned
                return_res = solve_partitioned(self.problem, self.problem.reduction, {'D': 0.0 if fixed_i else vds_v, 'S': 0.0, 'G': vgs_v, 'B': vbs_v},
                                               self.runtime, self.workdir / (f'op_{self._count:03d}' if label is None else label),
                                               corner=self.setup.corner, temperature_c=self.setup.temperature_c,
                                               current_drive={'D': id_target_a} if fixed_i else None, **kw)
            res = return_res if getattr(self.problem.reduction, 'kind', None) == 'full_operator' else solve_operating_point(self.problem, {'D': 0.0 if fixed_i else vds_v, 'S': 0.0, 'G': vgs_v, 'B': vbs_v}, self.runtime,
                                        self.workdir / f'op_{self._count:03d}' if label is None else self.workdir / label,
                                        corner=self.setup.corner, temperature_c=self.setup.temperature_c, options=options,
                                        current_drive={'D': id_target_a} if fixed_i else None, **kw)
        except BackendUnavailable as exc:
            return dict(base, status='BACKEND_UNAVAILABLE', R_DS_on_ohm=None, diagnostics=[str(exc)])
        v_full = res.pop('_v_full', None)
        if self.k > 1 and res.get('fingers'):
            res = _aggregate_segments(res)
        out = dict(base, **res)
        if fixed_i and out.get('external'):
            v = out['external']['voltages_v']; i_d = out['external']['currents_into_network_a']['D']
            vds_ext = v['D'] - v['S']
            out['bias']['VDS_v'] = vds_ext
            out['current_setpoint'] = dict(target_a=id_target_a, achieved_a=i_d, relative_error=abs(i_d - id_target_a) / abs(id_target_a),
                                           external_vds_v=vds_ext,
                                           method='ideal current source at the external drain, VDS solved by ngspice Newton (no rescaling)')
            lo, hi = DOMAIN['vds_v']
            if not lo < vds_ext <= hi + 1e-12:
                out['status'] = 'TARGET_UNREACHABLE'; out['R_DS_on_ohm'] = None
                out.setdefault('diagnostics', []).append(f'Target current needs VDS = {vds_ext:.6g} V outside the supported domain {DOMAIN["vds_v"]}')
                v_full = None
        out['width_segments'] = self.k
        out['backend'] = self.runtime.verify()
        out['model_boundary'] = self.prepared['model_boundary']
        if v_full is not None:
            sol = _Sol(v_full)
            out['fields'] = _field_summary(self.system, sol, self.stack_used, 1.0, keep_fields)
            out['fields']['note'] = 'Fields at the solved operating point (physical volts/amperes; no rescaling).'
            if keep_fields and out.get('status') in ('OK', 'NOT_ON_STATE', 'LOW_CURRENT'):
                out['_field'] = self.field_solution(v_full, out)
                out['field_recovery'] = out['_field'].meta['recovery']
        return out

    def field_solution(self, v_full, point):
        """FieldSolution on the ORIGINAL assembled FEM from the solved port voltages
        (v_I = -K_II^-1 K_IR v_R), with an independent recovery check."""
        import scipy.sparse.linalg as spla
        from .field_analysis import FieldSolution
        red = self.problem.reduction
        r = np.array([red.port_index[p] for p in red.ports])
        rec = dict(method='v_I = -K_II^-1 K_IR v_R on the original assembled matrix (Schur branches are not geometry)')
        if len(red.interior):
            m = red.matrix
            lu = spla.splu(m[red.interior][:, red.interior].tocsc(), permc_spec='COLAMD')
            v_ind = lu.solve(-(m[red.interior][:, r] @ v_full[r]))
            rec['independent_recovery_max_abs_v'] = float(np.max(np.abs(v_ind - v_full[red.interior])))
            rec['independent_recovery_method'] = 'separate SuperLU COLAMD/partial-pivot factorisation of K_II'
        res = red.matrix @ np.nan_to_num(v_full)
        rec['interior_kcl_max_abs_a'] = float(np.max(np.abs(res[red.interior]))) if len(red.interior) else 0.0
        rec['port_currents_original_vs_reduced_max_abs_a'] = float(np.max(np.abs(res[r] - (red.port_flow(v_full[r]) if hasattr(red, 'port_flow') else red.k_red @ v_full[r]))))
        b = point.get('bias', {})
        fs = FieldSolution(self.network, self.system, v_full, self.stack_used, 'mos_nonlinear',
                           dict(kind='operating_point', VDS_v=b.get('VDS_v'), VGS_v=b.get('VGS_v'), VBS_v=b.get('VBS_v'),
                                corner=self.setup.corner, temperature_c=self.setup.temperature_c, nonlinear=True),
                           {'D': red.port_index['pD'], 'S': red.port_index['pS']},
                           dict(mode='MOSFET_ON_RESISTANCE', temperature_c=self.setup.temperature_c, width_segments=self.k,
                                port_rows=[int(x) for x in r], recovery=rec, net_names=self.probe_nets,
                                gds_sha256=self.prepared['layout']['sha256'], mesh_size_um=self.setup.mesh_size_um,
                                circuit_sha256=point.get('simulator', {}).get('circuit_sha256'),
                                beol_temperature=self.prepared.get('beol_temperature')))
        rec['energy'] = fs.energy_check()
        return fs

    def solve_fixed_current(self, id_target_a, vgs_v, vbs_v=0.0, *, keep_fields=False, options=None, label=None, check_reachable=True,
                            timeout_s=None):
        """Fixed total drain current (SA-005 WP5). VGS, VBS and temperature fixed. The target is first
        checked against the current available at the domain edge VDS = DOMAIN max (fixed-voltage
        solve, cached): a larger target returns TARGET_UNREACHABLE; nothing is extrapolated or rescaled."""
        base = dict(schema='peoc.mos_extraction_point/1', mode='MOSFET_ON_RESISTANCE', control='fixed_current',
                    bias=dict(VDS_v=None, VGS_v=vgs_v, VBS_v=vbs_v, VS_v=0.0, ID_target_a=id_target_a), R_DS_on_ohm=None)
        if isinstance(id_target_a, bool) or not isinstance(id_target_a, (int, float)) or not math.isfinite(id_target_a) or id_target_a <= 0:
            return dict(base, status='INVALID_TARGET_CURRENT',
                        diagnostics=[f'Target drain current {id_target_a!r} must be finite and > 0 A (forward conduction only).'])
        if self.prepared is None:
            self.prepare()
        if self.prepared['status'] != 'PREPARED':
            return dict(base, status=self.prepared['status'], diagnostics=self.prepared['diagnostics'])
        if check_reachable:
            key = (vgs_v, vbs_v)
            cache = self.__dict__.setdefault('_imax', {})
            if key not in cache:
                cache[key] = self.solve(DOMAIN['vds_v'][1], vgs_v, vbs_v, options=options, timeout_s=timeout_s)
            edge = cache[key]
            i_max = (edge.get('external') or {}).get('currents_into_network_a', {}).get('D')
            base['reachability'] = dict(vds_edge_v=DOMAIN['vds_v'][1], i_d_at_edge_a=i_max, edge_status=edge.get('status'),
                                        rule='I_D(VDS) increases at fixed VGS, VBS; a target above I_D(VDS_max) cannot be delivered in the domain')
            if i_max is None:
                return dict(base, status=edge.get('status') or 'NOT_CONVERGED', diagnostics=['Domain-edge solve failed: reachability unknown.'])
            if id_target_a > i_max:
                return dict(base, status='TARGET_UNREACHABLE',
                            diagnostics=[f'Target {id_target_a:.6g} A exceeds I_D = {i_max:.6g} A at VDS = {DOMAIN["vds_v"][1]} V '
                                         f'(supported domain {DOMAIN["vds_v"]}); not extrapolated.'])
        out = self.solve(None, vgs_v, vbs_v, keep_fields=keep_fields, options=options, label=label, id_target_a=float(id_target_a),
                         timeout_s=timeout_s)
        if 'reachability' in base:
            out['reachability'] = base['reachability']
        return out

    def sweep(self, points, **kw):
        return [self.solve(*p, **kw) for p in points]


def _aggregate_segments(res):
    groups = {}
    for row in res['fingers']:
        groups.setdefault(row['device_id'].split('#')[0], []).append(row)
    totals = []
    for fid, rows in groups.items():
        totals.append(dict(device_id=fid, segments=len(rows), id_a=sum(r['id_a'] for r in rows),
                           ig_a=sum(r.get('ig_a', 0.0) for r in rows), ib_a=sum(r.get('ib_a', 0.0) for r in rows),
                           power_w=sum(r['power_w'] for r in rows),
                           vds_v_range=[min(r['vds_v'] for r in rows), max(r['vds_v'] for r in rows)],
                           vgs_v_range=[min(r['vgs_v'] for r in rows), max(r['vgs_v'] for r in rows)],
                           vbs_v_range=[min(r['vbs_v'] for r in rows), max(r['vbs_v'] for r in rows)]))
    ids = np.array([t['id_a'] for t in totals])
    res['segment_current_statistics'] = res['finger_current_statistics']
    res['finger_current_statistics'] = dict(n=len(ids), min_a=float(ids.min()), max_a=float(ids.max()), mean_a=float(ids.mean()),
                                            std_a=float(ids.std(ddof=0)), spread_relative=float((ids.max() - ids.min()) / ids.mean()),
                                            cv=float(ids.std(ddof=0) / ids.mean()),
                                            definitions='per finger: id = sum over its width segments of the drain-side pin current')
    res['finger_totals'] = totals
    return res


class _Sol:
    def __init__(self, v):
        self.potentials = np.nan_to_num(v); self.active = ~np.isnan(v)


def _interior_point(region):
    for poly in region.each():
        b = poly.bbox(); c = b.center()
        if poly.inside(c):
            return db.DPoint(c.x * 1e-5, c.y * 1e-5)
        for e in poly.each_edge():
            m = db.Point((e.p1.x + e.p2.x) // 2, (e.p1.y + e.p2.y) // 2)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = db.Point(m.x + dx * 10, m.y + dy * 10)
                if poly.inside(q):
                    return db.DPoint(q.x * 1e-5, q.y * 1e-5)
    raise MosConfigurationError('EMPTY_INTERSECTION', 'No interior point in footprint')


def _segment_patches(dp, sp_, k, name):
    """Split a finger's D and S Contact landings into k bins along the finger width."""
    def bb(ps):
        xs = [x for o, _ in ps for x, _ in o]; ys = [y for o, _ in ps for _, y in o]
        return min(xs), min(ys), max(xs), max(ys)
    x0, y0, x1, y1 = bb(list(dp) + list(sp_))
    dx0, dy0, dx1, dy1 = bb(dp)
    axis = 1 if (dy1 - dy0) >= (dx1 - dx0) else 0
    lo, hi = (y0, y1) if axis else (x0, x1)
    out = {'D': [[] for _ in range(k)], 'S': [[] for _ in range(k)], 'centre': []}
    for t, ps in (('D', dp), ('S', sp_)):
        for o, h in ps:
            c = sum(p[axis] for p in o) / len(o)
            j = min(int((c - lo) / (hi - lo) * k), k - 1) if hi > lo else 0
            out[t][j].append((o, h))
    for j in range(k):
        if not out['D'][j] or not out['S'][j]:
            raise MosConfigurationError('INVALID_SEGMENTATION', f'Finger {name}: width segment {j + 1}/{k} has no D or S Contact landing; '
                                        'use fewer segments')
        a = lo + (j + 0.5) * (hi - lo) / k
        out['centre'].append(((x0 + x1) / 2, a) if axis else (a, (y0 + y1) / 2))
    return out


def _round_patches(patches):
    return [(tuple((round(x, 12), round(y, 12)) for x, y in o), tuple(tuple((round(x, 12), round(y, 12)) for x, y in h) for h in hs))
            for o, hs in patches]


def _poly_area(ring):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))) / 2


def contact_groups(extraction, point):
    """Current through each ideal Contact group (one finger terminal, or one width segment of it)
    for the SEPARATELY LABELLED uniform-sharing approximation of the EM report. Contact
    resistance and the current split between the cuts of a group are not modelled."""
    out = []
    k = getattr(extraction, 'k', 1)
    for f in point.get('fingers', []):
        fid = f['device_id'].split('#')[0]
        n = extraction.contacts_per_terminal.get(fid, {})
        for pin in ('D', 'S'):
            cuts = n.get(pin)
            out.append(dict(name=f"{f['device_id']}:{pin}", current_a=f['currents_into_pins_a'][pin],
                            n_cuts=(cuts // k if cuts and cuts % k == 0 else None), segments=k))
    return out


def to_json(result, path=None):
    from .probe_extraction import to_json as _tj
    return _tj(result, path)
