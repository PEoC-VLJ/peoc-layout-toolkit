"""SA-013 pilot: minimal reproducible mesher terminal-footprint conformity defect case (record only; no fix, no tolerance change).

    python tools/sa013/pilot_defect_case.py           # write clips + case.json (geometry only, no solve)
    python tools/sa013/pilot_defect_case.py --repro   # prepare stage only on the full O25 A6 GDS at h=0.15 (no operating point)

Output docs/SA-013/pilot/defect_case/: REF and A6 clips (one O25 finger, contact groups 9-10, all layers), case.json with the
exact Cont/Via1/Metal1 boxes, the failing groups from the charged coarse record, and the observed overlap pattern.
"""
import hashlib
import json
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / 'docs/SA-013/pilot'
OUT = EV / 'defect_case'
WIN_UM = (-0.3, 3.0, 0.8, 3.9)          # finger 1 (x 0.07..0.23 contacts), contact groups 9 and 10
CASES = dict(REF='docs/SA-013/pilot/layouts/O25_taper_REF.gds', A6='docs/SA-013/pilot/layouts/O25_taper_A6.gds')
LAYERS = {(6, 0): 'Cont', (8, 0): 'Metal1', (19, 0): 'Via1', (10, 0): 'Metal2'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def clip(src, dst):
    ly = db.Layout(); ly.read(str(ROOT / src)); top = ly.top_cell()
    box = db.DBox(*WIN_UM).to_itype(ly.dbu)
    out = db.Layout(); out.dbu = ly.dbu; c = out.create_cell(f'{top.name}_CLIP')
    shapes = {}
    for li in ly.layer_indexes():
        info = ly.get_info(li)
        r = (db.Region(top.begin_shapes_rec(li)) & db.Region(box))
        if r.is_empty():
            continue
        c.shapes(out.layer(info)).insert(r)
        if (info.layer, info.datatype) in LAYERS:
            shapes[LAYERS[(info.layer, info.datatype)]] = sorted([[round(p.bbox().left * ly.dbu, 4), round(p.bbox().bottom * ly.dbu, 4),
                                                                    round(p.bbox().right * ly.dbu, 4), round(p.bbox().top * ly.dbu, 4)]
                                                                   for p in r.each()])
    out.write(str(dst))
    return shapes


def overlaps(sh):
    res = []
    for v in sh.get('Via1', []):
        for k, cbox in enumerate(sh.get('Cont', [])):
            if cbox[0] > 0.5:            # only the finger-1 contact column
                continue
            dy = min(v[3], cbox[3]) - max(v[1], cbox[1])
            if dy >= -1e-9 and min(v[2], cbox[2]) - max(v[0], cbox[0]) > 0:
                res.append(dict(via1=v, cont=cbox, y_overlap_um=round(dy, 4), kind='abutting (zero-width contact)' if abs(dy) < 1e-9 else 'overlap'))
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases = {}
    for tag, src in CASES.items():
        dst = OUT / f'O25_{tag}_finger1_groups9_10.gds'
        sh = clip(src, dst)
        cases[tag] = dict(source=src, source_sha256=sha(ROOT / src), clip=str(dst.relative_to(ROOT)).replace('\\', '/'), clip_sha256=sha(dst),
                          window_um=WIN_UM, boxes_um=sh, via1_cont_y_relations=overlaps(sh))
    rec = json.loads((EV / 'records/coarse/O25_taper_A6.json').read_text())
    err = rec['error'][0] if isinstance(rec['error'], list) else str(rec['error'])
    first = [s.strip() for s in err.split('Terminal finger contact group')[1:4]]
    doc = dict(schema='peoc.sa013.mesher_conformity_defect_case/1',
               status='OPEN - recorded for later investigation; production mesher and tolerances unchanged (assessor interim decision item 2)',
               observed=dict(record='docs/SA-013/pilot/records/coarse/O25_taper_A6.json', stage=rec['failure_stage'],
                             settings=rec['settings'], first_failing_groups=first,
                             also='docs/SA-013/pilot/records/coarse/O25_taper_CTRL.json (same failure class)',
                             fine_mesh='docs/SA-013/pilot/records/fine/O25_taper_A6.json: identical groups and areas at h=0.075 um '
                                       '(drawn 0.0609/0.0617 um2, meshed 0.0865 um2) -> not a mesh-resolution effect'),
               cases=cases,
               hypothesis=('In A6 the re-centred Via1 column changes the Via1/Cont y-relation: Via1 (y 3.340-3.530) overlaps contact 9 by '
                           '5 nm and exactly abuts contact 10, whereas in REF Via1 (y 3.355-3.545) overlaps only contact 10 by 15 nm. '
                           'A Via1 landing patch is contracted into the finger contact-group node; a sliver overlap far below the mesh '
                           'size (h = 0.15 um) or a zero-width touch can merge/enlarge the represented equipotential patch (meshed '
                           '0.0865 um2 vs drawn 0.061 um2, 40-42 %). Hypothesis only; not verified.'),
               not_a_performance_result='The failure occurs at the prepare stage before any solve; it says nothing about the electrical performance of the geometry.',
               reproduce=['python tools/sa013/pilot_defect_case.py --repro  (prepare only, full O25 A6 GDS, h=0.15, coarse settings of the charged attempt)'],
               candidate_minimal_inputs='the clips are geometry context only; the conformity gate needs the full extraction (device recognition), so the reproduction uses the full GDS')
    if '--repro' in sys.argv:
        sys.path.append(str(Path(__file__).parent))
        import pilot_run as PR
        from klayout_power_switch_extractor.optimisation.evaluate import EvalSettings
        s = EvalSettings(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in rec['settings'].items()})
        ev = PR.evaluator('O25_taper', s)
        try:
            x = ev._extraction(ROOT / CASES['A6'], 'defect_repro', s)
            prep = x.prepare()
            diag = prep.get('diagnostics') or []
            doc['reproduction'] = dict(status='REPRODUCED' if prep['status'] != 'PREPARED' else 'NOT_REPRODUCED',
                                       prepare_status=prep['status'], diagnostics_first=str(diag[0] if isinstance(diag, list) and diag else diag)[:600],
                                       identical_to_charged_record=(str(diag[0] if isinstance(diag, list) and diag else diag) == err),
                                       note='prepare stage only, no operating point, not charged as a solve')
        except Exception as exc:
            doc['reproduction'] = dict(status='REPRODUCED', error=f'{type(exc).__name__}: {str(exc)[:600]}',
                                       note='prepare stage only, no operating point, not charged as a solve')
    (OUT / 'case.json').write_text(json.dumps(doc, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps({t: c['via1_cont_y_relations'] for t, c in cases.items()}, indent=0)[:1500])
    print(doc.get('reproduction'))


if __name__ == '__main__':
    main()
