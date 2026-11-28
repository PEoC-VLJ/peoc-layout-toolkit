"""One SA-005 benchmark case in its own process (launched by common.run_budgeted with a wall/memory budget).

    python tools/sa005/worker.py profile NAME H BACKEND OUT.json --progress P.json [--em 1] [--export 1]

Stages are written to the progress file as they start, so a budget kill reports the limiting stage."""
import gzip
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import extraction, counts, point_summary, em_summary, environment, RAW, _clean, I_PER_FINGER_A, FINGERS  # noqa: E402

args = sys.argv[1:]
prog_path = Path(args[args.index('--progress') + 1]); del args[args.index('--progress'):args.index('--progress') + 2]
opts = {}
while '--' in ' '.join(a[:2] for a in args):
    i = next(k for k, a in enumerate(args) if a.startswith('--'))
    opts[args[i][2:]] = args[i + 1]; del args[i:i + 2]
stages = []


def stage(name):
    stages.append(dict(stage=name, t=time.time()))
    prog_path.write_text(json.dumps(dict(stage=name, stages=stages)))


def peak_rss():
    try:
        import psutil
        info = psutil.Process().memory_info()
        return int(getattr(info, 'peak_wset', 0) or info.rss)
    except Exception:
        return None


def profile(name, h, backend, out):
    t_all = time.perf_counter()
    rec = dict(case='profile', benchmark=name, mesh_size_um=h, backend_requested=backend, environment=environment())
    stage('prepare')
    kw = dict(max_dense_ports=int(opts['max_dense_ports'])) if 'max_dense_ports' in opts else {}
    rec['options'] = dict(opts)
    x = extraction(name, h=h, backend=backend, tag=f'profile_{name}_h{h}_{backend}', **kw)
    prep = x.prepare()
    rec['prepare_status'] = prep['status']; rec['prepare_diagnostics'] = prep['diagnostics']
    rec['timings_s'] = dict(prepare=prep.get('timings_s'))
    if prep['status'] != 'PREPARED':
        rec['diagnostic_details'] = prep.get('diagnostic_details')
        return rec
    rec['counts'] = counts(x, prep)
    rec['reduction_checks'] = {k: v for k, v in x.problem.reduction.checks.items() if k not in ('levels',)}
    stage('semiconductor_solve_fixed_voltage')
    t0 = time.perf_counter()
    p = x.solve(0.1, 1.2, keep_fields=True, timeout_s=float(opts.get('spice_timeout', 3600)))
    rec['timings_s']['solve_total'] = time.perf_counter() - t0
    rec['point'] = point_summary(p)
    rec['field_recovery'] = p.get('field_recovery')
    if p.get('status') != 'OK':
        return rec
    fs = p['_field']
    stage('field_post_processing')
    t0 = time.perf_counter()
    fs.elements(); rec['field_energy'] = fs.meta['recovery'].get('energy')
    rec['layer_summary'] = fs.layer_summary()
    rec['timings_s']['field_elements_and_summary'] = time.perf_counter() - t0
    if opts.get('em', '1') == '1':
        stage('em_screening')
        from klayout_power_switch_extractor.resistance import em_screening as em
        t0 = time.perf_counter()
        rep = em.screen(fs, pitch_um=float(opts.get('pitch', 0.1)))
        rec['timings_s']['em_screening'] = time.perf_counter() - t0
        rec['em'] = em_summary(rep)
    if opts.get('export', '1') == '1':
        stage('visualisation_and_export')
        from klayout_power_switch_extractor.resistance.field_layout_export import write_analysis_layout
        t0 = time.perf_counter()
        d = RAW / f'export_{name}_h{h}'; d.mkdir(parents=True, exist_ok=True)
        if rec['counts']['fem_triangles'] > 300000:
            head = fs.export_raw_npz(str(d / 'fields_raw.npz'))
            (d / 'fields_raw_header.json').write_text(json.dumps(_clean(head), default=str))
            rec['raw_export_format'] = 'columnar npz + JSON header'
        else:
            raw = fs.export_raw(include_elements=True)
            with gzip.open(d / 'fields_raw.json.gz', 'wt', encoding='utf8') as f:
                json.dump(_clean(raw), f)
            rec['raw_export_format'] = 'per-element JSON (gzip)'
        rec['timings_s']['raw_export'] = time.perf_counter() - t0
        t0 = time.perf_counter()
        write_analysis_layout(fs, 'sheet_current', str(d / 'analysis.gds'), mapping_path=str(d / 'mapping.json'),
                              lyd25_path=str(d / 'view.lyd25'), title=f'{name} |K|')
        rec['timings_s']['analysis_layout_export'] = time.perf_counter() - t0
        rec['export_dir'] = str(d)
    rec['timings_s']['worker_total'] = time.perf_counter() - t_all
    rec['peak_rss_worker_bytes'] = peak_rss()
    return rec


if __name__ == '__main__':
    case = args[0]
    import cases as C
    if case == 'profile':
        name, h, backend, out = args[1], float(args[2]), args[3], Path(args[4])
        res = profile(name, h, backend, out)
    elif case == 'mesh':
        name, out = args[1], Path(args[3])
        res = C.mesh_study(name, [float(v) for v in args[2].split(',')], stage,
                           local_points=int(opts['local_points']) if 'local_points' in opts else None)
    elif case == 'backends':
        name, ref, out = args[1], args[2], Path(args[3])
        res = C.backend_compare(name, ref, stage)
    elif case == 'scaling':
        name, out = args[1], Path(args[2])
        res = C.scaling(name, stage)
    elif case == 'baselines':
        pair, out = args[1].split(','), Path(args[2])
        res = C.baselines(pair, stage)
    elif case == 'verification':
        name, out = args[1], Path(args[2])
        res = C.verification(name, stage)
    elif case == 'sensitivity':
        name, out = args[1], Path(args[2])
        res = C.sensitivity(name, stage)
    else:
        raise SystemExit(f'unknown case {case}')
    res['stages'] = stages
    stage('done')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_clean(res), indent=1, default=str), encoding='utf8')
