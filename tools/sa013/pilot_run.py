"""SA-013 bounded multilayer pilot (decision docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md).

    python tools/sa013/pilot_run.py PHASE [ORG:TAG,...]
    phases: check | baseline | coarse | fine | seg | status

Every operating-point attempt is charged to docs/SA-013/pilot/ledger.json BEFORE it runs (failed, cancelled and
timed-out attempts count); there is no cache. Evaluation = the accepted production solve path
(optimisation.evaluate.Evaluator._solve -> MosOnResistanceExtraction, partitioned Newton, matched current, official PSP),
with the SA-012 reference candidate as topology descriptor (EM scope); the SA-013 geometry checks replace the SA-012
lower-layer invariants, which by construction reject Metal1/Metal2/via changes. One worker, sequential.

Records: docs/SA-013/pilot/records/<phase>/<org>_<tag>.json (point metrics, EM, Newton history, timings, ledger index).
Fields (fine runs): validation/sa013/pilot/fields/<org>_<tag>_<mA>mA.{raw.npz,state.npz} + docs .../fields/<...>.json.gz
(per-cut vias, energy, finger operating points) with SHA-256; see FIELD_RETENTION below.
"""
import gzip
import hashlib
import json
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'tools/sa012'))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402
from klayout_power_switch_extractor.optimisation.evaluate import Evaluator, EvalSettings, _clean  # noqa: E402
from ledger import Ledger, BudgetExceeded  # noqa: E402

I_REF, I_LOW = 0.030, 0.00375
H_COARSE, H_FINE = 0.15, 0.075
TIMEOUT_S = 1800.0
EVID = ROOT / 'docs/SA-013/pilot'
WORK = ROOT / 'validation/sa013/pilot'
FIELDS = WORK / 'fields'
MIN_MEM = 2e9 + 1e9                 # 2 GB reserve + 1 GB headroom (peak RSS of a fine NG50 solve about 0.4 GB measured in SA-012)
MIN_DISK = 3e9 + 2e9                # 3 GB reserve + 2 GB headroom for retained field records
SEG_ALT = dict(O50_B=5, O25_taper=10)    # width segments per finger at ~1.0 um per segment (accepted convention: 'contacts')
FIELD_RETENTION = ('raw.npz: per element layer, pid, vertex xy (um), vertex potentials (V), E, sheet current density K, power '
                   'density and power, area, flags (FieldSolution.export_raw_npz, production format); state.npz: full nodal '
                   'potential vector v (all system rows, NaN = floating), element -> system-row map per element block; json.gz: '
                   'per-cut via records (rows, R, V, I, P), energy check, field meta, the complete operating-point record '
                   '(finger/segment pin voltages and currents, Newton history, setpoint, conservation). Not stored: the assembled '
                   'matrix (re-assembled deterministically from GDS + settings + code fingerprint), PSP internal state.')


class PilotLedger(Ledger):
    PATH = EVID / 'ledger.json'
    SCHEMA = 'peoc.sa013.pilot_ledger/1'
    OPS = ('baseline', 'coarse', 'fine', 'low', 'segmentation', 'contingency', 'adjoint', 'diagnostic')
    OTHER = ('drc_lvs_bundles',)
    CAPS = dict(baseline=4, coarse=12, fine=8, low=8, segmentation=4, contingency=1, adjoint=3, diagnostic=1,
                operating_points_total=41, main_pilot_total=37, drc_lvs_bundles=6, campaign_wall_s=2.5 * 3600.0,
                attempt_wall_s=1800.0, min_available_memory_bytes=2e9, min_free_disk_bytes=3e9)
    DECISION = 'docs/directives/SA-013_checkpoint1_assessment_and_pilot_authorisation.md s.13'
    MAIN = ('baseline', 'coarse', 'fine', 'low', 'segmentation', 'contingency')

    def remaining(self, cat):
        r = super().remaining(cat)
        if cat in self.MAIN:
            used = sum(self.data['totals'][c] for c in self.MAIN)
            r = min(r, self.data['caps']['main_pilot_total'] - used)
        return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cands():
    return json.loads((EVID / 'candidates.json').read_text())['orgs']


