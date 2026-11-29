"""SA-007 Test D: independent coupled reference for the PSP/network coupling (WP2B).

    python tools/sa007/coupled_reference.py  -> docs/SA-007/evidence/test_d_coupled_reference.json

Equivalent network (declared in docs/SA-007/evidence/experimental_declaration.md): four sg13_lv_nmos segments
(w 2.5 um, l 0.13 um), drain ladder D_ext-R_d1-d1-...-d4, source ladder in the opposite direction S_ext-R_s1-s4-...-s1.
This tests the COUPLING (network + official PSP + Newton/fixed-current), not geometry extraction.

Reference: complete netlist written here (plain resistors, four instances of the official wrapper, same pinned ngspice
and OSDI), own driver, own raw-file parser and own KCL / power post-processing; no project import is used for it.
Existing paths: (a) reduce_passive + solve_operating_point (coupled ngspice with the exact multiport);
(b) FullOperator + solve_partitioned (isolated PSP evaluations, Newton on the operator). In the existing paths every
resistor is split into 4 equal sub-resistors, so the Schur reduction eliminates interior nodes; the reference uses
single resistors (different assembly)."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-007/evidence/test_d_coupled_reference.json'
WORK = ROOT / 'validation/sa007/coupled'
BACKEND = ROOT / 'validation/dev4/backend.json'
RD, RSRC = [2.0, 4.0, 4.0, 4.0], [2.0, 4.0, 4.0, 4.0]
W_UM, L_UM, N = 2.5, 0.13, 4
VG, VB = 1.2, 0.0
OPTS = dict(reltol=1e-10, abstol=1e-15, vntol=1e-12)
SPLIT = 4
TOL = dict(ref_conservation=1e-6, linear=1e-9, coupled_rel=1e-6, coupled_v=1e-8, part_rel=1e-5, part_v=1e-6, setpoint=1e-9)
NODES = ['nD'] + [f'd{k}' for k in range(1, N + 1)] + ['nS'] + [f's{k}' for k in range(1, N + 1)]


def resistors():
    """[(a, b, R)] of the declared network."""
    out = []
    prev = 'nD'
    for k in range(N):
        out.append((prev, f'd{k + 1}', RD[k])); prev = f'd{k + 1}'
    prev = 'nS'
    for k in range(N):                              # opposite direction: S_ext next to segment 4
        out.append((prev, f's{N - k}', RSRC[k])); prev = f's{N - k}'
    return out


# ------------------------------------------------------------------ independent reference (no project import)
def sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def runtime_paths():
    b = json.loads(BACKEND.read_text(encoding='utf8'))
    base = BACKEND.parent
    exe = (base / b['ngspice']['path']).resolve(); osdi = (base / b['osdi']['path']).resolve()
    pdk = (base / b['pdk_root']).resolve()
    assert sha(exe) == b['ngspice']['sha256'] and sha(osdi) == b['osdi']['sha256'], 'pinned runtime hash mismatch'
    return exe, osdi, pdk, b


def parse_raw(path):
    lines = Path(path).read_text(errors='replace').splitlines()
    names, vals, mode = [], [], None
    for ln in lines:
        s = ln.strip()
        if s.startswith('Variables:'):
            mode = 'var'; continue
        if s.startswith('Values:'):
            mode = 'val'; continue
        if mode == 'var' and s:
            f = s.split()
            if f[0].isdigit():
                names.append(f[1].lower())
        elif mode == 'val' and s:
            f = s.split()
            vals.append(float(f[-1]))
    return dict(zip(names, vals))


def reference(vds=None, i_d=None, *, devices='psp', g_dev=None, tag='ref'):
    exe, osdi, pdk, _ = runtime_paths()
    wd = WORK / tag; shutil.rmtree(wd, ignore_errors=True); wd.mkdir(parents=True)
    for p in (pdk / 'ngspice/models').glob('*.lib'):
        shutil.copyfile(p, wd / p.name)
    shutil.copyfile(osdi, wd / 'psp103.osdi')
    L = ['* SA-007 independent reference netlist', '.lib "cornerMOSlv.lib" mos_tt', '.temp 27',
         '.options ' + ' '.join(f'{k}={v}' for k, v in OPTS.items())]
    for j, (a, b, r) in enumerate(resistors()):
        L.append(f'R{j} {a} {b} {r!r}')
    L += ['VS nS 0 0', f'VG nG 0 {VG!r}', f'VB nB 0 {VB!r}']
    if i_d is None:
        L.append(f'VD nD 0 {vds!r}')
    else:
        L += ['VD nD xd 0', f'ID 0 xd dc {i_d!r}']
    for k in range(1, N + 1):
        L += [f'Vpd{k} d{k} p{k}d 0', f'Vps{k} s{k} p{k}s 0', f'Vpg{k} nG p{k}g 0', f'Vpb{k} nB p{k}b 0']
        if devices == 'psp':
            L.append(f'XM{k} p{k}d p{k}g p{k}s p{k}b sg13_lv_nmos w={W_UM}u l={L_UM}u ng=1 m=1')
        else:
            L.append(f'RDEV{k} p{k}d p{k}s {1.0 / g_dev!r}')
    (wd / 'ref.cir').write_text('\n'.join(L) + '\n.end\n', encoding='ascii')
    ctl = ['* driver', '.control', 'pre_osdi psp103.osdi', 'source ref.cir', 'op', 'set filetype=ascii', 'write op.raw all',
           'quit', '.endc', '.end']
    (wd / 'drv.cir').write_text('\n'.join(ctl) + '\n', encoding='ascii'); (wd / 'spinit').write_text('')
    env = dict(os.environ, SPICE_USERINIT_DIR=str(wd), SPICE_SCRIPTS=str(wd))
    t = time.perf_counter()
    run = subprocess.run([str(exe), '-n', '-b', 'drv.cir'], cwd=wd, env=env, capture_output=True, timeout=600)
    wall = time.perf_counter() - t
    raw = parse_raw(wd / 'op.raw')
    V = lambda n: 0.0 if n == '0' else raw[f'v({n.lower()})']
    # currents: a voltage source branch current is from + to - inside the source
    i_ext_d = -raw['i(vd)']                                     # into the network at nD
    i_ext_s = -raw['i(vs)']
    pins = {k: dict(D=raw[f'i(vpd{k})'], S=raw[f'i(vps{k})'], G=raw[f'i(vpg{k})'], B=raw[f'i(vpb{k})']) for k in range(1, N + 1)}
    # KCL at every internal network node and at the two terminals
    res = {}
    inflow = {n: 0.0 for n in NODES}
    for a, b, r in resistors():
        i = (V(a) - V(b)) / r
        inflow[a] -= i; inflow[b] += i
    for k in range(1, N + 1):
        inflow[f'd{k}'] -= pins[k]['D']; inflow[f's{k}'] -= pins[k]['S']
    inflow['nD'] += i_ext_d; inflow['nS'] += i_ext_s
    i_scale = max(abs(i_ext_d), 1e-12)
    kcl = max(abs(v) for v in inflow.values()) / i_scale
    p_res = sum((V(a) - V(b)) ** 2 / r for a, b, r in resistors())
    p_dev = sum(V(f'd{k}') * pins[k]['D'] + V(f's{k}') * pins[k]['S'] + VG * pins[k]['G'] + VB * pins[k]['B'] for k in range(1, N + 1))
    i_g = sum(pins[k]['G'] for k in pins); i_b = sum(pins[k]['B'] for k in pins)
    p_ext = V('nD') * i_ext_d + VG * i_g + VB * i_b
    pbal = abs(p_ext - p_res - p_dev) / max(abs(p_ext), 1e-15)
    vds_ext = V('nD')
    return dict(status='SOLVED' if run.returncode == 0 else f'FAILED rc={run.returncode}', wall_s=wall,
                circuit_sha256=sha(wd / 'ref.cir'), V={n: V(n) for n in NODES}, I_D=i_ext_d, I_S=i_ext_s, I_G=i_g, I_B=i_b,
                VDS=vds_ext, R=vds_ext / i_ext_d, seg_id=[pins[k]['D'] for k in range(1, N + 1)],
                kcl_rel=kcl, power_balance_rel=pbal, P_res_w=p_res, P_dev_w=p_dev)


def analytic_linear(vds, g_dev):
    """Linear control: nodal analysis of the network with each device = g_dev (own assembly)."""
    idx = {n: i for i, n in enumerate(NODES)}
    G = np.zeros((len(NODES), len(NODES)))
    def stamp(a, b, g):
        i, j = idx[a], idx[b]; G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
    for a, b, r in resistors():
        stamp(a, b, 1 / r)
    for k in range(1, N + 1):
        stamp(f'd{k}', f's{k}', g_dev)
    fixed = {idx['nD']: vds, idx['nS']: 0.0}
    unk = [i for i in range(len(NODES)) if i not in fixed]
    vf = np.array([fixed.get(i, 0.0) for i in range(len(NODES))])
    v = vf.copy()
    v[unk] = np.linalg.solve(G[np.ix_(unk, unk)], -G[np.ix_(unk, list(fixed))] @ np.array(list(fixed.values())))
    i_d = float((G @ v)[idx['nD']])
    return dict(V={n: float(v[idx[n]]) for n in NODES}, I_D=i_d, R=vds / i_d, seg_id=[g_dev * (v[idx[f'd{k}']] - v[idx[f's{k}']]) for k in range(1, N + 1)])


# ------------------------------------------------------------------ existing project paths
def project_problem(devices='psp', g_dev=None):
    from klayout_power_switch_extractor.resistance.mos_coupled import FingerDevice, CoupledProblem
    names = list(NODES)
    rows = []
    for a, b, r in resistors():                       # split into SPLIT sub-resistors
        chain = [a] + [f'{a}_{b}_{m}' for m in range(1, SPLIT)] + [b]
        for n in chain:
            if n not in names:
                names.append(n)
        for u, v in zip(chain, chain[1:]):
            rows.append((names.index(u), names.index(v), SPLIT / r))
    n = len(names)
    I = [u for u, v, g in rows] + [v for u, v, g in rows]; J = [v for u, v, g in rows] + [u for u, v, g in rows]
    off = sp.csr_matrix(([-g for *_, g in rows] * 2, (I, J)), shape=(n, n))
    K = (off - sp.diags(np.asarray(off.sum(axis=1)).ravel())).tocsr()
    port_rows = {nm: names.index(nm) for nm in NODES}
    fingers = []
    for k in range(1, N + 1):
        pins = dict(D=f'd{k}', G='nG', S=f's{k}', B='nB')
        if devices == 'psp':
            fingers.append(FingerDevice(f'seg{k}', pins, w_um=W_UM, l_um=L_UM, ng=1, m=1))
        else:
            fingers.append(FingerDevice(f'seg{k}', dict(D=f'd{k}', S=f's{k}'), kind='conductance', conductance_s=g_dev))
    from types import SimpleNamespace
    # harness adapter: the project post-processing computes passive power from a SparseSystem; a synthetic network has no
    # element blocks, so every sub-resistor is passed as a lumped branch (its power is then reported under P_vias).
    system = SimpleNamespace(element_blocks=[], lumped=[(u, v, g, None) for u, v, g in rows])
    return K, port_rows, fingers, CoupledProblem, system


def project_solve(path, vds=None, i_d=None, *, devices='psp', g_dev=None, tag='p'):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))                  # project code only for the existing paths, never for the reference
    from klayout_power_switch_extractor.resistance.mos_coupled import reduce_passive, solve_operating_point, PspRuntime
    from klayout_power_switch_extractor.resistance.partitioned_newton import FullOperator, solve_partitioned
    K, port_rows, fingers, CoupledProblem, system = project_problem(devices, g_dev)
    ext = dict(D='nD', S='nS', G='nG', B='nB') if devices == 'psp' else dict(D='nD', S='nS')
    bias = dict(D=vds if vds is not None else 0.0, S=0.0, G=VG, B=VB)
    if devices != 'psp':
        bias = dict(D=vds, S=0.0)
    drive = dict(D=i_d) if i_d is not None else None
    rt = PspRuntime()
    t = time.perf_counter()
    wd = WORK / tag; shutil.rmtree(wd, ignore_errors=True)
    if path == 'coupled':
        red = reduce_passive(K, port_rows)
        prob = CoupledProblem(red, fingers, ext, system=system)
        r = solve_operating_point(prob, bias, rt, wd, current_drive=drive)
    else:
        op = FullOperator(K, port_rows)
        prob = CoupledProblem(op, fingers, ext, system=system)
        r = solve_partitioned(prob, op, bias, rt, wd, current_drive=drive)
    wall = time.perf_counter() - t
    if r.get('status') not in ('OK',):
        return dict(status=r.get('status'), diagnostics=r.get('diagnostics'), wall_s=wall)
    v_ext = r['external']['voltages_v']; i_ext = r['external']['currents_into_network_a']
    seg = [f['id_a'] for f in r['fingers']]
    v_nodes = {}
    for f in r['fingers']:
        v_nodes[f['pins']['D']] = f['pin_voltages_v']['D']; v_nodes[f['pins']['S']] = f['pin_voltages_v']['S']
    v_nodes['nD'] = v_ext['D']; v_nodes['nS'] = v_ext['S']
    return dict(status='OK', wall_s=wall, R=r['R_DS_on_ohm'], I_D=i_ext['D'], VDS=v_ext['D'] - v_ext['S'], seg_id=seg, V=v_nodes,
                kcl_rel=r['kcl']['max_relative'], power_balance_rel=r['power']['balance_relative'],
                setpoint_rel=(abs(i_ext['D'] - i_d) / i_d) if i_d else None, runtime=rt.verify() if devices == 'psp' else None)


def compare(ref, got, rtol, vtol):
    if got.get('status') != 'OK':
        return dict(ok=False, reason=got.get('status'))
    dR = abs(got['R'] - ref['R']) / ref['R']
    dI = max(abs(a - b) / abs(b) for a, b in zip(got['seg_id'], ref['seg_id']))
    dV = max(abs(got['V'][n] - ref['V'][n]) for n in NODES)
    return dict(R_rel=dR, seg_current_max_rel=dI, node_voltage_max_abs_v=dV, ok=dR <= rtol and dI <= rtol and dV <= vtol)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    exe, osdi, pdk, b = runtime_paths()
    out = dict(schema='peoc.sa007.test_d/1',
               git_head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               runtime=dict(ngspice=b['ngspice_version'], ngspice_sha256=b['ngspice']['sha256'], osdi_sha256=b['osdi']['sha256'],
                            model_lib_sha256={p.name: sha(p) for p in sorted((pdk / 'ngspice/models').glob('*.lib'))}),
               network=dict(R_drain_ohm=RD, R_source_ohm=RSRC, segments=N, w_um=W_UM, l_um=L_UM, model='sg13_lv_nmos', corner='mos_tt',
                            temperature_c=27, VG=VG, VB=VB, resistors=[list(x) for x in resistors()], split_in_project_paths=SPLIT),
               reference_options=OPTS, tolerances=TOL, scope='coupling test on a stated equivalent network; not geometry extraction')
    # linear control
    g = 0.01
    lin = {}
    for vds in (0.1,):
        a = analytic_linear(vds, g)
        rr = reference(vds, devices='conductance', g_dev=g, tag='lin_ref')
        cc = project_solve('coupled', vds, devices='conductance', g_dev=g, tag='lin_coupled')
        lin = dict(analytic=a, reference=dict(R=rr['R'], kcl_rel=rr['kcl_rel']), coupled=dict(R=cc.get('R'), status=cc.get('status')),
                   reference_vs_analytic=compare(a | dict(status='OK'), dict(rr, status='OK'), TOL['linear'], 1e-9),
                   coupled_vs_analytic=compare(a, cc, TOL['linear'], 1e-9))
    out['linear_control'] = lin
    pts = [('VDS', 0.05), ('VDS', 0.1), ('VDS', 0.6), ('ID', 0.5e-3), ('ID', 1.0e-3)]
    rows = []
    for kind, x in pts:
        tag = f'{kind}_{x:g}'
        ref = reference(x if kind == 'VDS' else None, x if kind == 'ID' else None, tag=f'ref_{tag}')
        cp = project_solve('coupled', x if kind == 'VDS' else None, x if kind == 'ID' else None, tag=f'cpl_{tag}')
        pt = project_solve('partitioned', x if kind == 'VDS' else None, x if kind == 'ID' else None, tag=f'prt_{tag}')
        row = dict(control=kind, value=x,
                   reference={k: ref[k] for k in ('status', 'R', 'VDS', 'I_D', 'I_S', 'I_G', 'I_B', 'seg_id', 'V', 'kcl_rel', 'power_balance_rel',
                                                  'P_res_w', 'P_dev_w', 'wall_s', 'circuit_sha256')},
                   reference_conservation_ok=ref['kcl_rel'] <= TOL['ref_conservation'] and ref['power_balance_rel'] <= TOL['ref_conservation'],
                   coupled={k: cp.get(k) for k in ('status', 'R', 'VDS', 'I_D', 'seg_id', 'kcl_rel', 'power_balance_rel', 'setpoint_rel', 'wall_s')},
                   partitioned={k: pt.get(k) for k in ('status', 'R', 'VDS', 'I_D', 'seg_id', 'kcl_rel', 'power_balance_rel', 'setpoint_rel', 'wall_s')},
                   coupled_vs_reference=compare(ref, cp, TOL['coupled_rel'], TOL['coupled_v']),
                   partitioned_vs_reference=compare(ref, pt, TOL['part_rel'], TOL['part_v']))
        if kind == 'ID':
            row['setpoint_ok'] = all((r.get('setpoint_rel') or 0) <= TOL['setpoint'] for r in (cp, pt)) and abs(ref['I_D'] - x) / x <= TOL['setpoint']
        if out.get('runtime_project') is None and cp.get('runtime'):
            out['runtime_project'] = cp['runtime']
        rows.append(row)
        print(kind, x, 'R ref', ref['R'], 'cpl', row['coupled_vs_reference'], 'prt', row['partitioned_vs_reference'],
              'ref kcl/pb', ref['kcl_rel'], ref['power_balance_rel'])
    out['points'] = rows
    ok = (lin['reference_vs_analytic']['ok'] and lin['coupled_vs_analytic']['ok'] and
          all(r['reference_conservation_ok'] and r['coupled_vs_reference']['ok'] and r['partitioned_vs_reference']['ok'] and r.get('setpoint_ok', True)
              for r in rows))
    out['verdict'] = 'PASS' if ok else 'FAIL'
    out['wall_s'] = time.perf_counter() - t0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=float), encoding='utf8')
    print('verdict', out['verdict'], 'linear', lin['reference_vs_analytic'], lin['coupled_vs_analytic'], 'wall', round(out['wall_s'], 1))


if __name__ == '__main__':
    main()
