"""Shared helpers for the SA-005 evidence scripts (benchmarks, metrics, resource-budgeted workers)."""
from __future__ import annotations
import json
import math
import os
import platform
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import (MosOnResistanceExtraction, MosSetup, NetBinding,  # noqa: E402
                                                                      DOMAIN)
from klayout_power_switch_extractor.resistance.field_analysis import _clean  # noqa: E402

BENCH = ROOT / 'Examples/sa005_benchmarks'
EVID = ROOT / 'docs/SA-005/evidence'
RAW = ROOT / 'validation/sa005'
GATE, BODY = NetBinding('marker', '9002/0'), NetBinding('marker', '9003/0')
FAMILY = ['PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG1000']
FINGERS = dict(PS_NG10=10, PS_NG50=50, PS_NG200=200, PS_NG1000=1000, PS_NG50_TAPER=50, PS_NG200_TAPER=200)
I_PER_FINGER_A = 0.6e-3     # matched-current operating point: 0.6 mA per physical finger (inside the VDS domain for the family)


def save(name, obj):
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / name).write_text(json.dumps(_clean(obj), indent=1, default=str), encoding='utf8')


def load(name):
    p = EVID / name
    return json.loads(p.read_text(encoding='utf8')) if p.is_file() else None


def generation(name):
    return json.loads((BENCH / 'generation.json').read_text())[name]['layout']


def environment():
    import scipy
    try:
        import psutil
        mem = psutil.virtual_memory().total
    except Exception:
        mem = None
    from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime
    try:
        rt = PspRuntime().verify()
        rt = dict(ngspice=rt['ngspice'], ngspice_sha256=rt['ngspice_sha256'], osdi_sha256=rt['osdi_sha256'], pdk_commit=rt['pdk_commit'])
    except Exception as exc:  # recorded, not hidden
        rt = dict(error=str(exc))
    return dict(platform=platform.platform(), processor=platform.processor(), logical_cpus=os.cpu_count(),
                ram_bytes=mem, python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__, runtime=rt)


def extraction(name, *, h=0.15, backend='auto', segments='contacts', corner='mos_tt', temperature_c=27.0, stack=None, tag=None,
               h_by_layer=(), lvs_bundle=None, **kw):
    setup = MosSetup(gate=GATE, body=BODY, mesh_size_um=h, width_segments=segments, backend=backend, corner=corner,
                     temperature_c=temperature_c, mesh_size_by_layer=tuple(h_by_layer), **kw)
    tag = tag or f'{name}_h{h}_{backend}_{segments}_{corner}_{temperature_c}'
    x = MosOnResistanceExtraction(BENCH / f'{name}.gds', stack or load_canonical(), setup, workdir=RAW / tag, lvs_bundle=lvs_bundle)
    return x


