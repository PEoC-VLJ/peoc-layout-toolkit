"""SA-008: reproducibility manifest (evidence, screenshots, scripts, revision, runtime, frozen-path check).

    python tools/sa008/manifest.py -> docs/SA-008/evidence/reproducibility_manifest.json"""
import hashlib
import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-008/evidence/reproducibility_manifest.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
GEN = {'baseline_before.json': 'python tools/sa008/baseline.py --label before', 'baseline_after.json': 'python tools/sa008/baseline.py --label after',
       'test_b_cross_section_before.json': 'python tools/sa008/fc1_cross_section.py --label before (on b42bd2e code)',
       'test_b_cross_section_after.json': 'python tools/sa008/fc1_cross_section.py --label after',
       'test_c_footprint_before.json': 'python tools/sa008/fc2_footprint.py --label before (on b42bd2e code)',
       'test_c_footprint_after.json': 'python tools/sa008/fc2_footprint.py --label after',
       'test_c_mos_prepare.json': 'python tools/sa008/mos_footprint_smoke.py', 'test_d_capacity_proof.json': 'python tools/sa008/wp3_proof.py',
       'test_e_nonregression_new.json': 'python tools/sa008/nonregression.py --code new',
       'test_e_nonregression_old.json': 'python tools/sa008/nonregression.py --code old',
       'test_e_attribution_passive.json': 'python tools/sa008/attribute_passive.py',
       'test_f_gui_extract.json': 'PEOC_GUI_PART=extract klayout_app.exe -e -rm tools/sa008/klayout_gui_check.py',
       'test_f_gui_fields.json': 'PEOC_GUI_PART=fields klayout_app.exe -e -rm tools/sa008/klayout_gui_check.py',
       'test_f_gui_optimise.json': 'PEOC_GUI_PART=optimise klayout_app.exe -e -rm tools/sa008/klayout_gui_check.py',
       'test_g_showcase_numbers.json': 'python tools/sa008/showcase.py',
       'test_h_fresh_launch.json': 'powershell -File tools/sa008/fresh_launch.ps1',
       'test_i_full_junit.xml': 'python -m pytest tests Testing --junitxml=...', 'test_i_full_regression.json': 'python tools/sa008/regression_summary.py'}


def main():
    ev = ROOT / 'docs/SA-008/evidence'
    files = {}
    for p in sorted(ev.iterdir()):
        if p.is_file() and p.name != OUT.name:
            files[p.name] = dict(sha256=sha(p), bytes=p.stat().st_size, command=GEN.get(p.name, 'hand-written document'))
    for p in sorted((ROOT / 'docs/SA-008/screenshots/raw').glob('*.png')):
        files['screenshots/raw/' + p.name] = dict(sha256=sha(p), bytes=p.stat().st_size, command='tools/sa008/klayout_gui_check.py (raw grab, unedited)')
    tags = {t: git('rev-parse', f'{t}^{{commit}}') for t in ('sa006-implementation', 'sa007-implementation')}
    changed = git('diff', '--name-only', 'b42bd2e', 'HEAD', '--', 'docs/SA-006', 'docs/SA-007', 'Examples', 'IHP-Open-PDK-main', 'third_party')
    rt = subprocess.run(['python', 'tools/runtime/verify_psp_runtime.py'], cwd=ROOT, capture_output=True, text=True)
    out = dict(schema='peoc.sa008.manifest/1', head=git('rev-parse', 'HEAD'), branch=git('branch', '--show-current'), start='b42bd2e',
               tags=tags, changed_since_start_in_frozen_or_example_paths=[c for c in changed.splitlines() if c],
               note_changes='Examples/README.md (catalogue labels + exercises, explicitly revised) and the NEW file '
                            'Examples/library/demo/split_marker_terminal.gds are intended; no original layout or frozen record changed',
               python=platform.python_version(), platform=platform.platform(), runtime_verify_returncode=rt.returncode,
               runtime_tail=rt.stdout.strip().splitlines()[-3:], evidence=files,
               source_layouts={str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in sorted((ROOT / 'Examples').rglob('*.gds'))},
               cache_policy='SA-006 caches validation/sa006/*/cache untouched (manifest in baseline_before/after.json); SA-008 runs used '
                            'validation/sa008/* only; cache keys contain the code fingerprint')
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    print('evidence files', len(files), 'changed frozen/example paths', out['changed_since_start_in_frozen_or_example_paths'], 'runtime rc', rt.returncode)


if __name__ == '__main__':
    main()
