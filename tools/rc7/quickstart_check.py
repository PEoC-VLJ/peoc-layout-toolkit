"""rc7 final decision s.4: the release-ZIP quick start is usable.

Run from a clean CPython with the EXTRACTED PACKAGE folder as argument, after the pinned PSP runtime has been placed in
<package>/validation/dev4 as docs/runtime/BOOTSTRAP.md describes (the verifier copies the hash-pinned files listed in the
repository's backend.json; the runtime itself is verified inside the package). Uses the dialog's own extraction
function (`ui.extraction_job.compute`) with the verified settings of the packaged example registry for
`Examples/sa003_nmos/NMOS_NG1_W5_L013.gds`, and compares the result with the registry's recorded expectation
(accepted SA-003 operating point; no new operating point).

    python tools/rc7/quickstart_check.py <package> <workdir>
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

PKG = Path(sys.argv[1]).resolve()
WORK = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(PKG))
EX = 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds'


def main():
    out = dict(example=EX)
    rt = subprocess.run([sys.executable, str(PKG / 'tools/runtime/verify_psp_runtime.py')], cwd=str(PKG), capture_output=True, text=True)
    try:
        out['runtime_status'] = json.loads(rt.stdout[rt.stdout.index('{'):])['status']
    except Exception:
        out['runtime_status'] = 'UNREADABLE'
    import klayout_power_switch_extractor as pkg
    out['package_from_extracted_folder'] = PKG in Path(pkg.__file__).resolve().parents
    from klayout_power_switch_extractor.ui.extraction_job import compute
    reg = json.loads((PKG / 'Examples/library/configs/example_registry.json').read_text(encoding='utf8'))
    reg = reg['examples'] if isinstance(reg, dict) else reg
    e = next(x for x in reg if x['file'] == EX)
    gds = PKG / EX
    out['gds_sha256_matches_registry'] = hashlib.sha256(gds.read_bytes()).hexdigest() == e['sha256']
    st = e['settings']
    job = dict(mode='mosfet', cell=None, tech_key='sg13g2:target', profile=None, probe_a=[st['marker_a'], st['layer_a']],
               probe_b=[st['marker_b'], st['layer_b']], mesh_um=st['mesh_um'], method='direct', common=False,
               source_path=str(gds), source_sha256=e['sha256'], in_memory_edits=False, gds=str(gds),
               mos=dict(gate=[0, st['gate']], body=[0, st['body']], corner=st['corner'], temperature_c=st['temperature'],
                        segments=0 if st['segments'] == 'contacts' else st['segments'], vds=st['vds'], vgs=st['vgs'], vbs=st['vbs']))
    import klayout.db as db
    ly = db.Layout(); ly.read(str(gds)); job['cell'] = ly.top_cell().name
    p = compute(job)
    r = p['extraction']
    ron = r['point'].get('R_DS_on_ohm')
    want = float(re.search(r'R_DS\(on\) = ([0-9.]+)', e['expected']).group(1))
    out.update(status=r['status'], R_DS_on_ohm=ron, expected=e['expected'], head=p['head'][:200],
               reproduces_expected=ron is not None and round(ron, 1) == want)
    out['PASS'] = (out['runtime_status'] == 'AVAILABLE' and out['package_from_extracted_folder'] and out['gds_sha256_matches_registry']
                   and r['status'] == 'OK' and out['reproduces_expected'])
    print(json.dumps(out))
    return 0 if out['PASS'] else 1


if __name__ == '__main__':
    sys.exit(main())
