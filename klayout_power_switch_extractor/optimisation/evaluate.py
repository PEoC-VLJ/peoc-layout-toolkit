"""SA-006 lean candidate evaluation: actual nonlinear fixed-current PSP solve per distinct layout.

Per candidate: write the analysis GDS (never the source), independent invariant checks, one
prepare (mesh + network of the CANDIDATE geometry), then for every declared operating point a
fixed-current solve (ideal current source, reachability check at the VDS domain edge, no
rescaling), conservation, power partition, local bias / current sharing and the scoped EM
evaluation. No rendering, screenshots or raw field export (finalists only).

Cache: key = SHA-256 over the canonical Metal3 geometry hash, the source GDS hash (all other
layers are verified identical), the full evaluation settings, the stack values, the PSP runtime
fingerprint and the SHA-256 of every solver/geometry/EM source file. A cached entry is reused
only if every stored key field matches; a changed geometry, operating point, mesh, model or
code version is a miss (field results are never reused across them)."""
from __future__ import annotations
import hashlib
import json
import math
import os
import time
import traceback
from dataclasses import dataclass, asdict, field
from pathlib import Path

import numpy as np

from . import geometry as G
from . import em_scope

EVALUATOR_VERSION = 'sa006-evaluate/1'
PKG = Path(__file__).resolve().parents[1]
CODE_FILES = ['optimisation/geometry.py', 'optimisation/em_scope.py', 'optimisation/evaluate.py', 'resistance/mos_extraction.py',
              'resistance/mos_coupled.py', 'resistance/partitioned_newton.py', 'resistance/sparse_reduction.py',
              'resistance/physical_network.py', 'resistance/sparse_fem.py', 'resistance/field_analysis.py',
              'resistance/em_screening.py', 'geometry/conforming.py', 'geometry/mesh.py']


@dataclass(frozen=True)
class EvalSettings:
    currents_a: tuple                  # fixed-current operating points (A), e.g. (I_ref, I_low)
    vgs_v: float = 1.2
    vbs_v: float = 0.0
    h_um: float = 0.15
    mesh_size_by_layer: tuple = ()
    backend: str = 'partitioned'
    segments: str = 'contacts'
    corner: str = 'mos_tt'
    temperature_c: float = 27.0
    beol_temperature_model: str = 'reference'
    em_pitch_um: float = 0.1
    fixed_voltages_v: tuple = ()       # optional secondary protocol (fixed VDS)
    timeout_s: float = 3600.0
    local_points: int = 0              # 0 = default mesh budget

    def to_json(self):
        return asdict(self)


def code_fingerprint():
    h = hashlib.sha256(EVALUATOR_VERSION.encode())
    for rel in CODE_FILES:
        h.update(rel.encode()); h.update((PKG / rel).read_bytes())
    return h.hexdigest()


def stack_fingerprint(stack):
    def val(o):
        return {k: v for k, v in vars(o).items() if isinstance(v, (int, float, str, tuple, list, type(None)))}
    d = dict(c={k: val(v) for k, v in sorted(stack.conductors.items())}, v={k: val(v) for k, v in sorted(stack.cuts.items())},
             p=stack.provenance.get('profile_sha256'))
    return hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()


def runtime_fingerprint(runtime=None):
    from ..resistance.mos_coupled import PspRuntime
    rt = (runtime or PspRuntime()).verify()
    return dict(ngspice_sha256=rt['ngspice_sha256'], osdi_sha256=rt['osdi_sha256'], pdk_commit=rt['pdk_commit'])


def cache_key(struct, cand_hash, settings, stack_fp, runtime_fp, code_fp):
    fields = dict(geometry_hash=cand_hash, source_sha256=struct.gds_sha256, settings=settings.to_json(), stack=stack_fp,
                  runtime=runtime_fp, code=code_fp)
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest(), fields