def counts(x, prep):
    net, sysm = x.network, x.system
    red = x.problem.reduction
    original = int(sum(m.node_count for m in net.meshes.values()))
    out = dict(physical_fingers=len(prep['fingers']), semiconductor_segments=len(x.problem.fingers), width_segments=x.k,
               fem_triangles=prep['numerics']['triangles'], original_mesh_nodes=original,
               independent_dofs_after_contraction=len(net.nodes), active_dofs=int(sysm.matrix.shape[0] - len(red.excluded)),
               retained_ports=len(red.true_ports) if hasattr(red, 'true_ports') else len(red.ports),
               sparse_matrix_nnz=int(sysm.matrix.nnz), vias=len(sysm.lumped), backend=prep['electrical_backend'])
    kind = getattr(red, 'kind', 'dense_schur')
    if kind == 'full_operator':
        out['reduced_operator'] = dict(kind='none (partitioned Newton on the original operator)')
    elif kind == 'sparse_static_condensation':
        out['reduced_operator'] = dict(kind=kind, dimension=int(red.k_red.shape[0]), nnz=int(red.k_red.nnz),
                                       off_diagonal_pairs=red.checks['reduced_off_diagonals'], levels=len(red.checks['levels']))
    else:
        k = red.k_red
        off = k - np.diag(np.diag(k))
        out['reduced_operator'] = dict(kind='dense Schur complement onto the ports', dimension=int(k.shape[0]), stored_entries=int(k.size),
                                       nonzero_off_diagonal_pairs=int((off != 0).sum() // 2), dense_bytes=int(k.nbytes),
                                       recovery_matrix_bytes=int(red.x.nbytes) if red.x is not None else 0)
    return out


def segment_stats(point):
    segs = [f for f in point.get('fingers', []) if f.get('kind') == 'psp']
    ids = np.array([f['id_a'] for f in segs]); vds = np.array([f['vds_v'] for f in segs]); vgs = np.array([f['vgs_v'] for f in segs])
    st = lambda a: dict(min=float(a.min()), max=float(a.max()), mean=float(a.mean()), std=float(a.std()),
                        spread_relative=float((a.max() - a.min()) / abs(a.mean())) if a.mean() else None) if len(a) else None
    v = point['external']['voltages_v']
    drain_pin = np.array([f['pin_voltages_v'][f['drain_side_pin']] for f in segs])
    src_pin = np.array([f['pin_voltages_v']['S' if f['drain_side_pin'] == 'D' else 'D'] for f in segs])
    return dict(segments=len(segs), segment_id_a=st(ids), segment_vds_v=st(vds), segment_vgs_v=st(vgs),
                drain_side_drop_v=dict(max=float(v['D'] - drain_pin.min()), mean=float(v['D'] - drain_pin.mean())),
                source_side_rise_v=dict(max=float(src_pin.max() - v['S']), mean=float(src_pin.mean() - v['S'])),
                finger_current_statistics=point.get('finger_current_statistics'),
                definitions='drain-side drop = V_D,ext - V(drain-side pin); source-side rise = V(source-side pin) - V_S,ext '
                            '(the metal + via voltage drops seen by each segment); local VGS = V_G - V(source-side pin)')


def point_summary(point):
    keys = ('status', 'control', 'bias', 'R_DS_on_ohm', 'current_setpoint', 'reachability', 'energy_equivalent_resistance_ohm',
            'on_state_check', 'width_segments', 'diagnostics', 'timings_s', 'circuit_size')
    out = {k: point.get(k) for k in keys if k in point}
    if point.get('external'):
        out['external'] = point['external']
        out['kcl_max_relative'] = point['kcl']['max_relative']
        out['power'] = {k: point['power'].get(k) for k in ('P_external_w', 'P_devices_w', 'P_metals_w', 'P_vias_w', 'P_metal_by_layer_w',
                                                             'balance_relative')}
        out['segments'] = segment_stats(point)
    sim = point.get('simulator') or {}
    out['simulator'] = {k: sim.get(k) for k in ('status', 'backend', 'wall_s', 'iterations', 'evaluations', 'evaluation_wall_s',
                                                 'linear_solve_s', 'opvar_source', 'chunks') if k in sim}
    return out


def em_summary(rep):
    if not rep:
        return None
    out = dict(status=rep.get('status'), counts=rep.get('counts'), identified_sections=len(rep.get('sections', [])),
               via_arrays=len(rep.get('arrays', [])), contact_level=rep.get('contacts', {}).get('status'))
    utils = []
    for row in rep.get('sections', []):
        if row.get('utilisation') is not None and row.get('status') in ('PASS', 'FAIL'):
            utils.append(('metal', row.get('layer_name'), row['utilisation']))
    for row in rep.get('vias', []):
        if row.get('utilisation') is not None and row.get('status') in ('PASS', 'FAIL'):
            utils.append(('via', row.get('cut_name'), row['utilisation']))
    out['max_resolved_utilisation'] = max((u for _, _, u in utils), default=None)
    by = {}
    for kind, nm, u in utils:
        by[nm] = max(by.get(nm, 0.0), u)
    out['max_resolved_utilisation_by_layer'] = by
    worst = sorted((r for r in rep.get('arrays', []) if r.get('max_utilisation') is not None), key=lambda r: -r['max_utilisation'])[:5]
    out['worst_via_arrays'] = [{k: r.get(k) for k in ('cut_name', 'n_cuts', 'net', 'total_abs_current_a', 'max_utilisation',
                                                      'mean_utilisation', 'n_exceeding', 'bbox_um', 'status')} for r in worst]
    worst_s = sorted((r for r in rep.get('sections', []) if r.get('utilisation') is not None and r['status'] in ('PASS', 'FAIL')),
                     key=lambda r: -r['utilisation'])[:5]
    out['worst_sections'] = [{k: r.get(k) for k in ('layer_name', 'conductor_width_um', 'I_consistent_a', 'utilisation', 'axis',
                                                    'position_um', 'p0_um', 'p1_um', 'status')} for r in worst_s]
    return out


# ------------------------------------------------------------------ ideal (equipotential) PSP reference
def ideal_reference(x, vds_v=None, vgs_v=1.2, vbs_v=0.0, *, id_target_a=None, workdir=None):
    """All segment instances at the SAME external bias (no BEOL). Instances with identical
    parameters are grouped into one official-wrapper instance with m = count * m_segment
    (exact for identical devices at identical bias). Fixed voltage or fixed current."""
    from klayout_power_switch_extractor.resistance.mos_coupled import CoupledProblem, FingerDevice, solve_operating_point, PspRuntime
    groups = {}
    for f in x.problem.fingers:
        key = (f.model, f.w_um, f.l_um, f.ng, round(f.m, 15), tuple(sorted((f.geometry or {}).items())) if f.geometry else None)
        groups.setdefault(key, []).append(f)
    devs = []
    for i, (key, fs) in enumerate(groups.items()):
        f = fs[0]
        devs.append(FingerDevice(f'class{i}', {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'}, 'D', 'psp', f.model, f.w_um, f.l_um, f.ng,
                                 f.m * len(fs), dict(f.geometry) if f.geometry else None))
    prob = CoupledProblem(None, devs, {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'})
    rt = x.runtime or PspRuntime()
    wd = Path(workdir or (x.workdir / f'ideal_{int(time.time() * 1000)}'))
    res = solve_operating_point(prob, {'D': 0.0 if id_target_a else vds_v, 'S': 0.0, 'G': vgs_v, 'B': vbs_v}, rt, wd, corner=x.setup.corner,
                                temperature_c=x.setup.temperature_c, current_drive={'D': id_target_a} if id_target_a else None)
    out = dict(status=res['status'], R_ideal_ohm=res.get('R_DS_on_ohm'), classes=len(groups),
               class_counts=[len(v) for v in groups.values()],
               external=res.get('external'), definition='all PSP segment instances at the external terminal bias (equipotential '
                                                       'interconnect); identical instances grouped (m = count x m_segment)')
    if res.get('external'):
        v = res['external']['voltages_v']; i = res['external']['currents_into_network_a']
        out.update(VDS_v=v['D'] - v['S'], I_D_a=i['D'])
    return out


# ------------------------------------------------------------------ resource-budgeted worker processes
def run_budgeted(args, *, wall_s, mem_gb, log_path, progress_path):
    """Run `python tools/sa005/worker.py <args>` with a wall-time and process-tree memory budget.
    Returns dict(status=COMPLETED|CAPACITY_LIMIT_TIME|CAPACITY_LIMIT_MEMORY|FAILED, peak_tree_rss_bytes, wall_s, last_stage)."""
    import psutil
    progress_path = Path(progress_path); progress_path.parent.mkdir(parents=True, exist_ok=True)
    if progress_path.exists():
        progress_path.unlink()
    log = open(log_path, 'w', encoding='utf8')
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, str(ROOT / 'tools/sa005/worker.py'), *map(str, args), '--progress', str(progress_path)],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    p = psutil.Process(proc.pid)
    peak, status = 0, None
    while proc.poll() is None:
        try:
            rss = p.memory_info().rss + sum(c.memory_info().rss for c in p.children(recursive=True))
        except psutil.Error:
            rss = 0
        peak = max(peak, rss)
        if rss > mem_gb * 2 ** 30:
            status = 'CAPACITY_LIMIT_MEMORY'
        elif time.time() - t0 > wall_s:
            status = 'CAPACITY_LIMIT_TIME'
        if status:
            for c in p.children(recursive=True):
                try:
                    c.kill()
                except psutil.Error:
                    pass
            proc.kill()
            break
        time.sleep(0.5)
    proc.wait()
    log.close()
    prog = json.loads(progress_path.read_text()) if progress_path.is_file() else {}
    if status is None:
        status = 'COMPLETED' if proc.returncode == 0 else 'FAILED'
    return dict(status=status, returncode=proc.returncode, peak_tree_rss_bytes=peak, wall_s=time.time() - t0,
                last_stage=prog.get('stage'), stages=prog.get('stages'), budget=dict(wall_s=wall_s, mem_gb=mem_gb), log=str(log_path))