_REFS = {}


def reference(org):
    """(struct, reference candidate) exactly as SA-012 evaluated them; the candidate GDS must reproduce the archived bytes."""
    if org in _REFS:
        return _REFS[org]
    if org == 'O50_B':
        import pilot as P12
        from klayout_power_switch_extractor.optimisation import sa010_methods as M
        s = G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
        cand = P12.historical_candidates(M.CommonSpace(s))['O50_hist_methodC_best']['cand']
        struct = s
    else:
        import corrective as C12
        d = C12.designs()['CM_O25_taper']
        struct, cand = d['matched'], d['cand']
    tmp = WORK / 'refcheck'; tmp.mkdir(parents=True, exist_ok=True)
    g = tmp / f'{org}.gds'
    G.write_gds(struct, cand, g, provenance=dict(label=org))
    ref_gds = ROOT / cands()[org]['reference']['gds']
    _REFS[org] = (struct, cand, dict(candidate_gds_sha256=sha(g), archived_gds_sha256=sha(ref_gds), equal=sha(g) == sha(ref_gds),
                                     geometry_hash=cand.geometry_hash))
    return _REFS[org]


class CapturingEvaluator(Evaluator):
    """Production Evaluator; records the extraction object and every raw operating-point result (incl. the field)."""

    def _extraction(self, gds, tag, settings):
        x = super()._extraction(gds, tag, settings)
        self.last_x, self.captured = x, []
        orig = x.solve_fixed_current

        def cap(*a, **k):
            c = orig(*a, **k)
            self.captured.append(c)
            return c
        x.solve_fixed_current = cap
        return x


_EVS = {}


def evaluator(org, settings):
    key = (org, json.dumps(settings.to_json(), sort_keys=True))
    if key not in _EVS:
        struct, _, _ = reference(org)
        _EVS[key] = CapturingEvaluator(struct, settings, WORK / 'eval' / org, keep=True)
    return _EVS[key]


def preflight(label):
    import psutil
    mem, disk = psutil.virtual_memory().available, shutil.disk_usage(ROOT).free
    if mem < MIN_MEM or disk < MIN_DISK:
        raise RuntimeError(f'{label}: preflight refused (available memory {mem / 1e9:.2f} GB, free disk {disk / 1e9:.2f} GB)')
    return dict(available_memory_bytes=mem, free_disk_bytes=disk)


def newton_summary(c):
    sim = c.get('simulator') or {}
    h = sim.get('history') or []
    return dict(iterations=sim.get('iterations'), evaluations=sim.get('evaluations'),
                final_residual_relative=h[-1]['residual_relative'] if h else None, final_step_v=h[-1]['max_step_v'] if h else None,
                history=h)


def retain_fields(org, tag, c, i_t):
    """Write the field record of one solved point (see FIELD_RETENTION)."""
    fs = c.get('_field')
    if fs is None:
        return dict(status='NOT_AVAILABLE', reason='no field object (point not OK)')
    FIELDS.mkdir(parents=True, exist_ok=True)
    (EVID / 'fields').mkdir(parents=True, exist_ok=True)
    stem = f'{org}_{tag}_{i_t * 1e3:g}mA'
    raw = FIELDS / f'{stem}.raw.npz'
    head = fs.export_raw_npz(raw)
    st = FIELDS / f'{stem}.state.npz'
    blocks = fs.system.element_blocks
    np.savez_compressed(st, v=fs.v, **{f'rows_{k}': b['map'][b['tri']].astype(np.int32) for k, b in enumerate(blocks)},
                        block_layer=np.array([str(b['layer']) for b in blocks]), block_pid=np.array([str(b['pid']) for b in blocks]))
    point = {k: v for k, v in c.items() if not k.startswith('_')}
    doc = dict(schema='peoc.sa013.pilot_field/1', organisation=org, candidate=tag, I_target_a=i_t, retention=FIELD_RETENTION,
               raw_npz=dict(path=str(raw.relative_to(ROOT)).replace('\\', '/'), sha256=sha(raw), bytes=raw.stat().st_size),
               state_npz=dict(path=str(st.relative_to(ROOT)).replace('\\', '/'), sha256=sha(st), bytes=st.stat().st_size),
               header=head, point=point)
    jz = EVID / 'fields' / f'{stem}.json.gz'
    with gzip.open(jz, 'wt', encoding='utf-8') as f:
        json.dump(_clean(doc), f, default=str)
    return dict(status='RETAINED', json_gz=str(jz.relative_to(ROOT)).replace('\\', '/'), json_gz_sha256=sha(jz),
                raw_npz_sha256=doc['raw_npz']['sha256'], state_npz_sha256=doc['state_npz']['sha256'],
                bytes=raw.stat().st_size + st.stat().st_size + jz.stat().st_size)


