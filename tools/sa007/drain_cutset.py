"""SA-007 WP1: drain-side Metal3 cut-set capacity proof, verified on the actual geometry.

    python tools/sa007/drain_cutset.py   -> docs/SA-007/evidence/drain_cutset_proof.json

The drain is the terminal whose external current is prescribed (ideal current source in the fixed-current
solve), so KCL on a drain-side region needs no assumption on gate/body leakage.

Per benchmark (PS_NG50, PS_NG200, PS_NG1000) this script uses klayout.db directly on the GDS, independently
of geometry.recognise() claims (recognise is used only to read the declared parameters, which are then
re-checked), and verifies:
  T1 no conductor or cut layer above Metal3 (Via3/Metal4/Via4/Metal5/TopVia1/TopMetal1/TopVia2/TopMetal2);
  T2 the drain marker 9000/0 lies inside the D pad and overlaps no Metal1/Metal2 (injection into Metal3 only);
  T3 every Via2 cut lies inside a comb stripe; no Via2 under the pads or in the header band;
  T4 on the source geometry, the extremal stage-2 geometry (every extension e = e_max, built by the SA-006
     generator) and every SA-006 finalist/transfer GDS of that benchmark: cutting the drain Metal3 net with
     C1 (horizontal chord through the lead piece of the pad-adjacent drain stripe) and C2 (vertical chord
     through the drain header at the centre of the first source column from the drain pad) separates the
     region Omega containing the D pad from every Via2 cut; Omega contains no Via2; C2 meets the drain net
     only in the header;
  T5 the width bounds of C1 and C2 over the declared domain D:
        w(C1) = w_last + e_near <= w_last + e_max (extension on the envelope side is not drawn),
        w(C2) = h_1 <= H_MAX;
     both > 0.30 um, so Metal3 rule A (2 mA/um x width) applies to both.
KCL on Omega: I_D = I_C1 + I_C2, so if both sections pass, |I_D| <= J (w_last + e_max + H_MAX).
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.optimisation import geometry as G, provenance  # noqa: E402

OUT = ROOT / 'docs/SA-007/evidence/drain_cutset_proof.json'
BENCH = ROOT / 'Examples/sa005_benchmarks'
RES = ROOT / 'Examples/sa006_results'
J_MA_PER_UM = 2.0                     # SG13G2 Rev. 1.2 s.2.15 Metal3 rule A (width > 0.30 um), as in SA-006
SETPOINT_REL_TOL = 1e-6               # conservative; recorded maximum setpoint error is 5.6e-11 (SA-006 evidence)
I_PER_FINGER = 0.6e-3
FINGERS = dict(PS_NG50=50, PS_NG200=200, PS_NG1000=1000)
ABOVE_M3 = {'Via3': (49, 0), 'Metal4': (50, 0), 'Via4': (66, 0), 'Metal5': (67, 0), 'TopVia1': (125, 0),
            'TopMetal1': (126, 0), 'TopVia2': (133, 0), 'TopMetal2': (134, 0)}
M1, M2, M3, V2, DMARK = (8, 0), (10, 0), (30, 0), (29, 0), (9000, 0)
D = G.to_dbu


def region(ly, top, ld):
    li = ly.find_layer(*ld)
    return db.Region() if li is None else db.Region(top.begin_shapes_rec(li)).merged()


def drain_topology(m3, v2, st, label):
    """Cut test on one Metal3 region (DBU). Returns the measured chords and the separation result."""
    comps = list(m3.merged().each())
    dpad = G._box(*st.pads['D'])
    dnet = [p for p in comps if not (db.Region(p) & db.Region(dpad)).is_empty()]
    assert len(dnet) == 1, label
    net = db.Region(dnet[0])
    last = st.stripes[-1]
    src_col = st.stripes[-2]
    assert last.net == 'D' and src_col.net == 'S' and abs(last.x1 - st.wa) < 1e-9
    xc = D((src_col.x0 + src_col.x1) / 2)
    yc1 = D((last.lead[0] + last.lead[1]) / 2)
    BIG = 10 ** 9
    # C2: vertical line through x_c, intersected with the drain net
    vline = net & db.Region(db.Box(xc, -BIG, xc + 1, BIG))
    v_iv = sorted((p.bbox().bottom, p.bbox().top) for p in vline.each())
    # C1: horizontal line through y_c1, the chord containing the last stripe
    hline = net & db.Region(db.Box(-BIG, yc1, BIG, yc1 + 1))
    h_iv = sorted((p.bbox().left, p.bbox().right) for p in hline.each())
    c1 = [iv for iv in h_iv if iv[1] >= D(last.x1) - 1]
    assert len(c1) == 1, (label, h_iv)
    c1 = c1[0]
    # remove the two chords (2-DBU slivers) and find the component containing the pad
    cut = db.Region(db.Box(c1[0] - 2, yc1 - 1, c1[1] + 2, yc1 + 1)) + db.Region(db.Box(xc - 1, v_iv[0][0] - 2, xc + 1, v_iv[0][1] + 2))
    rest = (net - cut).merged()
    omega = [p for p in rest.each() if not (db.Region(p) & db.Region(dpad)).is_empty()]
    assert len(omega) == 1, label
    om = db.Region(omega[0])
    via_in_omega = (v2 & om).count()
    via_in_cut = (v2 & cut).count()
    # every drain Via2 outside omega (separation): drain vias = vias inside the drain net
    v_d = v2 & net
    return dict(layout=label, x_c_um=xc * G.DBU, y_c1_um=yc1 * G.DBU,
                c2_intervals_um=[[a * G.DBU, b * G.DBU] for a, b in v_iv],
                c2_single_header_chord=len(v_iv) == 1 and v_iv[0][0] == D(st.y_dh),
                c2_width_um=(v_iv[0][1] - v_iv[0][0]) * G.DBU,
                c1_chord_um=[c1[0] * G.DBU, c1[1] * G.DBU], c1_width_um=(c1[1] - c1[0]) * G.DBU,
                omega_area_um2=om.area() * G.DBU ** 2, via2_in_omega=via_in_omega, via2_on_cuts=via_in_cut,
                drain_via2_total=v_d.count(), drain_via2_outside_omega=v_d.count() - via_in_omega,
                separated=via_in_omega == 0 and via_in_cut == 0)


def audit(name):
    gds = BENCH / f'{name}.gds'
    st = G.recognise(gds)
    ly = db.Layout(); ly.read(str(gds)); top = ly.top_cell()
    layers = sorted(f'{ly.get_info(i).layer}/{ly.get_info(i).datatype}' for i in ly.layer_indexes()
                    if not region(ly, top, (ly.get_info(i).layer, ly.get_info(i).datatype)).is_empty() or True)
    t1 = {k: region(ly, top, ld).count() for k, ld in ABOVE_M3.items()}
    mark = region(ly, top, DMARK)
    dpad = db.Region(G._box(*st.pads['D']))
    t2 = dict(marker_count=mark.count(), marker_inside_D_pad=(mark - dpad).is_empty() and not mark.is_empty(),
              overlap_metal1_um2=(mark & region(ly, top, M1)).area() * G.DBU ** 2,
              overlap_metal2_um2=(mark & region(ly, top, M2)).area() * G.DBU ** 2)
    v2 = db.Region(top.begin_shapes_rec(ly.find_layer(*V2)))      # unmerged: one polygon per cut
    stripes = db.Region()
    for s in st.stripes:
        stripes.insert(G._box(s.x0, s.y0, s.x1, s.y1))
    band = db.Region(G._box(0, st.y_sh - G.H_MAX_UM, st.wa, st.y_sh)) + db.Region(G._box(0, st.y_dh, st.wa, st.y_dh + G.H_MAX_UM))
    pads = db.Region(G._box(*st.pads['S'])) + db.Region(G._box(*st.pads['D']))
    last = st.stripes[-1]
    top_via = max((b for _, b in last.via_rows), default=None)
    t3 = dict(via2_cuts=v2.count(), outside_stripes=(v2 - stripes).count(), under_pads=(v2 & pads).count(),
              in_header_bands=(v2 & band).count(), last_drain_stripe_top_via_um=top_via,
              last_drain_stripe_lead_um=list(last.lead), y_c1_um=(last.lead[0] + last.lead[1]) / 2,
              c1_above_all_vias=top_via is not None and top_via < (last.lead[0] + last.lead[1]) / 2 < st.y_dh)
    widths = sorted({round(s.x1 - s.x0, 6) for s in st.stripes})
    emax = G.e_max(st)
    w_last = last.x1 - last.x0
    fam2 = G.Family(stations=4, groups=('near', 'mid', 'far'))
    fam1 = G.Family(stations=4)
    # maximal admissible union U: pads + stripes + both header bands at H_MAX over [0, WA] + every extension box the
    # generator can draw at e_max (inside the envelope). Every design of D satisfies F <= M3(d) <= U (F = fixed parts).
    U = db.Region()
    for b in [st.pads['S'], st.pads['D']] + [(s.x0, s.y0, s.x1, s.y1) for s in st.stripes]:
        U.insert(G._box(*b))
    U.insert(G._box(0, st.y_sh - G.H_MAX_UM, st.wa, st.y_sh)); U.insert(G._box(0, st.y_dh, st.wa, st.y_dh + G.H_MAX_UM))
    for s in st.stripes:
        for xa, xb in ((s.x0 - emax, s.x0), (s.x1, s.x1 + emax)):
            if xa >= -1e-9 and xb <= st.wa + 1e-9 and s.lead[1] > s.lead[0]:
                U.insert(G._box(G.snap(xa), s.lead[0], G.snap(xb), s.lead[1]))
    U.merge()
    topo = [drain_topology(region(ly, top, M3), v2, st, f'{name} source'),
            drain_topology(U, v2, st, f'{name} maximal admissible union (H_MAX headers, all extensions at e_max)')]
    for f in sorted(RES.glob('*.gds')):
        meta = json.loads(f.with_suffix('.json').read_text(encoding='utf8'))
        if Path(meta['source_gds']).name != gds.name:
            continue
        s2, cand, _ = provenance.load(f)
        l2 = db.Layout(); l2.read(str(f)); tt = l2.top_cell()
        topo.append(drain_topology(region(l2, tt, M3), db.Region(tt.begin_shapes_rec(l2.find_layer(*V2))), st, f.name))
    cap = {}
    for stage, e in (('stage1', 0.0), ('stage2', emax)):
        w1 = w_last + e
        cap[stage] = dict(w_C1_max_um=w1, w_C2_max_um=G.H_MAX_UM, both_wider_than_0p30_um=min(w_last, G.H_MIN_UM) > 0.30,
                          capacity_a=J_MA_PER_UM * 1e-3 * (w1 + G.H_MAX_UM))
    n = FINGERS[name]
    ops = {}
    for lab, i in (('I_ref', I_PER_FINGER * n), ('I_low', I_PER_FINGER * n / 8)):
        need = i * (1 - SETPOINT_REL_TOL)
        c = cap['stage2']['capacity_a']
        ops[lab] = dict(I_D_a=i, I_D_lower_bound_a=need, capacity_stage2_a=c, ratio=need / c,
                        classification='INFEASIBLE_PROVEN' if need > c else 'NOT_DECIDED_BY_BOUND')
    topo_ok = all(t['separated'] and t['c2_single_header_chord'] for t in topo)
    w_ok = all(abs(t['c1_width_um'] - w_last) < 1e-6 or (t['c1_width_um'] <= w_last + emax + 1e-6) for t in topo)
    pre_ok = all(v == 0 for v in t1.values()) and t2['marker_inside_D_pad'] and t2['overlap_metal1_um2'] == 0 \
        and t2['overlap_metal2_um2'] == 0 and t3['outside_stripes'] == 0 and t3['under_pads'] == 0 and t3['in_header_bands'] == 0 \
        and t3['c1_above_all_vias']
    proof = 'PROVEN' if (topo_ok and w_ok and pre_ok) else 'DOWNGRADED_NOT_ESTABLISHED'
    if proof != 'PROVEN':
        for o in ops.values():
            o['classification'] = 'NOT_DECIDED (drain topology not established)'
    return dict(benchmark=name, gds=str(gds.relative_to(ROOT)), gds_sha256=G.sha256(gds), layers_present=layers,
                T1_layers_above_metal3=t1, T2_drain_marker=t2, T3_via2=t3,
                dimensions=dict(wa_um=st.wa, stripe_widths_um=widths, w_last_drain_stripe_um=w_last, w_first_source_stripe_um=st.stripes[0].x1 - st.stripes[0].x0,
                                gap_um=st.gap, e_max_um=emax, y_dh_um=st.y_dh, n_stripes=len(st.stripes)),
                T4_topology=topo, T5_capacity=cap, operating_points=ops, topology_proof=proof,
                sa006_cutset_lead_width_used_um=st.stripe_w + emax,
                note_sa006=('SA-006 cutset_bound used struct.stripe_w (minimum width of all stripes but the last) for both nets; '
                            'the drain bound uses the measured width of the pad-adjacent drain stripe.'))


def main():
    out = dict(schema='peoc.sa007.drain_cutset/1', J_metal3_ma_per_um=J_MA_PER_UM, setpoint_relative_tolerance=SETPOINT_REL_TOL,
               H_MAX_um=G.H_MAX_UM, H_MIN_um=G.H_MIN_UM,
               statement=('Domain D: stations h_i in [H_MIN, H_MAX], extensions e_g in [0, e_max], per-net Metal3 area fixed, '
                          'pads/stripes/vias/other layers fixed (SA-006 declaration). If the external drain current exceeds '
                          'J (w_last + e_max + H_MAX), at least one of the two drain-side Metal3 sections C1, C2 exceeds the '
                          'published Metal3 limit for every design in D. Scope: Metal3 sections only; not a reliability statement.'),
               benchmarks={n: audit(n) for n in FINGERS})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding='utf8')
    for n, b in out['benchmarks'].items():
        print(n, b['topology_proof'], b['dimensions'], {k: (round(v['ratio'], 3), v['classification']) for k, v in b['operating_points'].items()},
              'cap', round(b['T5_capacity']['stage2']['capacity_a'] * 1e3, 4), 'mA', 'layouts', len(b['T4_topology']))


if __name__ == '__main__':
    main()
