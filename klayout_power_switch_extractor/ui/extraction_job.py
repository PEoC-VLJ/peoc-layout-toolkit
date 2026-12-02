"""Extraction in a separate KLayout batch process, so the KLayout window stays responsive (rc4).

Why a process and not a thread: KLayout's embedded Python keeps the interpreter lock while its Qt event loop is idle, so a
Python thread makes almost no progress unless Python code runs in the GUI (measured: 0.16 M vs 45 M loop iterations in 4 s).
The worker is `klayout_app -b` (batch mode: no GUI, no user macros) with the SAME Python, numpy, scipy and package as the
GUI, so the result (including the FieldSolution) is transferred by pickle without any conversion.

The worker computes exactly what the in-process path computes (same functions, same arguments):
  passive: probe_extraction.extract_probe_resistance on a temporary GDS copy of the layout in the view (unsaved edits included;
           the source file is never written);
  MOSFET:  mos_extraction.MosOnResistanceExtraction on the saved GDS file (the official LVS reads the file on disk).
EM screening and the bottleneck report are evaluated in the worker as well (MOSFET contact groups need the extraction object).
The worker delivers in two phases: the extraction result first (the dialog shows it at once), then the bottleneck report, which
is only needed for Export EM and can take minutes on large layouts (PS_NG50: 133 s of 199 s, measured).
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _status(job, text):
    try:
        Path(job['status']).write_text(f'{time.time():.3f} {text}', encoding='utf8')
    except Exception:
        pass


def make_stack(key):
    from ..profiles.canonical import load_canonical, illustrative_stack
    family, value_set = key.split(':')
    if family == 'sg13g2':
        return load_canonical(value_set=value_set)
    return illustrative_stack('gf180mcu_illustrative', {'Metal1': ('34/0', 3.5e-8 / 0.57e-6)}, {},
                              semiconductor={'COMP': '22/0', 'Poly2': '30/0'}, semiconductor_cuts={'Contact': '33/0'},
                              note='GF180 Metal1 only; value from the unverified legacy profile, no spec table')


def _binding(mode_index, text):
    from ..resistance.mos_extraction import NetBinding
    return [NetBinding('marker', marker=text), NetBinding('lvs_net', net=text), NetBinding('all_recognised')][int(mode_index)]


def compare_layouts(baseline_gds, final_gds, current_a, h_um, workdir, status=None):
    """Baseline and optimised layout solved at the same fixed current (the optimiser's Compare; same calls as rc3 in process)."""
    from ..optimisation import evaluate as E, em_scope, provenance
    from ..resistance import em_screening
    status = status or (lambda text: None)
    out = []
    for label, gds in (('baseline', baseline_gds), ('optimised', final_gds)):
        status(f'{label} layout: official LVS, mesh and fixed-current solve at {current_a * 1e3:.4g} mA')
        struct, _cand, desc = provenance.load(gds)
        ev = E.Evaluator(struct, E.EvalSettings(currents_a=(current_a,), h_um=h_um), Path(workdir) / 'compare', keep=True)
        x = ev._extraction(Path(gds), f'cmp_{label}', ev.settings)
        x.prepare()
        c = x.solve_fixed_current(current_a, 1.2, 0.0, keep_fields=True)
        fs = c['_field']
        scoped = em_scope.evaluate(fs, struct, desc, ev.stack, net_current_a=current_a)
        out.append(dict(label=label, gds=gds, fs=fs, em=em_screening.screen(fs), scoped=scoped, point=c))
    return out


def bottlenecks_applicable(payload):
    if 'extraction' not in payload:
        return False
    r = payload['extraction']
    fs = r['point'].get('_field') if 'point' in r else r.get('_field')
    return fs is not None and payload.get('em') is not None and ('point' in r or fs.physical)


def bottlenecks_for(payload):
    """The bottleneck report of a computed payload (same call and reference current as the in-process path), or None."""
    from ..resistance.bottlenecks import bottleneck_report
    if not bottlenecks_applicable(payload):
        return None
    r = payload['extraction']
    if 'point' in r:
        fs = r['point']['_field']; i_ref = r['point']['external']['currents_into_network_a']['D']
    else:
        fs = r['_field']; i_ref = r['physical_excitation']['I_A_a']
    return bottleneck_report(fs, payload['em'], reference_current_a=i_ref)


def compute(job, status=None, defer_bottlenecks=False):
    """Run one extraction described by `job` (plain JSON data). Returns the payload the dialog applies:
    dict(extraction, head, text, em, bottlenecks). Raises on errors (the caller reports them).
    defer_bottlenecks: leave the bottleneck report out (bottlenecks_pending=True); `bottlenecks_for` computes it afterwards."""
    status = status or (lambda text: None)
    if job['mode'] == 'compare':
        return dict(compare_data=compare_layouts(job['baseline'], job['final'], job['current_a'], job['h_um'], job['workdir'], status))
    if defer_bottlenecks:
        p = compute(dict(job, _defer=True), status)
        p['bottlenecks_pending'] = bottlenecks_applicable(p)
        return p
    from ..resistance.probe_extraction import extract_probe_resistance, ProbeSpec
    from ..resistance import presentation as pres
    from ..resistance.em_screening import screen
    from ..resistance.bottlenecks import bottleneck_report
    stack = make_stack(job['tech_key'])
    a = ProbeSpec(job['probe_a'][0], job['probe_a'][1]); b = ProbeSpec(job['probe_b'][0], job['probe_b'][1])
    if job['mode'] == 'passive':
        status('meshing, assembling and solving the passive network')
        try:                                       # read as a Layout object, exactly as the dialog passes the view's layout
            import pya as _db
        except ImportError:
            import klayout.db as _db
        ly = _db.Layout(); ly.read(job['gds'])
        r = extract_probe_resistance(ly, stack, a, b, cell_name=job['cell'], mesh_size_um=job['mesh_um'], method=job['method'],
                                     allow_common_terminal=job['common'], excitation=job.get('excitation'), keep_fields=True)
        head, text = pres.passive_summary(r)
        fs = r.get('_field'); em = bn = None
        if fs is not None:
            status('field post-processing and EM screening')
            em = screen(fs)
            bn = bottleneck_report(fs, em, reference_current_a=r['physical_excitation']['I_A_a']) if fs.physical and not job.get('_defer') else None
            r.update(em_screening=em, bottlenecks=bn, field_id=fs.field_id)
        return dict(extraction=r, head=head, text=text, em=em, bottlenecks=bn)
    from ..resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, contact_groups
    m = job['mos']
    setup = MosSetup(drain=a, source=b, gate=_binding(*m['gate']), body=_binding(*m['body']), corner=m['corner'],
                     temperature_c=m['temperature_c'], mesh_size_um=job['mesh_um'], cell_name=job['cell'],
                     width_segments=m['segments'] or 'contacts')
    status('official LVS, device recognition, mesh and network reduction (the longest stage for large layouts)')
    x = MosOnResistanceExtraction(job['gds'], stack, setup, workdir=tempfile.mkdtemp(prefix='peoc_mos_'))
    x.prepare()
    status(f"coupled PSP solution at V_DS {m['vds']} V, V_GS {m['vgs']} V (ngspice)")
    point = x.solve(m['vds'], m['vgs'], m['vbs'], keep_fields=True)
    r = dict(schema='peoc.mos_gui_result/1', mode='MOSFET_ON_RESISTANCE', status=point['status'], prepare=x.prepared, point=point,
             fields=point.get('fields'), layout=dict(path=job['source_path'], sha256=job.get('source_sha256'), note='GDS read only'))
    head, text = pres.mos_summary(x.prepared, point, names={c.gds: n for n, c in stack.conductors.items()})
    fs = point.get('_field'); em = bn = None
    if fs is not None:
        status('field post-processing and EM screening')
        em = screen(fs, contact_groups=contact_groups(x, point))
        bn = None if job.get('_defer') else bottleneck_report(fs, em, reference_current_a=point['external']['currents_into_network_a']['D'])
        r.update(em_screening=em, bottlenecks=bn, field_id=fs.field_id)
    return dict(extraction=r, head=head, text=text, em=em, bottlenecks=bn)


def _parent_alive():
    """False when the KLayout window that started this worker has exited (PEOC_PARENT_PID); True if unknown."""
    pid = os.environ.get('PEOC_PARENT_PID')
    if not pid:
        return True
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code)); k32.CloseHandle(h)
            return bool(ok) and code.value == 259                  # STILL_ACTIVE
        os.kill(int(pid), 0)
        return True
    except Exception:
        return True


