"""SA-007 Test H: headless reproduction of the user quickstart (docs/SA-007/USER_GUIDE.md) on saved examples.

    python tools/sa007/quickstart_demo.py  -> docs/SA-007/evidence/test_h_quickstart.json

1. passive extraction on a COPY of Examples/sa002_demo/drain_bus_probes.gds; modify the copy (Metal2 widened by 0.1 um
   per side), re-analyse; original hash unchanged;
2. small MOSFET extraction (Examples/sa003_nmos/NMOS_NG1_W5_L013.gds, settings of Examples/library/configs);
3. native 2.5D input: analysis layout + official z() D25 script of that field (rendering itself needs the KLayout GUI with
   OpenGL; rendered views are SA-004 Test J / SA-006 Test L evidence);
4. the saved small optimisation configuration (PS_NG50 stage 1, Problem R, budget 8) through the CLI back end, output GDS
   with provenance, invariants re-checked, source hash unchanged;
5. UI labels quoted in Examples/README.md and the user guide checked against the code."""
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding  # noqa: E402
from klayout_power_switch_extractor.resistance.field_layout_export import write_analysis_layout  # noqa: E402
from klayout_power_switch_extractor.optimisation import workflow, provenance, geometry as G  # noqa: E402

OUT = ROOT / 'docs/SA-007/evidence/test_h_quickstart.json'
WORK = ROOT / 'validation/sa007/quickstart'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
LABELS = {'Tools menu entry': ('resources/PEoC_Probe_Resistance.lym', 'Probe resistance / MOSFET R_DS(on) (SA-002/SA-003)'),
          'tab Extraction': ('klayout_power_switch_extractor/ui/probe_tool.py', "'Extraction'"),
          'tab Field analysis': ('klayout_power_switch_extractor/ui/probe_tool.py', 'Field analysis (SA-004)'),
          'tab Metal3 optimisation': ('klayout_power_switch_extractor/ui/probe_tool.py', 'Metal3 optimisation (SA-006)'),
          'button Extract': ('klayout_power_switch_extractor/ui/probe_tool.py', "'Extract'"),
          'Lock range': ('klayout_power_switch_extractor/ui/field_panel.py', 'Lock range'),
          'Open native 2.5D view': ('klayout_power_switch_extractor/ui/field_panel.py', 'Open native 2.5D view'),
          'Validate layout': ('klayout_power_switch_extractor/ui/optimiser_panel.py', 'Validate layout'),
          'Start optimisation': ('klayout_power_switch_extractor/ui/optimiser_panel.py', 'Start optimisation'),
          'Cancel': ('klayout_power_switch_extractor/ui/optimiser_panel.py', "'Cancel'"),
          'Compare baseline / optimised': ('klayout_power_switch_extractor/ui/optimiser_panel.py', 'Compare baseline / optimised'),
          'Export final GDS...': ('klayout_power_switch_extractor/ui/optimiser_panel.py', 'Export final GDS...')}


def passive():
    src = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    h0 = sha(src)
    cp = WORK / 'drain_bus_probes_copy.gds'; shutil.copyfile(src, cp)
    a, b = ProbeSpec('9000/0', 'Metal2'), ProbeSpec('9001/0', 'Metal1')
    r1 = extract_probe_resistance(str(cp), load_canonical(), a, b, mesh_size_um=0.1)
    ly = db.Layout(); ly.read(str(cp)); top = ly.top_cell(); li = ly.find_layer(10, 0)
    m2 = db.Region(top.begin_shapes_rec(li)).merged().sized(100)      # +0.1 um per side (DBU 0.001)
    for c in ly.each_cell():
        c.shapes(li).clear()
    top.shapes(li).insert(m2)
    mod = WORK / 'drain_bus_probes_copy_widened_M2.gds'; ly.write(str(mod))
    r2 = extract_probe_resistance(str(mod), load_canonical(), a, b, mesh_size_um=0.1)
    return dict(source=str(src.relative_to(ROOT)), source_sha256_before=h0, source_sha256_after=sha(src), source_unchanged=sha(src) == h0,
                copy_status=r1['status'], R_copy_ohm=r1['resistance']['R_eff_ohm'], modified='Metal2 sized +0.1 um per side (copy)',
                modified_status=r2['status'], R_modified_ohm=r2['resistance']['R_eff_ohm'],
                conservation=dict(copy=r1['conservation']['power_balance_relative'], modified=r2['conservation']['power_balance_relative']))