class Cache:
    def __init__(self, root):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.hits = self.misses = self.refused = 0

    def get(self, key, fields):
        p = self.root / f'{key}.json'
        if not p.is_file():
            self.misses += 1
            return None
        rec = json.loads(p.read_text(encoding='utf8'))
        if rec.get('cache_fields') != json.loads(json.dumps(fields)):
            self.refused += 1                          # stale or corrupted entry: never reused
            return None
        self.hits += 1
        return rec

    def put(self, key, fields, rec):
        rec = dict(rec, cache_key=key, cache_fields=fields)
        (self.root / f'{key}.json').write_text(json.dumps(_clean(rec), indent=1, default=str), encoding='utf8')
        return rec


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items() if not str(k).startswith('_')}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def _segment_stats(point):
    segs = [f for f in point.get('fingers', []) if f.get('kind') == 'psp']
    if not segs:
        return None
    ids = np.array([f['id_a'] for f in segs]); vds = np.array([f['vds_v'] for f in segs]); vgs = np.array([f['vgs_v'] for f in segs])
    st = lambda a: dict(min=float(a.min()), max=float(a.max()), mean=float(a.mean()), std=float(a.std()),
                        spread_relative=float((a.max() - a.min()) / abs(a.mean())) if a.mean() else None)
    return dict(segments=len(segs), segment_id_a=st(ids), segment_vds_v=st(vds), segment_vgs_v=st(vgs),
                definitions='segment = one PSP instance per contact row; id = drain-side pin current; local VDS/VGS from the solved pin '
                            'voltages (VGS = V_G - V(source-side pin)); spread = (max - min)/mean')


def fixed_regions(struct):
    """Landmark windows (identical for every candidate) for region-averaged field checks."""
    s0 = struct.stripes[0]; d_last = struct.stripes[-1]
    c1 = struct.stripes[1]
    xc = 0.5 * (c1.x0 + c1.x1)
    return {
        'M3_S_stripe0_lead': ('30/0', (s0.x0 + 0.2, struct.y_sh + 0.5, s0.x1 - 0.2, s0.via_rows[0][0] - 0.3)),
        'M3_D_stripe_last_lead': ('30/0', (d_last.x0 + 0.2, d_last.via_rows[-1][1] + 0.3, d_last.x1 - 0.2, struct.y_dh - 0.5)),
        'M3_S_header_col1_inner_1um': ('30/0', (xc - 0.15, struct.y_sh - 0.9, xc + 0.15, struct.y_sh - 0.1)),
        'M2_S_bus_row0_under_stripe0': ('10/0', (s0.x0 + 0.5, s0.via_rows[0][0] + 0.1, s0.x1 - 0.5, s0.via_rows[0][1] - 0.1)),
    }


def point_metrics(c, i_target, r_ideal=None):
    out = dict(status=c.get('status'), control=c.get('control'), bias=c.get('bias'), R_DS_on_ohm=c.get('R_DS_on_ohm'),
               current_setpoint=c.get('current_setpoint'), reachability=c.get('reachability'), diagnostics=c.get('diagnostics'),
               on_state_check=c.get('on_state_check'), timings_s=c.get('timings_s'))
    if not c.get('external'):
        return out
    v = c['external']['voltages_v']; i = c['external']['currents_into_network_a']
    vds = v['D'] - v['S']
    pw = c['power']
    p_ds = i['D'] * vds
    by = pw.get('P_metal_by_layer_w', {})
    out.update(V_DS_v=vds, I_D_a=i['D'], I_G_a=i.get('G'), I_B_a=i.get('B'), I_S_a=i.get('S'), P_DS_w=p_ds,
               P_all_terminals_w=pw['P_external_w'], P_devices_w=pw['P_devices_w'], P_metals_w=pw.get('P_metals_w'),
               P_vias_w=pw.get('P_vias_w'), P_metal_by_layer_w=by, power_balance_relative=pw.get('balance_relative'),
               kcl_max_relative=c['kcl']['max_relative'],
               setpoint_relative_error=abs(i['D'] - i_target) / i_target,
               R_equivalent_ohm=dict(devices=pw['P_devices_w'] / i['D'] ** 2, metals=(pw.get('P_metals_w') or 0) / i['D'] ** 2,
                                     vias=(pw.get('P_vias_w') or 0) / i['D'] ** 2,
                                     by_layer={k: p / i['D'] ** 2 for k, p in by.items()},
                                     definition='P_part / I_D^2 (energy-equivalent contribution; parts sum to P_all/I_D^2)'),
               finger_current_statistics=c.get('finger_current_statistics'), segments=_segment_stats(c))
    if r_ideal:
        out['R_ideal_ohm'] = r_ideal
        out['R_excess_ohm'] = c['R_DS_on_ohm'] - r_ideal
        out['R_excess_definition'] = 'R_DS(on) - R_ideal (all PSP segments at the external bias); NOT equal to P_metal / I^2'
    return out