def _write(obj, path):
    tmp = Path(str(path) + '.part')
    with open(tmp, 'wb') as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)                              # atomic: the dialog never reads a partial file


def worker_main(job_path):
    """Phase 1: result.pkl. Phase 2 (if applicable): bottlenecks.pkl or bottlenecks_error.txt. Status DONE at the end."""
    job = json.loads(Path(job_path).read_text(encoding='utf8'))
    t0 = time.time()
    try:
        payload = compute(job, status=lambda text: _status(job, text), defer_bottlenecks=True)
        payload['wall_s'] = time.time() - t0
        _status(job, 'writing the result')
        _write(payload, job['result'])
    except BaseException:
        Path(job['error']).write_text(traceback.format_exc(), encoding='utf8')
        _status(job, 'FAILED')
        return
    if payload.get('bottlenecks_pending') and _parent_alive():     # nobody to deliver to once KLayout has closed
        _status(job, 'bottleneck report (for Export EM), after the result')
        bn_path = Path(job['result']).with_name('bottlenecks.pkl')
        try:
            t1 = time.time()
            bn = bottlenecks_for(payload)
            _write(dict(bottlenecks=bn, field_id=bn.get('field_id') if bn else None, wall_s=time.time() - t1), bn_path)
        except BaseException:
            bn_path.with_name('bottlenecks_error.txt').write_text(traceback.format_exc(), encoding='utf8')
    _status(job, 'DONE')


