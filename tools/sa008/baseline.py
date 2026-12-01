"""SA-008 Test A: frozen baseline, tag, evidence/layout hashes, accepted SA-006 cache manifest, runtime.

    python tools/sa008/baseline.py [--label before|after] -> docs/SA-008/evidence/baseline_<label>.json

The SA-006 evaluation caches stay where they are (git-ignored); this only reads them."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-008/evidence'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
CACHES = ['validation/sa006/PS_NG50/cache', 'validation/sa006/PS_NG200/cache', 'validation/sa006/cache_ng10']
FROZEN_DIRS = ['docs/SA-006', 'docs/SA-007', 'Examples/sa002_demo', 'Examples/sa003_nmos', 'Examples/sa005_benchmarks',
               'Examples/sa006_results', 'Examples/library']


def tree_hashes(rel):
    out = {}
    for p in sorted((ROOT / rel).rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts:
            out[str(p.relative_to(ROOT)).replace('\\', '/')] = sha(p)
    return out


def cache_manifest(rel):
    d = ROOT / rel
    files = sorted(d.glob('*.json'))
    rows, codes, versions, total = [], {}, {}, 0
    for p in files:
        b = p.read_bytes(); total += len(b)
        rec = json.loads(b)
        f = rec.get('cache_fields', {})
        code = f.get('code'); codes[code] = codes.get(code, 0) + 1
        v = rec.get('evaluator_version'); versions[v] = versions.get(v, 0) + 1
        rows.append(dict(key=p.stem, bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), key_matches_name=rec.get('cache_key') == p.stem))
    return dict(path=rel, count=len(files), total_bytes=total, code_fingerprints=codes, evaluator_versions=versions,
                schema='<cache_key>.json = evaluation record + cache_key + cache_fields(geometry_hash, source_sha256, settings, stack, runtime, code)',
                entries=rows)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--label', default='before'); a = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    from klayout_power_switch_extractor.optimisation import evaluate as ev
    rt = subprocess.run([sys.executable, 'tools/runtime/verify_psp_runtime.py'], cwd=ROOT, capture_output=True, text=True)
    du = shutil.disk_usage(ROOT)
    tags = {t: git('rev-parse', f'{t}^{{commit}}') for t in ('sa006-implementation', 'sa007-implementation', 'v0.4.0.dev6-baseline')}
    frozen = {}
    for d in FROZEN_DIRS:
        frozen.update(tree_hashes(d))
    committed_diff = git('diff', '--name-only', 'b42bd2e', 'HEAD', '--', *FROZEN_DIRS, 'IHP-Open-PDK-main', 'third_party')
    worktree_diff = git('status', '--porcelain', '--', *FROZEN_DIRS, 'IHP-Open-PDK-main', 'third_party')
    out = dict(schema='peoc.sa008.baseline/1', label=a.label, head=git('rev-parse', 'HEAD'), branch=git('branch', '--show-current'),
               start_revision=git('rev-parse', 'b42bd2e'), head_descends_from_start=subprocess.run(
                   ['git', 'merge-base', '--is-ancestor', 'b42bd2e', 'HEAD'], cwd=ROOT).returncode == 0,
               tags=tags, tags_expected=dict(sa006=tags['sa006-implementation'].startswith('4d60c3b'),
                                             sa007=tags['sa007-implementation'].startswith('cfe2f4f')),
               frozen_paths_changed_since_start=[x for x in committed_diff.splitlines() if x],
               frozen_paths_uncommitted=[x for x in worktree_diff.splitlines() if x],
               frozen_file_count=len(frozen), frozen_sha256=frozen,
               current_code_fingerprint=ev.code_fingerprint(), evaluator_version=ev.EVALUATOR_VERSION,
               sa006_caches=[cache_manifest(c) for c in CACHES if (ROOT / c).is_dir()],
               cache_policy='SA-006 caches read-only and kept in place; SA-008 runs use validation/sa008/* only; the cache key '
                            'contains the code fingerprint, so entries of the SA-006 code can never be returned to the SA-008 code',
               runtime_verify=dict(returncode=rt.returncode, stdout_tail=rt.stdout.strip().splitlines()[-6:]),
               python=platform.python_version(), platform=platform.platform(), disk_free_gb=round(du.free / 1e9, 1))
    EV.mkdir(parents=True, exist_ok=True)
    (EV / f'baseline_{a.label}.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    print('tags ok', out['tags_expected'], 'frozen files', len(frozen), 'changed', out['frozen_paths_changed_since_start'],
          'caches', [(c['path'], c['count'], len(c['code_fingerprints'])) for c in out['sa006_caches']],
          'runtime rc', rt.returncode, 'free GB', out['disk_free_gb'])


if __name__ == '__main__':
    main()