def _peak_rss():
    try:
        import psutil
        p = psutil.Process()
        return p.memory_info().rss + sum(ch.memory_info().rss for ch in p.children(recursive=True))
    except Exception:
        return None



def _failure_context(workdir, prep=None):
    """Diagnostic snapshot attached to failed evaluations only (SA-012 s.9: diagnostic capture; acceptance unchanged)."""
    import shutil as _sh
    ctx = dict(time=time.strftime('%Y-%m-%dT%H:%M:%S'), workdir=str(workdir))
    try:
        import psutil
        ctx['available_memory_bytes'] = psutil.virtual_memory().available
    except Exception as exc:                                  # pragma: no cover
        ctx['available_memory_bytes'] = f'unavailable: {exc}'
    try:
        ctx['free_disk_bytes'] = _sh.disk_usage(str(workdir)).free
    except OSError as exc:                                    # pragma: no cover
        ctx['free_disk_bytes'] = f'unavailable: {exc}'
    if prep is not None:
        ctx['prepare'] = {k: prep.get(k) for k in ('status', 'diagnostics', 'warnings', 'timings_s', 'lvs')}
    logs = []
    for pat in ('**/*.log', '**/ngspice*.out', '**/*.err'):
        for f in sorted(Path(workdir).glob(pat), key=lambda q: q.stat().st_mtime)[-3:]:
            try:
                logs.append(dict(path=str(f), tail=f.read_text(errors='replace')[-2000:]))
            except OSError:
                pass
    ctx['log_tails'] = logs[-5:]
    return ctx

