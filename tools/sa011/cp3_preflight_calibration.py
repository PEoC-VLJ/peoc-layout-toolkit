"""SA-011 CP3: calibration check of the M-only preflight model (explorer/service.PREFLIGHT_MODEL) against the MEASURED
Checkpoint 2 models. Reads docs/SA-011/checkpoint2/s*.json (candidate footprints, mesh size, rows, timings, working set),
binds the same footprints on the same fixtures (connectivity only: no mesh, no assembly, no solve, no ledger charge) and
compares estimated with measured rows, per-pair M time and memory. Writes docs/SA-011/checkpoint3/preflight_calibration.json."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.explorer import service as sv  # noqa: E402
from klayout_power_switch_extractor.explorer.assembly import LayoutScope, bind  # noqa: E402
from klayout_power_switch_extractor.explorer.contract import Candidate  # noqa: E402
from klayout_power_switch_extractor.profiles.registry import make_stack  # noqa: E402
from klayout_power_switch_extractor.profiles.technology import load_profile  # noqa: E402

CP2 = ROOT / 'docs/SA-011/checkpoint2'
OUT = ROOT / 'docs/SA-011/checkpoint3'; OUT.mkdir(parents=True, exist_ok=True)
GF = load_profile(ROOT / 'klayout_power_switch_extractor/profiles/verified/gf180mcu_1p6m_tm9k_mimB.json', 'nominal', builtin=True)
SG = make_stack('sg13g2:target')
SYN = load_profile(json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8')))
CASES = [  # (stage, key or None, fixture, stack)
    ('s3', 'explorer_bus_sg13g2', 'Examples/sa011/sg13g2/explorer_bus.gds', SG),
    ('s3', 'explorer_bus_gf180', 'Examples/sa011/gf180/explorer_bus.gds', GF),
    ('s3', 'explorer_bus_synthetic', 'Examples/sa011/synthetic/explorer_bus.gds', SYN),
    ('s4', None, 'Examples/sa002_demo/drain_bus_probes.gds', SG),
    ('s5', None, 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', SG),
    ('s6', None, 'Examples/sa005_benchmarks/PS_NG10.gds', SG),
    ('s7', None, 'Examples/sa005_benchmarks/PS_NG50.gds', SG),
]


def main():
    M = sv.PREFLIGHT_MODEL
    rows_out = []
    for stage, key, fx, stack in CASES:
        d = json.loads((CP2 / f'{stage}.json').read_text(encoding='utf8'))
        d = d[key] if key else d
        sc = LayoutScope(ROOT / fx, stack, None)
        cands = [Candidate(layer=tuple(int(x) for x in c['layer'].split('/')), footprint=tuple(tuple(p) for p in c['footprint']),
                           origin=c['origin'], cell=sc.cell_name, source_revision=sc.sha256) for c in d['candidates']]
        bound = bind(sc, cands)
        h = d['model']['mesh']['mesh_size_um']
        a_mesh, p_mesh = sv._meshed_area_um2(sc, bound)
        a_fp = sum(b.area_um2 for b in bound if b.status == 'VALID')
        est = int(M['K_AREA'] * a_mesh / h ** 2 + M['K_PER'] * p_mesh / h + M['K_FOOT'] * a_fp / h ** 2)
        meas = d['model']['nodes']
        m_costs = (d.get('methods') or {}).get('costs', {}).get('M') or {}
        rec = dict(stage=stage, fixture=fx, h_um=h, candidates=len(cands), meshed_area_um2=a_mesh, meshed_perimeter_um=p_mesh, footprint_area_um2=a_fp,
                   rows_measured=meas, rows_estimated=est, rows_ratio_est_over_meas=est / meas,
                   M_per_pair_s_measured=m_costs.get('per_pair_s'), M_per_pair_s_estimated=M['T0_S'] + M['T_ROW_S'] * est,
                   memory_estimated_bytes=int(M['BASE_BYTES'] + est * M['BYTES_PER_ROW']),
                   peak_working_set_measured_bytes=d.get('process_peak_working_set_bytes'),
                   peak_additional_rss_measured_bytes=d.get('peak_additional_rss_bytes'))
        rows_out.append(rec)
        print(stage, key or '', h, meas, est, round(est / meas, 2), rec['M_per_pair_s_measured'], round(rec['M_per_pair_s_estimated'], 4),
              rec['peak_working_set_measured_bytes'], rec['memory_estimated_bytes'])
    out = dict(schema='peoc.sa011.cp3_preflight_calibration/1', model=M, cases=rows_out,
               rule='the estimate must not under-predict the measured rows or the measured memory of any CP2 case '
                    '(conservative); its ratio is reported, not fitted per case',
               min_rows_ratio=min(r['rows_ratio_est_over_meas'] for r in rows_out),
               max_rows_ratio=max(r['rows_ratio_est_over_meas'] for r in rows_out))
    (OUT / 'preflight_calibration.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