def run(phase, org, tag, settings, cats, *, keep_fields=False, after=None):
    """One charged evaluation (one prepare, len(settings.currents_a) operating points, one ledger category per point)."""
    import psutil
    c = cands()[org]['candidates'][tag]
    if c.get('status') != 'LEGAL':
        raise RuntimeError(f'{org}:{tag} is {c.get("status")}')
    gds = ROOT / c['gds']
    assert sha(gds) == c['gds_sha256'], f'{gds} changed since the manifest'
    struct, ref_cand, refck = reference(org)
    if not refck['equal']:
        raise RuntimeError(f'{org}: SA-012 reference candidate does not reproduce the archived GDS {refck}')
    label = f'{phase}:{org}:{tag}' + (f':seg{settings.segments}' if settings.segments != 'contacts' else '')
    pre = preflight(label)
    L = PilotLedger.open()
    idx = [L.charge(cat, 1, label, gds_sha256=c['gds_sha256'], settings=settings.to_json(), preflight=pre, shared_by=len(cats))
           for cat in cats]
    ev = evaluator(org, settings)
    mem_min = [psutil.virtual_memory().available]
    rss_max = [0]
    stop = threading.Event()
    me = psutil.Process()

    def watch():
        while not stop.wait(2.0):
            mem_min[0] = min(mem_min[0], psutil.virtual_memory().available)
            try:
                rss_max[0] = max(rss_max[0], me.memory_info().rss + sum(ch.memory_info().rss for ch in me.children(recursive=True)))
            except Exception:
                pass
    th = threading.Thread(target=watch, daemon=True); th.start()
    t0 = time.time()
    try:
        rec = ev._solve(gds, f'{org}_{tag}_{phase}', settings, cand=ref_cand)
    except Exception as exc:
        rec = dict(status='EVALUATION_FAILED', error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc())
    finally:
        stop.set(); th.join()
    wall = time.time() - t0
    peak = rss_max[0] or None
    peak_wset = getattr(me.memory_info(), 'peak_wset', None)
    captured = list(getattr(ev, 'captured', []))
    newton = [newton_summary(x) for x in captured]
    fields = []
    if keep_fields and rec.get('status') == 'OK':
        for x, i_t in zip(captured, settings.currents_a):
            try:
                fields.append(retain_fields(org, tag + ('' if settings.segments == 'contacts' else f'_seg{settings.segments}'), x, i_t))
            except Exception as exc:                     # never lose the solve record because of a retention error
                fields.append(dict(status='RETENTION_FAILED', error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc()))
    extra = None
    if after and rec.get('status') == 'OK':
        try:
            extra = after(ev, captured)
        except Exception as exc:
            extra = dict(status='EXPERIMENT_FAILED', error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc())
    pts = [{k: v for k, v in p.items() if not k.startswith('_')} for p in rec.get('points', [])]
    out = dict(schema='peoc.sa013.pilot_record/1', label=label, phase=phase, organisation=org, candidate=tag, contract=c.get('contract'),
               gds=c['gds'], gds_sha256=c['gds_sha256'], settings=settings.to_json(), fingerprints=ev.fp, reference_check=refck,
               status=rec.get('status'), error=rec.get('error') or rec.get('diagnostics'), failure_stage=rec.get('failure_stage'),
               mesh=rec.get('mesh'), prepare_s=rec.get('prepare_s'), wall_s=wall, peak_rss_bytes=peak,
               min_available_memory_bytes=mem_min[0], peak_wset_python_bytes=peak_wset,
               peak_rss_note='sampled every 2 s: python + ngspice children', points=pts, newton=newton, fields=fields, extra=extra, ledger_events=idx)
    L = PilotLedger.open()
    for k, i in enumerate(idx):
        p = pts[k] if k < len(pts) else {}
        L.complete(i, status=rec.get('status'), wall_s=wall, peak_rss_bytes=peak, min_available_memory_bytes=mem_min[0],
                   free_disk_after_bytes=shutil.disk_usage(ROOT).free, R_ohm=p.get('R_DS_on_ohm'),
                   newton_iterations=(newton[k] if k < len(newton) else {}).get('iterations'))
    d = EVID / 'records' / phase; d.mkdir(parents=True, exist_ok=True)
    stem = f'{org}_{tag}' + ('' if settings.segments == 'contacts' else f'_seg{settings.segments}')
    (d / f'{stem}.json').write_text(json.dumps(_clean(out), indent=1, default=str) + '\n', encoding='utf-8', newline='\n')
    shutil.rmtree(ev.workdir / 'runs', ignore_errors=True)
    for x in captured:
        x.pop('_field', None)
    ev.captured = []; ev.last_x = None
    print(label, rec.get('status'), [p.get('R_DS_on_ohm') for p in pts], f'{wall:.0f}s', f'peak {peak / 1e9 if peak else 0:.2f} GB', flush=True)
    return out