class Evaluator:
    def __init__(self, struct, settings, workdir, *, stack=None, runtime=None, cache=None, gate=None, body=None, keep=False):
        from ..profiles.canonical import load_canonical
        from ..resistance.mos_coupled import PspRuntime
        from ..resistance.mos_extraction import NetBinding
        self.struct, self.settings = struct, settings
        self.workdir = Path(workdir); self.workdir.mkdir(parents=True, exist_ok=True)
        self.stack = stack or load_canonical()
        self.runtime = runtime or PspRuntime()
        self.cache = cache or Cache(self.workdir / 'cache')
        self.gate = gate or NetBinding('marker', '9002/0'); self.body = body or NetBinding('marker', '9003/0')
        self.fp = dict(stack=stack_fingerprint(self.stack), runtime=runtime_fingerprint(self.runtime), code=code_fingerprint())
        self.r_ideal = {}
        self.keep = keep
        self.evaluations = 0

    def key(self, cand_hash, settings=None):
        return cache_key(self.struct, cand_hash, settings or self.settings, self.fp['stack'], self.fp['runtime'], self.fp['code'])

    def _extraction(self, gds, tag, settings):
        from ..geometry.conforming import MeshBudget
        from ..resistance.mos_extraction import MosOnResistanceExtraction, MosSetup
        kw = {}
        if settings.local_points:
            kw['mesh_budget'] = MeshBudget(max_local_points=settings.local_points)
        setup = MosSetup(gate=self.gate, body=self.body, mesh_size_um=settings.h_um, width_segments=settings.segments,
                         backend=settings.backend, corner=settings.corner, temperature_c=settings.temperature_c,
                         beol_temperature_model=settings.beol_temperature_model, mesh_size_by_layer=tuple(settings.mesh_size_by_layer), **kw)
        return MosOnResistanceExtraction(gds, self.stack, setup, workdir=self.workdir / 'runs' / tag, runtime=self.runtime)

    def ideal(self, x, i_target, settings):
        k = (round(i_target, 15), settings.vgs_v, settings.vbs_v, settings.corner, settings.temperature_c)
        if k not in self.r_ideal:
            from ..resistance.mos_coupled import CoupledProblem, FingerDevice, solve_operating_point
            groups = {}
            for f in x.problem.fingers:
                key = (f.model, f.w_um, f.l_um, f.ng, round(f.m, 15), tuple(sorted((f.geometry or {}).items())) if f.geometry else None)
                groups.setdefault(key, []).append(f)
            devs = []
            for i, (key, fs) in enumerate(groups.items()):
                f = fs[0]
                devs.append(FingerDevice(f'class{i}', {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'}, 'D', 'psp', f.model, f.w_um, f.l_um,
                                         f.ng, f.m * len(fs), dict(f.geometry) if f.geometry else None))
            prob = CoupledProblem(None, devs, {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'})
            res = solve_operating_point(prob, {'D': 0.0, 'S': 0.0, 'G': settings.vgs_v, 'B': settings.vbs_v}, self.runtime,
                                        self.workdir / 'ideal' / f'{len(self.r_ideal)}', corner=settings.corner,
                                        temperature_c=settings.temperature_c, current_drive={'D': i_target})
            self.r_ideal[k] = res.get('R_DS_on_ohm')
        return self.r_ideal[k]

    def evaluate(self, cand, *, settings=None, family=None, label='', cancel=None):
        """-> record (dict). status: OK | REJECTED_GEOMETRY | <solver status> | EVALUATION_FAILED."""
        settings = settings or self.settings
        t0 = time.time()
        rec = dict(schema='peoc.sa006.evaluation/1', label=label, geometry_hash=cand.geometry_hash, candidate=cand.summary(),
                   settings=settings.to_json(), fingerprints=self.fp)
        if cand.status != 'GENERATED':
            return dict(rec, status='REJECTED_GEOMETRY', reasons=cand.reasons, electrical=False)
        key, fields = self.key(cand.geometry_hash, settings)
        hit = self.cache.get(key, fields)
        if hit is not None:
            return dict(hit, cache='HIT', label=label or hit.get('label'))
        gds = self.workdir / 'candidates' / f'{cand.geometry_hash[:16]}.gds'
        if not gds.is_file():
            G.write_gds(self.struct, cand, gds, provenance=dict(label=label))
        inv = G.check_invariants(self.struct, gds, family=family)
        rec.update(gds=str(gds), gds_sha256=G.sha256(gds), invariants=dict(ok=inv['ok'], failed=[k for k, v in inv['checks'].items() if not v['ok']]))
        if not inv['ok']:
            rec.update(status='REJECTED_GEOMETRY', reasons=[f'invariant {k} failed' for k in rec['invariants']['failed']], electrical=False)
            return self.cache.put(key, fields, rec)
        rec.update(self._solve(gds, cand.geometry_hash[:16], settings, cand=cand, cancel=cancel))
        rec['wall_s'] = time.time() - t0
        rec['peak_rss_bytes'] = _peak_rss()
        rec['cache'] = 'MISS'
        self.evaluations += 1
        if rec['status'] in ('OK', 'TARGET_UNREACHABLE', 'PARTIAL'):
            return self.cache.put(key, fields, rec)
        return rec                                       # failures are archived by the caller, not cached

    def _solve(self, gds, tag, settings, *, cand=None, desc=None, cancel=None):
        out = dict(points=[], electrical=True)
        try:
            x = self._extraction(gds, tag, settings)
            t = time.time(); prep = x.prepare(); out['prepare_s'] = time.time() - t
            out['prepare_status'] = prep['status']
            if prep['status'] != 'PREPARED':
                out.update(status='RESOURCE_LIMIT' if prep['status'] in ('MESH_RESOURCE_LIMIT', 'RESOURCE_LIMIT', 'EXCESSIVE_PORTS')
                           else 'EVALUATION_FAILED', diagnostics=prep['diagnostics'], failure_stage='prepare',
                           failure_context=_failure_context(self.workdir, prep))
                return out
            out['mesh'] = dict(triangles=prep['numerics']['triangles'], h_um=settings.h_um, segments=len(x.problem.fingers))
            desc = desc or em_scope.describe(self.struct, cand)
            statuses = []
            for i_t in settings.currents_a:
                if cancel and cancel():
                    out.update(status='CANCELLED'); return out
                t = time.time()
                c = x.solve_fixed_current(i_t, settings.vgs_v, settings.vbs_v, keep_fields=True, timeout_s=settings.timeout_s)
                pm = point_metrics(c, i_t, self.ideal(x, i_t, settings) if c.get('status') == 'OK' else None)
                pm['I_target_a'] = i_t
                if c.get('status') == 'OK' and c.get('_field') is not None:
                    fs = c['_field']
                    pm['em'] = em_scope.evaluate(fs, self.struct, desc, self.stack, net_current_a=i_t, pitch_um=settings.em_pitch_um)
                    pm['regions'] = {}
                    for n, (lay, b) in fixed_regions(self.struct).items():
                        ra = fs.region_average(lay, [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
                        pm['regions'][n] = dict(mean_K_a_per_um=ra.get('mean_of_magnitude_K_a_per_um'), metal_area_um2=ra.get('metal_area_um2'),
                                                flagged_area_um2=ra.get('flagged_area_um2'))
                    pm['raw_max_K_a_per_um'] = {k: dict(value=v['K_a_per_um'], flags=v['flags']) for k, v in fs.raw_maxima().items()}
                    if self.keep:
                        pm['_field'] = fs
                pm['solve_s'] = time.time() - t
                out['points'].append(pm)
                statuses.append(c.get('status'))
            for v in settings.fixed_voltages_v:
                p = x.solve(v, settings.vgs_v, settings.vbs_v, timeout_s=settings.timeout_s)
                out.setdefault('fixed_voltage', []).append(point_metrics(p, (p.get('external') or {}).get('currents_into_network_a', {}).get('D') or 1.0))
            out['status'] = 'OK' if all(s == 'OK' for s in statuses) else (
                'TARGET_UNREACHABLE' if all(s in ('OK', 'TARGET_UNREACHABLE') for s in statuses) else
                next(s for s in statuses if s != 'OK'))
            if self.keep:
                out['_extraction'] = x
        except Exception as exc:
            out.update(status='EVALUATION_FAILED', diagnostics=[f'{type(exc).__name__}: {exc}'], traceback=traceback.format_exc(),
                       failure_stage='exception', failure_context=_failure_context(self.workdir))
        if out.get('status') not in (None, 'OK', 'TARGET_UNREACHABLE', 'PARTIAL', 'CANCELLED') and 'failure_context' not in out:
            out['failure_stage'] = 'solve'
            out['failure_context'] = _failure_context(self.workdir)
            out['point_diagnostics'] = [dict(status=p_.get('status'), diagnostics=p_.get('diagnostics')) for p_ in out.get('points', [])]
        return out

    def evaluate_source(self, gds, *, settings=None, label=''):
        """Independent baseline (e.g. the SA-005 manual taper): the source layout itself, recognised
        for its topology-aware EM description, evaluated without regeneration."""
        settings = settings or self.settings
        struct = G.recognise(gds)
        t0 = time.time()
        key, fields = cache_key(struct, 'SOURCE:' + struct.gds_sha256, settings, self.fp['stack'], self.fp['runtime'], self.fp['code'])
        hit = self.cache.get(key, fields)
        if hit is not None:
            return dict(hit, cache='HIT')
        saved = self.struct
        self.struct = struct
        try:
            rec = dict(schema='peoc.sa006.evaluation/1', label=label, geometry_hash='SOURCE:' + struct.gds_sha256, gds=str(gds),
                       gds_sha256=struct.gds_sha256, settings=settings.to_json(), fingerprints=self.fp, source_layout=True,
                       header_steps=struct.headers)
            rec.update(self._solve(Path(gds), 'src_' + struct.gds_sha256[:12], settings, desc=em_scope.describe(struct)))
        finally:
            self.struct = saved
        rec['wall_s'] = time.time() - t0; rec['peak_rss_bytes'] = _peak_rss(); rec['cache'] = 'MISS'
        if rec['status'] in ('OK', 'TARGET_UNREACHABLE'):
            return self.cache.put(key, fields, rec)
        return rec
