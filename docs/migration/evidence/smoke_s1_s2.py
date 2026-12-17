"""Migration smoke tests S1 (passive) and S2 (MOSFET) with the exact historical configurations.

    python docs/migration/evidence/smoke_s1_s2.py s1 s2 [--out DIR]

S1 = tools/sa002/klayout_demo.py settings (docs/SA-002/evidence/demo_drain_bus.json):
     canonical SG13G2 target, A 9000/0 on Metal2, B 9001/0 on Metal1, h 0.1 um, direct, 10 mA excitation.
S2 = tools/sa003/run_evidence.py test_j settings (docs/SA-003/evidence/test_j_realistic_layout.json):
     MosSetup(gate marker 9002/0, body marker 9003/0, mesh 0.3 um, width_segments=4), VDS 0.05, VGS 1.0, VBS 0.
Writes JSON records to --out (default C:/Users/jduro/peoc_work/migration/smoke). Does not touch evidence files.
"""
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

TOL = 1e-5


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def env():
    import numpy, scipy
    import klayout_power_switch_extractor as pkg
    return dict(python=sys.version.split()[0], executable=sys.executable, numpy=numpy.__version__, scipy=scipy.__version__,
                platform=platform.platform(), package_file=pkg.__file__, cwd=str(Path.cwd()))


def s1(out):
    from klayout_power_switch_extractor.resistance import probe_extraction as pe
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    import klayout.db as db
    gds = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'
    ref = json.loads((ROOT / 'docs/SA-002/evidence/demo_drain_bus.json').read_text(encoding='utf8'))
    h0 = sha(gds)
    t0 = time.perf_counter()
    ly = db.Layout(); ly.read(str(gds))
    r = pe.extract_probe_resistance(ly, load_canonical(value_set='target'), pe.ProbeSpec('9000/0', 'Metal2'), pe.ProbeSpec('9001/0', 'Metal1'),
                                    cell_name='TOP', mesh_size_um=0.1, method='direct', excitation={'current_a': 0.01})
    wall = time.perf_counter() - t0
    h1 = sha(gds)
    R, Rref = r['resistance']['R_eff_ohm'], ref['resistance']['R_eff_ohm']
    rel = abs(R - Rref) / Rref
    rec = dict(test='S1', status=r['status'], R_eff_ohm=R, R_ref_ohm=Rref, relative_difference=rel, tolerance=TOL,
               verdict='PASS' if (rel <= TOL and h0 == h1 and h0 == ref['layout']['sha256']) else 'FAIL',
               gds=str(gds), gds_sha256_before=h0, gds_sha256_after=h1, gds_sha256_historical=ref['layout']['sha256'],
               numerics=r.get('numerics'), numerics_ref=ref['numerics'], conservation=r.get('conservation'),
               conservation_ref=ref['conservation'], timings=r.get('timings'), wall_s=wall,
               module=pe.__file__, environment=env(), environment_ref=ref['environment'])
    (out / 's1_passive.json').write_text(json.dumps(rec, indent=1, default=str), encoding='utf8')
    print('S1', rec['verdict'], R, Rref, f'{rel:.3e}', f'{wall:.2f}s', flush=True)


def s2(out):
    from klayout_power_switch_extractor.profiles.canonical import load_canonical
    from klayout_power_switch_extractor.resistance import mos_extraction as me
    from klayout_power_switch_extractor.resistance.mos_coupled import PspRuntime, DEFAULT_BACKEND
    gds = ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds'
    ref = json.loads((ROOT / 'docs/SA-003/evidence/test_j_realistic_layout.json').read_text(encoding='utf8'))['NMOS_NG1_W5_L013']
    h0 = sha(gds)
    rt = PspRuntime(); ver = rt.verify()
    t0 = time.perf_counter()
    setup = me.MosSetup(gate=me.NetBinding('marker', '9002/0'), body=me.NetBinding('marker', '9003/0'), mesh_size_um=0.3, width_segments=4)
    x = me.MosOnResistanceExtraction(gds, load_canonical(), setup, workdir=out / 's2_work', runtime=rt)
    prep = x.prepare()
    t1 = time.perf_counter()
    r = x.solve(0.05, 1.0, 0.0, keep_fields=False)
    wall = time.perf_counter() - t0
    h1 = sha(gds)
    R, Rref = r['R_DS_on_ohm'], ref['point']['R_DS_on_ohm']
    rel = abs(R - Rref) / Rref
    arts = {a: dict(path=str(getattr(rt, a).path), sha256=getattr(rt, a).sha256) for a in ('executable', 'osdi', 'manifest')}
    rec = dict(test='S2', status=r['status'], prepare_status=prep.get('status'), R_DS_on_ohm=R, R_ref_ohm=Rref, relative_difference=rel,
               tolerance=TOL, verdict='PASS' if (rel <= TOL and h0 == h1 and h0 == ref['prepare']['layout']['sha256']) else 'FAIL',
               gds=str(gds), gds_sha256_before=h0, gds_sha256_after=h1, gds_sha256_historical=ref['prepare']['layout']['sha256'],
               bias=r.get('bias'), backend=r.get('backend') or prep.get('backend'), spice_options=r.get('spice_options'),
               energy_equivalent_resistance_ohm=r.get('energy_equivalent_resistance_ohm'),
               energy_ref=ref['point'].get('energy_equivalent_resistance_ohm'), kcl=r.get('kcl'), on_state_check=r.get('on_state_check'),
               timings_s=r.get('timings_s'), prepare_wall_s=t1 - t0, wall_s=wall, runtime_config=str(DEFAULT_BACKEND),
               runtime_artifacts=arts, runtime_verify=ver, module=me.__file__, environment=env())
    (out / 's2_mosfet.json').write_text(json.dumps(rec, indent=1, default=str), encoding='utf8')
    print('S2', rec['verdict'], R, Rref, f'{rel:.3e}', f'{wall:.2f}s', flush=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    out = Path('C:/Users/jduro/peoc_work/migration/smoke')
    if '--out' in args:
        i = args.index('--out'); out = Path(args[i + 1]); del args[i:i + 2]
    out.mkdir(parents=True, exist_ok=True)
    for a in args:
        dict(s1=s1, s2=s2)[a](out)
