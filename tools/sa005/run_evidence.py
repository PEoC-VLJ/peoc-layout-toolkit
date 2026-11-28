"""SA-005 evidence -> docs/SA-005/evidence/*.json (each case in a resource-budgeted worker process).

    python tools/sa005/run_evidence.py profile       # WP2/Test F: pipeline profiling, all backends, NG10..NG1000
    python tools/sa005/run_evidence.py backends      # Test C/G: partitioned vs coupled reference, fixed current
    python tools/sa005/run_evidence.py mesh          # Test I: mesh refinement on PS_NG50
    python tools/sa005/run_evidence.py scaling       # WP6/Test H: physical scaling NG10..NG1000
    python tools/sa005/run_evidence.py baselines     # WP7/Test J/L: uniform vs taper (equal Metal3 area)
    python tools/sa005/run_evidence.py sensitivity   # WP8
Raw run folders: validation/sa005/ (untracked). Budgets are explicit; a budget kill is reported as
CAPACITY_LIMIT_* with the stage reached, never as PASS."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import run_budgeted, save, EVID, RAW  # noqa: E402

GB = 24          # process-tree memory budget (of 32 GB RAM)
PROFILE = [      # (benchmark, h, backend, wall budget s)
    ('PS_NG10', 0.15, 'dense', 1200), ('PS_NG10', 0.15, 'sparse', 1200), ('PS_NG10', 0.15, 'partitioned', 1200),
    ('PS_NG50', 0.15, 'dense', 1800), ('PS_NG50', 0.15, 'sparse', 1800), ('PS_NG50', 0.15, 'partitioned', 1800),
    ('PS_NG200', 0.15, 'dense', 2400), ('PS_NG200', 0.15, 'sparse', 3600), ('PS_NG200', 0.15, 'partitioned', 3600),
    ('PS_NG1000', 0.15, 'sparse', 3600), ('PS_NG1000', 0.15, 'partitioned', 4 * 3600),
]


def job(tag, args, wall, mem=GB):
    out = RAW / 'jobs' / f'{tag}.json'
    r = run_budgeted([*args[:1], *args[1:], out] if False else args + [out], wall_s=wall, mem_gb=mem, log_path=RAW / 'jobs' / f'{tag}.log',
                     progress_path=RAW / 'jobs' / f'{tag}.progress.json')
    res = json.loads(out.read_text()) if out.is_file() and r['status'] == 'COMPLETED' else None
    return dict(run=r, result=res)


def main(mode, only=None):
    (RAW / 'jobs').mkdir(parents=True, exist_ok=True)
    if mode == 'profile':
        for name, h, be, wall in PROFILE:
            if only and name not in only:
                continue
            tag = f'profile_{name}_h{h}_{be}'
            r = job(tag, ['profile', name, h, be], wall)
            save(f'{tag}.json', r)
            print(tag, r['run']['status'], r['run']['last_stage'], round(r['run']['wall_s']), round(r['run']['peak_tree_rss_bytes'] / 2 ** 30, 2), flush=True)
    elif mode == 'dense_ng200':        # measured cost of the dense SA-003 Schur path beyond its default port limit
        tag = 'profile_PS_NG200_h0.15_dense_forced'
        r = job(tag, ['profile', 'PS_NG200', 0.15, 'dense', '--max_dense_ports', 4000, '--spice_timeout', 3000, '--export', 0], 3600)
        save(f'{tag}.json', r); print(tag, r['run']['status'], r['run']['last_stage'], flush=True)
    elif mode == 'backends':
        for name, ref in (('PS_NG10', 'dense'), ('PS_NG50', 'dense'), ('PS_NG200', 'sparse')):
            if only and name not in only:
                continue
            r = job(f'backends_{name}', ['backends', name, ref], 4 * 3600)
            save(f'test_c_g_backends_{name}.json', r); print(name, r['run']['status'], flush=True)
    elif mode == 'verification':
        for name in ('PS_NG10', 'PS_NG50'):
            r = job(f'verification_{name}', ['verification', name], 3 * 3600)
            save(f'test_c_verification_{name}.json', r); print(name, r['run']['status'], flush=True)
    elif mode == 'mesh_fine':          # finer levels: local refinement budget raised explicitly (recorded)
        r = job('mesh_PS_NG50_fine', ['mesh', 'PS_NG50', '0.05,0.0375', '--local_points', 2000000], 6 * 3600)
        save('test_i_mesh_PS_NG50_fine.json', r); print(r['run']['status'], flush=True)
    elif mode == 'mesh':
        r = job('mesh_PS_NG50', ['mesh', 'PS_NG50', '0.3,0.15,0.075,0.05'], 6 * 3600)
        save('test_i_mesh_PS_NG50.json', r); print(r['run']['status'], flush=True)
    elif mode == 'scaling':
        for name in ('PS_NG10', 'PS_NG50', 'PS_NG200', 'PS_NG1000'):
            if only and name not in only:
                continue
            r = job(f'scaling_{name}', ['scaling', name], 6 * 3600)
            save(f'wp6_scaling_{name}.json', r); print(name, r['run']['status'], r['run']['last_stage'], flush=True)
    elif mode == 'baselines':
        for pair in (('PS_NG50', 'PS_NG50_TAPER'), ('PS_NG200', 'PS_NG200_TAPER')):
            r = job(f'baselines_{pair[1]}', ['baselines', ','.join(pair)], 4 * 3600)
            save(f'wp7_baselines_{pair[1]}.json', r); print(pair, r['run']['status'], flush=True)
    elif mode == 'sensitivity':
        r = job('sensitivity_PS_NG50', ['sensitivity', 'PS_NG50'], 6 * 3600)
        save('wp8_sensitivity_PS_NG50.json', r); print(r['run']['status'], flush=True)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1], set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None)