def klayout_executable():
    """The KLayout executable that runs this GUI (batch mode is used for the worker)."""
    import pya
    exe = None
    try:
        base = Path(pya.Application.instance().inst_path())
        for name in ('klayout_app.exe', 'klayout.exe', 'klayout_app', 'klayout'):
            if (base / name).is_file():
                exe = base / name; break
    except Exception:
        pass
    if exe is None:
        exe = Path(sys.executable) if Path(sys.executable).stem.lower().startswith('klayout') else None
    if exe is None:
        raise RuntimeError('KLayout executable not found for the background extraction')
    return str(exe)


class BackgroundExtraction:
    """One running worker. The dialog polls `poll()` from a QTimer; the KLayout window stays responsive."""

    def __init__(self, job, exe=None):
        import subprocess
        self.dir = Path(tempfile.mkdtemp(prefix='peoc_job_'))
        job = dict(job, result=str(self.dir / 'result.pkl'), error=str(self.dir / 'error.txt'), status=str(self.dir / 'status.txt'))
        self.job = job
        (self.dir / 'job.json').write_text(json.dumps(job, indent=1), encoding='utf8')
        env = dict(os.environ, PEOC_JOB=str(self.dir / 'job.json'), PEOC_REPO_ROOT=str(ROOT), PEOC_PARENT_PID=str(os.getpid()))
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        self.t0 = time.time()
        self.proc = subprocess.Popen([exe or klayout_executable(), '-b', '-r', str(Path(__file__).with_name('extraction_worker.py'))],
                                     env=env, cwd=str(self.dir), stdout=open(self.dir / 'worker.log', 'w'), stderr=subprocess.STDOUT,
                                     creationflags=flags)

    def stage(self):
        try:
            return Path(self.job['status']).read_text(encoding='utf8').split(' ', 1)[1]
        except Exception:
            return 'starting the worker (KLayout batch process)'

    def elapsed(self):
        return time.time() - self.t0

    def poll(self):
        """None while running; else ('done', payload) or ('failed', text). 'done' comes as soon as the result file exists; the
        worker may then still compute the bottleneck report (payload['bottlenecks_pending']; see poll_bottlenecks)."""
        res, err = Path(self.job['result']), Path(self.job['error'])
        if res.is_file():
            with open(res, 'rb') as f:
                payload = pickle.load(f)
            if not payload.get('bottlenecks_pending'):
                self.cleanup()
            return 'done', payload
        if self.proc.poll() is None:
            return None
        text = err.read_text(encoding='utf8') if err.is_file() else ''
        if not text:
            try:
                text = (self.dir / 'worker.log').read_text(encoding='utf8', errors='replace')[-3000:]
            except Exception:
                text = ''
            text = f'worker ended with exit code {self.proc.returncode} without a result.\n{text}'
        return 'failed', text

    def poll_bottlenecks(self):
        """Phase 2: None while computing; ('done', dict(bottlenecks, field_id, wall_s)) or ('failed', text). Cleans up when finished."""
        bn = Path(self.job['result']).with_name('bottlenecks.pkl')
        if bn.is_file():
            with open(bn, 'rb') as f:
                out = pickle.load(f)
            self.cleanup()
            return 'done', out
        if self.proc.poll() is None:
            return None
        e = bn.with_name('bottlenecks_error.txt')
        text = e.read_text(encoding='utf8') if e.is_file() else f'worker ended with exit code {self.proc.returncode} without the report'
        self.cleanup()
        return 'failed', text

    def cancel(self):
        if self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(5)
            except Exception:
                pass
        self.cleanup()

    def cleanup(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)