def settings(h, currents, segments='contacts'):
    return EvalSettings(currents_a=tuple(currents), h_um=h, timeout_s=TIMEOUT_S, segments=segments)


def phase_check():
    for org in ('O50_B', 'O25_taper'):
        print(org, reference(org)[2])


def phase_baseline():
    for org in ('O50_B', 'O25_taper'):
        for tag in ('REF', 'A0'):
            run('baseline', org, tag, settings(H_COARSE, (I_REF,)), ['baseline'])


def phase_coarse(which=None):
    plan = [(o, t) for o in ('O50_B', 'O25_taper') for t in ('A6', 'CTRL', 'B_M1', 'B_M2V2', 'B_COMB')] + [('O50_B', 'A2')]
    for org, tag in plan:
        if which and f'{org}:{tag}' not in which:
            continue
        if (EVID / 'records/coarse' / f'{org}_{tag}.json').is_file():
            continue
        run('coarse', org, tag, settings(H_COARSE, (I_REF,)), ['coarse'])


def phase_fine(which):
    for item in which:
        org, tag = item.split(':')
        if (EVID / 'records/fine' / f'{org}_{tag}.json').is_file():
            continue
        after = None
        if org == 'O25_taper' and tag == 'REF':
            import pilot_adjoint
            after = pilot_adjoint.experiment
        run('fine', org, tag, settings(H_FINE, (I_REF, I_LOW)), ['fine', 'low'], keep_fields=True, after=after)


def phase_seg(which):
    for item in which:
        org, tag = item.split(':')
        k = str(SEG_ALT[org])
        if (EVID / 'records/seg' / f'{org}_{tag}_seg{k}.json').is_file():
            continue
        run('seg', org, tag, settings(H_COARSE, (I_REF,), segments=k), ['segmentation'])


def phase_status():
    L = PilotLedger.open()
    print(json.dumps(dict(totals=L.data['totals'], total=L.data['operating_points_total'], wall_h=L.data['campaign_wall_s'] / 3600), indent=1))


if __name__ == '__main__':
    sys.path.append(str(Path(__file__).parent))
    ph = sys.argv[1]
    arg = sys.argv[2].split(',') if len(sys.argv) > 2 else None
    dict(check=phase_check, baseline=phase_baseline, status=phase_status)[ph]() if ph in ('check', 'baseline', 'status') else \
        dict(coarse=lambda: phase_coarse(arg), fine=lambda: phase_fine(arg), seg=lambda: phase_seg(arg))[ph]()
