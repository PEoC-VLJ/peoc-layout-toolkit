"""SA-007 Test F: bounded contact-segmentation study on NMOS_NG10_W5_L013 (declared in experimental_declaration.md).

    python tools/sa007/segmentation.py  -> docs/SA-007/evidence/test_f_segmentation.json

Existing segmentation modes only (width_segments k = 1, 2, 4, 7, 'contacts' = 14 rows per terminal), fixed physical
inputs, VGS 1.2 V, VDS 0.1 V, mos_tt, 27 C, partitioned backend, h = 0.1 um; 'contacts' also at h = 0.075 um. The
section / region / metric helpers are those of the SA-004 study (tools/sa004/run_evidence.py), imported unchanged.
k = 7 is added to the declared k = 1, 2, 4, contacts because it is the only other divisor of 14 (SA-004 levels)."""
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('sa004_run_evidence', ROOT / 'tools/sa004/run_evidence.py')
E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime  # noqa: E402

OUT = ROOT / 'docs/SA-007/evidence/test_f_segmentation.json'
E.RAW = ROOT / 'validation/sa007/segmentation'
E.RT = PspRuntime()
H, H_FINE = 0.1, 0.075
LEVELS = (1, 2, 4, 7, 'contacts')
RULE = dict(R=5e-3, P_Metal1=2e-2, rule='convergence only if the change between the two finest segmentation levels is below these '
            'and the successive changes decrease monotonically; even then it concerns the model segmentation, not the physical contact')


def run(tag, **kw):
    t = time.perf_counter()
    x, p = E.extraction(tag, backend='partitioned', **kw)
    r = x.solve(*E.BIAS, keep_fields=True)
    if r['status'] != 'OK':
        return dict(status=r['status'], diagnostics=r.get('diagnostics'))
    import copy
    pp = copy.deepcopy({k: v for k, v in p.items() if k == 'numerics'})
    red = pp['numerics'].setdefault('reduction', {})
    red.setdefault('retained_ports', red.get('retained_ports'))
    red.setdefault('unreduced_verification', dict(max_port_current_relative=None, max_energy_relative=None))
    red.setdefault('diagonal_correction_vs_cancellation_scale_max', None)
    r.setdefault('field_recovery', dict(independent_recovery_max_abs_v=None, energy=dict(field_vs_quadratic_relative=None)))
    pp['timings_s'] = p['timings_s']
    m = E.metrics(x, pp, r)       # partitioned backend: no Schur reduction, so the dense-reduction diagnostics are None
    m['wall_s'] = time.perf_counter() - t
    m['m1_area_um2'] = sum(float(e['area'].sum()) for e in r['_field'].elements() if e['layer'] == '8/0')
    return m


def main():
    t0 = time.perf_counter()
    out = dict(schema='peoc.sa007.test_f/1', gds=str(E.NG10.relative_to(ROOT)),
               git_head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               runtime=E.RT.verify(), bias=dict(VDS_v=E.BIAS[0], VGS_v=E.BIAS[1], VBS_v=E.BIAS[2]), backend='partitioned',
               sections=E.SECTIONS, regions=E.REGIONS, floors=E.FLOORS, rule=RULE, levels={})
    for k in LEVELS:
        out['levels'][str(k)] = run(f'seg_k{k}_h{H}', mesh_size_um=H, width_segments=k)
        print('k', k, out['levels'][str(k)].get('R_DS_on_ohm'), out['levels'][str(k)].get('P_metal_by_layer_uW'), flush=True)
    out['contacts_h_fine'] = run(f'seg_contacts_h{H_FINE}', mesh_size_um=H_FINE, width_segments='contacts')
    lv = out['levels']
    keys = [str(k) for k in LEVELS]
    out['successive'] = {f'{a}->{b}': E.compare(lv[b], lv[a], E.FLOORS) for a, b in zip(keys, keys[1:])}
    out['mesh_effect_contacts'] = E.compare(out['contacts_h_fine'], lv['contacts'], E.FLOORS)
    dk = ['1', '2', '4', 'contacts']                       # declared levels; verdict on these (k = 7 supplementary)
    out['successive_declared'] = {f'{a}->{b}': E.compare(lv[b], lv[a], E.FLOORS) for a, b in zip(dk, dk[1:])}
    ch_R = [out['successive_declared'][s]['R'] for s in out['successive_declared']]
    ch_P1 = [out['successive_declared'][s]['power']['8/0'] for s in out['successive_declared']]
    last_R, last_P1 = ch_R[-1], ch_P1[-1]
    mono = all(b <= a for a, b in zip(ch_P1, ch_P1[1:])) and all(b <= a for a, b in zip(ch_R, ch_R[1:]))
    conv = last_R < RULE['R'] and last_P1 < RULE['P_Metal1'] and mono
    out['assessment'] = dict(successive_R=ch_R, successive_P_Metal1=ch_P1, last_R=last_R, last_P_Metal1=last_P1, monotone=mono,
                             finest_level_is_physical_limit='contacts (14 rows): no finer existing mode without splitting cuts',
                             equipotential_M1_area_um2={k: lv[k]['equipotential_constrained_M1_area_um2'] for k in keys},
                             verdict='CONVERGED_WITHIN_MODEL' if conv else 'NOT_DEMONSTRATED')
    out['wall_s'] = time.perf_counter() - t0
    OUT.write_text(json.dumps(E._clean(out), indent=1, default=str), encoding='utf8')
    print(json.dumps(out['assessment'], indent=1, default=str), 'wall', round(out['wall_s']))


if __name__ == '__main__':
    main()
