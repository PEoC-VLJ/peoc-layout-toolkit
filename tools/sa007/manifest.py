"""SA-007: reproducibility manifest (hashes of evidence, scripts, source layouts; revision; runtime; frozen SA-006 check).

    python tools/sa007/manifest.py  -> docs/SA-007/evidence/reproducibility_manifest.json"""
import hashlib
import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/SA-007/evidence/reproducibility_manifest.json'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
GEN = {'drain_cutset_proof.json': 'tools/sa007/drain_cutset.py', 'sa006_errata_data.json': 'tools/sa007/errata_data.py',
       'test_c_passive_reference.json': 'tools/sa007/passive_reference.py', 'test_d_coupled_reference.json': 'tools/sa007/coupled_reference.py',
       'test_e_physical_audit.json': 'tools/sa007/physical_audit.py', 'test_f_segmentation.json': 'tools/sa007/segmentation.py',
       'test_h_quickstart.json': 'tools/sa007/quickstart_demo.py', 'tables.md': 'tools/sa007/figures_tables.py',
       'figures_manifest.json': 'tools/sa007/figures_tables.py'}


def main():
    ev = ROOT / 'docs/SA-007/evidence'
    files = {}
    for p in sorted(ev.iterdir()):
        if p.is_file() and p.name != OUT.name:
            g = GEN.get(p.name)
            files[p.name] = dict(sha256=sha(p), bytes=p.stat().st_size, generator=g, command=f'python {g}' if g else 'hand-written document')
    for p in sorted((ROOT / 'docs/SA-007/figures').glob('*.png')):
        files['figures/' + p.name] = dict(sha256=sha(p), bytes=p.stat().st_size, generator='tools/sa007/figures_tables.py')
    tag = git('rev-parse', 'sa006-implementation^{}')
    changed = git('diff', '--name-only', tag, 'HEAD', '--', 'docs/SA-006', 'Examples/sa005_benchmarks', 'Examples/sa006_results',
                  'Examples/sa003_nmos', 'klayout_power_switch_extractor', 'IHP-Open-PDK-main', 'third_party')
    d = json.loads((ev / 'test_d_coupled_reference.json').read_text(encoding='utf8'))
    out = dict(schema='peoc.sa007.manifest/1', head=git('rev-parse', 'HEAD'), sa006_tag_commit=tag,
               sa006_tag_unchanged=tag.startswith('4d60c3b'),
               changed_since_tag_in_protected_paths=[c for c in changed.splitlines() if c],
               python=platform.python_version(), platform=platform.platform(),
               runtime=dict(d['runtime'], project_verify=d.get('runtime_project')),
               evidence=files,
               source_layouts={str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in sorted((ROOT / 'Examples').rglob('*.gds'))},
               cache_note='validation/sa006/*/cache kept, git-ignored, not touched by SA-007 (no CODE_FILES edited)',
               regenerate=['python tools/sa007/drain_cutset.py', 'python tools/sa007/errata_data.py', 'python tools/sa007/passive_reference.py',
                           'python tools/sa007/coupled_reference.py', 'python tools/sa007/segmentation.py', 'python tools/sa007/physical_audit.py',
                           'python tools/sa007/quickstart_demo.py', 'python tools/sa007/figures_tables.py', 'python tools/sa007/manifest.py'])
    OUT.write_text(json.dumps(out, indent=1), encoding='utf8')
    print('evidence files', len(files), 'protected paths changed since tag:', out['changed_since_tag_in_protected_paths'])


if __name__ == '__main__':
    main()
