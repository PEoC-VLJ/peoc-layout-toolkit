"""SA-012 WP2: deterministic generation of the finger-organisation family from the official PCells.

    python tools/sa012/generate.py

Generator: tools/sa012/klayout_make_org.py (SA-005 recipe + organisation parameters), run through
tools/sa003/pcell_runtime.py. Output layouts: Examples/sa012/<cell>.gds/.cdl; record Examples/sa012/generation.json.

1. Reproduction: PS_NG50 and PS_NG10 are regenerated with the SA-012 generator (into validation/sa012/repro) and must be
   byte-identical to Examples/sa005_benchmarks/*.gds. The anchor layout used by SA-012 is the historical file itself.
2. Organisations at the NG50 anchor (W_tot = 250 um, 5 unit cells in one row, WA = 31 um = the historical array width,
   so pads, headers and the Metal3 comb keep the historical coordinates): 25 x 10, 100 x 2.5, 125 x 2 um. An organisation
   that does not fit (>= 1 um between unit cells) is recorded as EXCLUDED with the generator's reason.
3. NG10-size debugging (W_tot = 50 um, one unit cell, WA = 5.4 um): 5 x 10 um.
4. Resource-matched sensitivity: 25 x 10 um with at most 5 Via2 rows per crossing (Via2 count of PS_NG50).
Byte-reproducible GDS (no timestamps)."""
import ast
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/sa003'))
from pcell_runtime import run_klayout  # noqa: E402

SCRIPT = ROOT / 'tools/sa012/klayout_make_org.py'
OUT = ROOT / 'Examples/sa012'
WORK = ROOT / 'validation/sa012/generate'
HIST = ROOT / 'Examples/sa005_benchmarks'

# name, w_unit, ng, cols, wa, purpose
REPRO = [('PS_NG50', 50, 10, 5, None), ('PS_NG10', 50, 10, 1, None), ('PS_NG50', 50, 10, 5, 31.0)]
ORGS = [('SA12_NG50_O25x10', 50, 5, 5, 31.0, 'NG50 anchor, 25 fingers x 10 um'),
        ('SA12_NG50_O100x2p5', 50, 20, 5, 31.0, 'NG50 anchor, 100 fingers x 2.5 um'),
        ('SA12_NG50_O125x2', 50, 25, 5, 31.0, 'NG50 anchor, 125 fingers x 2 um'),
        ('SA12_NG10_O5x10', 50, 5, 1, 5.4, 'NG10-size debugging, 5 fingers x 10 um'),
        ('SA12_NG50_O25x10_V2CAP', 50, 5, 5, 31.0, 'NG50 anchor, 25 x 10 um, Via2 rows per crossing capped at the anchor value 5 '
         '(resource-matched sensitivity: Via2 count equal to PS_NG50)', 5)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make(name, w, ng, cols, wa, out_dir, v2rows=0):
    out_dir.mkdir(parents=True, exist_ok=True)
    gds, cdl = out_dir / f'{name}.gds', out_dir / f'{name}.cdl'
    args = dict(out=gds, cdl=cdl, cell=name, cols=cols, rows=1, profile='uniform', header_um=5.0, hmin_um=1.0, pad_um=10.0,
                w_unit=w, ng=ng)
    if wa:
        args['wa'] = wa
    if v2rows:
        args['v2rows'] = v2rows
    try:
        rec = run_klayout(SCRIPT, args, workdir=WORK / f'{name}_{ng}_{wa}', timeout=1800)
    except RuntimeError as exc:
        msg = str(exc)
        reason = next((l.strip() for l in msg.splitlines() if 'does not fit' in l), msg[-400:])
        return dict(status='EXCLUDED', reason=reason, params=dict(w_unit_um=w, ng=ng, cols=cols, wa_um=wa, v2rows=v2rows))
    line = next(l for l in rec['stdout'].splitlines() if l.startswith('PEOC_LAYOUT'))
    return dict(status='GENERATED', params=dict(w_unit_um=w, ng=ng, cols=cols, wa_um=wa, v2rows=v2rows), layout=ast.literal_eval(line[len('PEOC_LAYOUT '):]),
                gds=str(gds.relative_to(ROOT)).replace('\\', '/'), gds_sha256=sha(gds), cdl_sha256=sha(cdl))


def main():
    hist = {p.name: sha(p) for p in HIST.glob('*.gds')}
    rec = dict(schema='peoc.sa012.generation/1', generator=str(SCRIPT.relative_to(ROOT)).replace('\\', '/'),
               generator_sha256=sha(SCRIPT), recipe_source='tools/sa005/klayout_make_array.py',
               recipe_source_sha256=sha(ROOT / 'tools/sa005/klayout_make_array.py'), reproduction=[], organisations={})
    for name, w, ng, cols, wa in REPRO:
        r = make(name, w, ng, cols, wa, ROOT / 'validation/sa012/repro' / f'wa_{wa}')
        r['historical_sha256'] = hist.get(f'{name}.gds')
        r['byte_identical'] = r.get('gds_sha256') == r['historical_sha256']
        rec['reproduction'].append(r)
        print('repro', name, wa, r['status'], r['byte_identical'], flush=True)
    for name, w, ng, cols, wa, purpose, *v2 in ORGS:
        r = make(name, w, ng, cols, wa, OUT, *v2)
        r['purpose'] = purpose
        rec['organisations'][name] = r
        print(name, r['status'], r.get('reason') or {k: r['layout'][k] for k in ('fingers', 'finger_w_um', 'total_w_um', 'array_w_um', 'via1_S', 'via1_D', 'via2_S', 'via2_D', 'bbox')}, flush=True)
    rec['historical_sources_sha256'] = hist
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'generation.json').write_text(json.dumps(rec, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    for p in HIST.glob('*.gds'):
        assert sha(p) == hist[p.name], f'historical source changed: {p}'
    return 0 if all(r['byte_identical'] for r in rec['reproduction']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
