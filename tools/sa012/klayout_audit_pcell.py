# KLayout batch script (run through tools/sa003/pcell_runtime.py) -- SA-012 WP1 PCell audit.
#
# For each requested (w_um, ng) of the official `nmos` PCell (l = 0.13 um): actual geometry of the generated
# instance -- active bbox, merged active regions (diffusion sharing), gate stripes and their widths, Metal1 S/D
# stripes, Contacts per S/D stripe -- and the PCell's own parameter values. Prints one PEOC_AUDIT line (JSON).
#   -rd orgs=50:10,50:5,50:20,50:25
import json
import os
import sys
os.environ.pop('PYTHONHOME', None)
for s in os.environ['PEOC_PYCELL'].split(os.pathsep):
    sys.path.insert(0, s)
import pya
import sg13g2_pycell_lib

g = globals()
ORGS = [tuple(float(v) for v in o.split(':')) for o in g.get('orgs', '50:10').split(',')]
ly = pya.Layout(); ly.dbu = 0.001; ly.technology_name = sg13g2_pycell_lib.SG13_Tech.TECH_NAME
L = lambda l, d=0: ly.layer(l, d)
ACT, POLY, CONT, M1 = L(1), L(5), L(6), L(8)
reg = lambda c, lay: pya.Region(c.begin_shapes_rec(lay))
out = []
for w, ng in ORGS:
    rec = dict(w_um=w, ng=int(ng), l_um=0.13, finger_w_um=w / ng)
    try:
        c = ly.create_cell('nmos', 'SG13_dev', {'w': f'{w:g}u', 'l': '0.13u', 'ng': str(int(ng))})
        if c is None or c.bbox().empty():
            raise RuntimeError('PCell produced no geometry')
        act = reg(c, ACT).merged()
        gates = sorted((p.bbox().to_dtype(ly.dbu) for p in (reg(c, POLY).merged() & act).each()), key=lambda b: b.left)
        stripes = sorted((p.bbox().to_dtype(ly.dbu) for p in reg(c, M1).merged().each()), key=lambda b: b.left)
        conts = [p.bbox().to_dtype(ly.dbu) for p in reg(c, CONT).merged().each()]
        per = [sum(1 for k in conts if s.left - 1e-6 <= k.center().x <= s.right + 1e-6) for s in stripes]
        ab = act.bbox().to_dtype(ly.dbu)
        pitches = [round(gates[i + 1].left - gates[i].left, 4) for i in range(len(gates) - 1)]
        pars = {k: str(v) for k, v in c.pcell_parameters_by_name().items()} if hasattr(c, 'pcell_parameters_by_name') else {}
        rec.update(status='GENERATED', active_regions=act.count(), active_bbox_um=[ab.left, ab.bottom, ab.right, ab.top],
                   active_w_um=ab.width(), active_h_um=ab.height(), gate_stripes=len(gates),
                   gate_length_um=sorted({round(gt.width(), 4) for gt in gates}), gate_width_um=sorted({round(gt.height(), 4) for gt in gates}),
                   gate_pitch_um=sorted(set(pitches)), md_stripes=len(stripes), md_stripe_w_um=sorted({round(s.width(), 4) for s in stripes}),
                   contacts_per_md_stripe=sorted(set(per)), contacts_total=len(conts), cell_bbox_um=str(c.bbox().to_dtype(ly.dbu)),
                   pcell_parameters=pars)
    except Exception as exc:
        rec.update(status='REFUSED', error=f'{type(exc).__name__}: {exc}')
    out.append(rec)
print('PEOC_AUDIT ' + json.dumps(out))