def mosfet():
    g = ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds'; h0 = sha(g)
    st = MosSetup(gate=NetBinding('marker', '9002/0'), body=NetBinding('marker', '9003/0'), mesh_size_um=0.15)
    x = MosOnResistanceExtraction(g, load_canonical(), st, workdir=WORK / 'mos_ng1')
    p = x.prepare()
    r = x.solve(0.1, 1.2, 0.0, keep_fields=True)
    fs = r['_field']
    stem = WORK / 'NMOS_NG1_sheet_current'
    write_analysis_layout(fs, 'sheet_current', stem.with_suffix('.gds'), lyd25_path=stem.with_suffix('.lyd25'),
                          mapping_path=Path(str(stem) + '_mapping.json'), title='NMOS_NG1 |K| at VDS 0.1 V, VGS 1.2 V')
    d25 = stem.with_suffix('.lyd25').read_text(encoding='utf8')
    return dict(gds=str(g.relative_to(ROOT)), source_unchanged=sha(g) == h0, prepare_status=p['status'], status=r['status'],
                R_DS_on_ohm=r['R_DS_on_ohm'], I_D_a=r['external']['currents_into_network_a']['D'],
                kcl=r['kcl']['max_relative'], power_balance=r['power']['balance_relative'],
                native_2p5d=dict(analysis_gds_bytes=stem.with_suffix('.gds').stat().st_size, script_uses_official_z=' z(' in d25 or 'z(' in d25,
                                 script_lines=len(d25.splitlines()),
                                 rendering='not executed here (needs the KLayout GUI with OpenGL); rendered: SA-004 Test J, SA-006 Test L'))


def optimisation():
    cfg = json.loads((ROOT / 'Examples/library/configs/optimiser_PS_NG50_stage1_R.json').read_text(encoding='utf8'))
    src = ROOT / cfg['gds']; h0 = sha(src)
    cfg['workdir'] = str((WORK / 'opt').relative_to(ROOT)).replace('\\', '/')
    cfg['output_gds'] = cfg['workdir'] + '/PS_NG50_optimised.gds'
    cpath = WORK / 'optimiser_config_copy.json'; cpath.write_text(json.dumps(cfg, indent=1), encoding='utf8')
    t = time.perf_counter()
    import os
    cwd = os.getcwd(); os.chdir(ROOT)
    try:
        workflow.main([str(cpath)])
    finally:
        os.chdir(cwd)
    wall = time.perf_counter() - t
    outg = ROOT / cfg['output_gds']
    res = dict(config='Examples/library/configs/optimiser_PS_NG50_stage1_R.json (copied; workdir/output redirected)', wall_s=wall,
               source_unchanged=sha(src) == h0, output_exists=outg.is_file())
    if outg.is_file():
        s, c, d = provenance.load(outg)
        inv = G.check_invariants(s, outg, family=G.Family(stations=4))
        res.update(output_sha256=sha(outg), provenance_ok=True, invariants_ok=inv['ok'],
                   failed=[k for k, v in inv['checks'].items() if not v['ok']])
    prog = sorted((WORK / 'opt').rglob('*.json'))
    res['workdir_json'] = [str(p.relative_to(WORK)) for p in prog][:20]
    for p in prog:
        try:
            j = json.loads(p.read_text(encoding='utf8'))
        except Exception:
            continue
        if isinstance(j, dict) and 'termination' in j:
            res['termination'] = j.get('termination'); res['classification'] = j.get('classification')
            res['distinct_evaluations'] = j.get('distinct_evaluations')
            inc = j.get('incumbent') or {}
            res['incumbent_f'] = (inc.get('score') or {}).get('f')
            break
    return res


def labels():
    out = {}
    for k, (f, s) in LABELS.items():
        out[k] = s in (ROOT / f).read_text(encoding='utf8', errors='replace')
    return out


def main():
    shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True)
    t0 = time.perf_counter()
    out = dict(schema='peoc.sa007.test_h_quickstart/1',
               git_head=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               passive=passive(), mosfet=mosfet(), ui_labels=labels())
    print('passive', out['passive']['R_copy_ohm'], out['passive']['R_modified_ohm'], 'mos', out['mosfet']['R_DS_on_ohm'], flush=True)
    out['optimisation'] = optimisation()
    out['wall_s'] = time.perf_counter() - t0
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    print(json.dumps({k: out[k] for k in ('ui_labels', 'optimisation')}, indent=1, default=str))


if __name__ == '__main__':
    main()
