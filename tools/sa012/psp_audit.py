"""SA-012 compact-model representation audit (docs/directives/SA-012_pilot_assessment.md s.5).

Four standalone matched-current PSP reference configurations (I_D = 30 mA into the drain, V_GS 1.2 V, V_BS 0, 27 C,
mos_tt, official unmodified wrapper sg13_lv_nmos / model card), every terminal ideal (no metal):

  PF_O50  established per-finger representation, PS_NG50: 50 instances w = 5u, ng = 1, m = 1, own LVS AS/AD/PS/PD
  PF_O25  same for SA12_NG50_O25x10: 25 instances w = 10u
  AG_O50  legal aggregate multifinger instance: w = 250u, ng = 50, m = 1, AS/AD/PS/PD = LVS device totals
  AG_O25  w = 250u, ng = 25, AS/AD/PS/PD = LVS totals

Identical fingers are grouped into classes (m = count) exactly as Evaluator.ideal() does (linear superposition at
equal bias). Representation sensitivity (AG - PF) is reported separately from mesh and segmentation sensitivity.
Charged to the corrective ledger (category psp_reference, cap 4)."""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'tools/sa012'))
from ledger import CorrectiveLedger  # noqa: E402

I_REF = 0.030
WORK = ROOT / 'validation/sa012/corrective/psp'
OUT = ROOT / 'docs/SA-012/corrective/psp_audit.json'


def classes(fingers):
    g = {}
    for f in fingers:
        p = f['parameters']
        k = (f['model_key'], f['width_um'], f['length_um'], round(p['AS'], 9), round(p['AD'], 9), round(p['PS'], 9), round(p['PD'], 9))
        g[k] = g.get(k, 0) + 1
    return g


def main():
    from klayout_power_switch_extractor.resistance.mos_coupled import CoupledProblem, FingerDevice, solve_operating_point
    from klayout_power_switch_extractor.resistance.mos_extraction import KLAYOUT_EXE, PDK_ROOT
    from klayout_power_switch_extractor.geometry.ihp_lvs import IhpLvsRunner
    from klayout_power_switch_extractor.geometry.multifinger_ports import terminal_geometry
    from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime
    pins = {'D': 'pD', 'S': 'pS', 'G': 'nG', 'B': 'nB'}
    rt = PspRuntime()
    out_verify = rt.verify()
    out = dict(schema='peoc.sa012.psp_audit/1', note=__doc__, bias=dict(I_D_a=I_REF, V_GS_v=1.2, V_BS_v=0.0, T_C=27.0, corner='mos_tt'), configs={})
    lay = dict(O50='Examples/sa005_benchmarks/PS_NG50.gds', O25='Examples/sa012/SA12_NG50_O25x10.gds')
    recs = {}
    for org, rel in lay.items():
        wd = WORK / f'lvs_{org}'
        IhpLvsRunner(Path(PDK_ROOT), Path(KLAYOUT_EXE)).recognize(ROOT / rel, wd, top_cell=None)
        recs[org] = terminal_geometry(wd / 'recognition.json', wd / 'layout.lvsdb', Path(PDK_ROOT))
    plan = []
    for org in ('O50', 'O25'):
        cl = classes(recs[org])
        devs = [FingerDevice(f'class{i}', pins, 'D', 'psp', k[0], k[1], k[2], 1, float(n), dict(AS=k[3], AD=k[4], PS=k[5], PD=k[6]))
                for i, (k, n) in enumerate(cl.items())]
        plan.append((f'PF_{org}', devs, dict(representation='per-finger (established)', fingers=len(recs[org]),
                                            classes=[dict(w_um=k[1], l_um=k[2], AS_um2=k[3], AD_um2=k[4], PS_um=k[5], PD_um=k[6], m=n) for k, n in cl.items()])))
    for org, ng in (('O50', 50), ('O25', 25)):
        tot = {k: sum(f['parameters'][k] for f in recs[org]) for k in ('AS', 'AD', 'PS', 'PD')}
        w = sum(f['width_um'] for f in recs[org]); l = recs[org][0]['length_um']
        devs = [FingerDevice('agg', pins, 'D', 'psp', recs[org][0]['model_key'], w, l, ng, 1.0, tot)]
        plan.append((f'AG_{org}', devs, dict(representation='aggregate multifinger (legal: w/ng <= 10 um, ng <= 100)', w_um=w, l_um=l, ng=ng, m=1,
                                            AS_um2=tot['AS'], AD_um2=tot['AD'], PS_um=tot['PS'], PD_um=tot['PD'],
                                            wrapper_branch='as > 0 given externally: as/ad/ps/pd passed unchanged, nf = ng, mult = m '
                                                           '(wrapper comment: no ng adjustment when as is given)')))
    for name, devs, meta in plan:
        if name in (json.loads(OUT.read_text()).get('configs', {}) if OUT.is_file() else {}):
            continue
        L = CorrectiveLedger.open()
        idx = L.charge('psp_reference', 1, name)
        t = time.time()
        prob = CoupledProblem(None, devs, pins)
        res = solve_operating_point(prob, {'D': 0.0, 'S': 0.0, 'G': 1.2, 'B': 0.0}, rt, WORK / name, corner='mos_tt', temperature_c=27.0,
                                    current_drive={'D': I_REF})
        wall = time.time() - t
        r = res.get('R_DS_on_ohm')
        CorrectiveLedger.open().complete(idx, status=res.get('status'), wall_s=wall, R_ohm=r)
        out['configs'][name] = dict(meta, status=res.get('status'), R_ohm=r, V_DS_v=res.get('V_DS_v') or (res.get('bias') or {}).get('VDS_v'),
                                    currents_a=res.get('terminal_currents_a') or res.get('currents_a'),
                                    diagnostics=res.get('diagnostics'), wall_s=wall)
        print(name, res.get('status'), r, round(wall, 1), flush=True)
    mod = [p for p in (Path(rt.pdk_root) / 'ngspice/models/sg13g2_moslv_mod.lib', Path(rt.pdk_root) / 'ngspice/models/sg13g2_moslv_parm.lib') if p.is_file()]
    out['wrapper'] = dict(files={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in mod[:2]},
                          semantics='sg13_lv_nmos(w, l, ng, m, as, ad, ps, pd): w = total width of the instance, ng -> PSP nf, m -> mult; '
                                    'swgeo = 1 (PSP global geometry scaling: per-finger width = w/nf); as/ad/ps/pd > 0 are used as given')
    c = out['configs']
    if all(k in c and c[k]['R_ohm'] for k in ('PF_O50', 'PF_O25', 'AG_O50', 'AG_O25')):
        out['comparison'] = dict(
            representation_delta_ohm=dict(O50=c['AG_O50']['R_ohm'] - c['PF_O50']['R_ohm'], O25=c['AG_O25']['R_ohm'] - c['PF_O25']['R_ohm']),
            reference_difference_O25_minus_O50_ohm=dict(per_finger=c['PF_O25']['R_ohm'] - c['PF_O50']['R_ohm'],
                                                        aggregate=c['AG_O25']['R_ohm'] - c['AG_O50']['R_ohm']),
            fem_R_ideal_ohm=dict(O50=2.679972230094848, O25=2.5526038765715393,
                                 source='docs/SA-012/pilot/seg.json (Evaluator.ideal, identical at every segmentation)'))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(out.get('comparison'), indent=1))


if __name__ == '__main__':
    main()
