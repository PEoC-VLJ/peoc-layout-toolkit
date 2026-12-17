"""SA-012 WP2 geometry and connectivity prechecks of the generated organisations against the historical anchor.

    python tools/sa012/prechecks.py  -> docs/SA-012/checkpoint2/prechecks.json

Per organisation (Examples/sa012/generation.json, GENERATED only) against its anchor (PS_NG50 or PS_NG10, historical):
  * optimisation.geometry.recognise() (the SA-006/SA-010 structure contract);
  * reference planes: Metal3 S/D pads, Metal2 G/B pads, probe markers 9000..9003/0 and LVS labels identical (XOR empty);
  * Metal3 headers identical (XOR empty); total and per-net Metal3 area; common envelope (bbox inside the anchor bbox);
  * electrical size from the drawn gates (GatPoly AND Activ inside the nmos PCells): stripe count, width W_f, length L,
    W_tot = sum of stripe widths;
  * resources: area per metal layer and net, Via1/Via2/Cont counts, Metal2 bus geometry;
  * connectivity (diffusion = Activ NOT GatPoly, Cont, Metal1..3, Via1/2): the four pads lie on four distinct nets, and
    each Metal1 source/drain stripe of the device reaches the S or D pad.
The historical source files are hashed before and after (unchanged)."""
import hashlib
import json
import sys
from pathlib import Path

import klayout.db as db

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.optimisation import geometry as G  # noqa: E402

L = dict(Activ=(1, 0), GatPoly=(5, 0), Cont=(6, 0), Metal1=(8, 0), Via1=(19, 0), Metal2=(10, 0), Via2=(29, 0), Metal3=(30, 0),
         M1T=(8, 25), M2T=(10, 25), M3T=(30, 25), mD=(9000, 0), mS=(9001, 0), mG=(9002, 0), mB=(9003, 0))
ANCHOR = dict(SA12_NG50_O25x10='PS_NG50', SA12_NG10_O5x10='PS_NG10', SA12_NG50_O25x10_V2CAP='PS_NG50')
OUT = ROOT / 'docs/SA-012/checkpoint2/prechecks.json'
_KEEP = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(path):
    ly = db.Layout(); ly.read(str(path)); top = ly.top_cell()
    _KEEP.append(ly)
    reg = {}
    for k, (l, d) in L.items():
        li = ly.find_layer(l, d)
        r = db.Region(top.begin_shapes_rec(li)) if li is not None else db.Region()
        if k not in ('M1T', 'M2T', 'M3T'):
            r.merge()
        reg[k] = r
    texts = {}
    for k in ('M1T', 'M2T', 'M3T'):
        li = ly.find_layer(*L[k])
        if li is not None:
            it = top.begin_shapes_rec(li)
            while not it.at_end():
                sh = it.shape()
                if sh.is_text():
                    t = sh.text.transformed(it.trans())
                    texts.setdefault(k, []).append((t.string, t.x, t.y))
                it.next()
    return ly, top, reg, {k: sorted(v) for k, v in texts.items()}


def a_um2(r):
    return r.area() * 1e-6


def connectivity(ly, top, reg):
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
    _KEEP.append(l2n)
    lay = {k: l2n.make_layer(ly.layer(*L[k]), k) for k in ('Activ', 'GatPoly', 'Cont', 'Metal1', 'Via1', 'Metal2', 'Via2', 'Metal3')}
    diff = lay['Activ'] - lay['GatPoly']
    l2n.register(diff, 'diff')
    for a, b in (('Metal1', 'Via1'), ('Via1', 'Metal2'), ('Metal2', 'Via2'), ('Via2', 'Metal3')):
        l2n.connect(lay[a]); l2n.connect(lay[a], lay[b])
    l2n.connect(lay['Metal3'])
    l2n.connect(diff); l2n.connect(lay['GatPoly']); l2n.connect(lay['Cont'])
    l2n.connect(diff, lay['Cont']); l2n.connect(lay['GatPoly'], lay['Cont']); l2n.connect(lay['Cont'], lay['Metal1'])
    l2n.extract_netlist()
    nl = l2n.netlist(); circ = nl.top_circuit()
    dbu = ly.dbu

    def net_at(layer, region):
        b = region.bbox().center()
        net = l2n.probe_net(lay[layer], db.DPoint(b.x * dbu, b.y * dbu))
        return net.expanded_name() if net else None
    pads = dict(D=net_at('Metal3', reg['mD']), S=net_at('Metal3', reg['mS']), G=net_at('Metal2', reg['mG']), B=net_at('Metal2', reg['mB']))
    # every device S/D diffusion strip (Activ NOT GatPoly inside the transistors' active) reaches S or D
    dev_act = reg['Activ'] & reg['GatPoly'].sized(2000)          # active of the nmos PCells (poly neighbourhood), not the taps
    sd = (reg['Activ'] - reg['GatPoly']) & dev_act
    reached = dict(D=0, S=0, B_tap=0, other=0)
    for p in sd.each():
        c = p.bbox().center()
        net = l2n.probe_net(diff, db.DPoint(c.x * dbu, c.y * dbu))
        nm = net.expanded_name() if net else None
        reached['D' if nm == pads['D'] else 'S' if nm == pads['S'] else 'B_tap' if nm == pads['B'] else 'other'] += 1
    gate_nets = dict(G=0, other=0)                             # every gate stripe's poly reaches the G pad
    for p in (reg['GatPoly'] & reg['Activ']).each():
        c = p.bbox().center()
        net = l2n.probe_net(lay['GatPoly'], db.DPoint(c.x * dbu, c.y * dbu))
        gate_nets['G' if net and net.expanded_name() == pads['G'] else 'other'] += 1
    return dict(pad_nets=pads, four_distinct_pad_nets=len(set(pads.values())) == 4 and None not in pads.values(),
                gates_reaching=gate_nets, all_gates_reach_G=gate_nets['other'] == 0 and gate_nets['G'] > 0,
                sd_diffusions_reaching=reached, all_sd_diffusions_reach_S_or_D=reached['other'] == 0,
                nets=sum(1 for _ in circ.each_net()) if circ else None)


def summary(path):
    ly, top, reg, texts = load(path)
    gates = reg['GatPoly'] & reg['Activ']
    gw = sorted({round(p.bbox().height() * 1e-3, 4) for p in gates.each()})
    gl = sorted({round(p.bbox().width() * 1e-3, 4) for p in gates.each()})
    gate_sum = sum(p.bbox().height() * 1e-3 for p in gates.each())
    st = G.recognise(path)
    m3 = reg['Metal3']
    s = dict(file=str(Path(path).relative_to(ROOT)).replace('\\', '/'), sha256=sha(path), bbox_um=str(top.dbbox()),
             gates=dict(stripes=gates.count(), widths_um=gw, lengths_um=gl, W_tot_um=round(gate_sum, 6),
                        note='gate = GatPoly AND Activ (includes the substrate-tap active only if poly crosses it; checked by count)'),
             recognised=dict(wa_um=st.wa, y_sh_um=st.y_sh, y_dh_um=st.y_dh, pads=st.pads, stripes=len(st.stripes), stripe_w_um=st.stripe_w,
                             gap_um=st.gap, via2=st.n_via2, metal3_area_by_net_um2=st.metal3_area_by_net, header_area_by_net_um2=st.header_area_by_net,
                             via_rows=st.rows, headers=st.headers),
             metal_area_um2={k: round(a_um2(reg[k]), 6) for k in ('Metal1', 'Metal2', 'Metal3')},
             counts=dict(Via1=reg['Via1'].count(), Via2=reg['Via2'].count(), Cont=reg['Cont'].count()),
             activ_area_um2=round(a_um2(reg['Activ']), 6), texts=texts, connectivity=connectivity(ly, top, reg))
    return s, reg, top.dbbox()


def xor_empty(a, b):
    return (a ^ b).is_empty()


def main():
    gen = json.loads((ROOT / 'Examples/sa012/generation.json').read_text(encoding='utf8'))
    hist = {p: sha(ROOT / 'Examples/sa005_benchmarks' / f'{p}.gds') for p in set(ANCHOR.values())}
    out = dict(schema='peoc.sa012.prechecks/1', anchors={}, organisations={})
    anchors = {}
    for a in sorted(set(ANCHOR.values())):
        s, reg, bb = summary(ROOT / 'Examples/sa005_benchmarks' / f'{a}.gds')
        anchors[a] = (reg, bb)
        out['anchors'][a] = s
    for name, r in gen['organisations'].items():
        if r['status'] != 'GENERATED':
            out['organisations'][name] = dict(status=r['status'], reason=r.get('reason'))
            continue
        a = ANCHOR[name]
        s, reg, bb = summary(ROOT / r['gds'])
        ar, abb = anchors[a]
        pads_m3 = db.Region()
        for b in out['anchors'][a]['recognised']['pads'].values():
            pads_m3.insert(db.Box(*[int(round(v * 1000)) for v in b]))
        chk = dict(
            recognised=True,
            markers_identical=all(xor_empty(reg[k], ar[k]) for k in ('mD', 'mS', 'mG', 'mB')),
            labels_identical=s['texts'] == out['anchors'][a]['texts'],
            metal3_pads_identical=s['recognised']['pads'] == out['anchors'][a]['recognised']['pads'],
            metal2_pads_identical=xor_empty(reg['Metal2'] & (ar['mG'].sized(1000) + ar['mB'].sized(1000)),
                                            ar['Metal2'] & (ar['mG'].sized(1000) + ar['mB'].sized(1000))),
            headers_identical=s['recognised']['headers'] == out['anchors'][a]['recognised']['headers'],
            comb_x_identical=(s['recognised']['stripes'], s['recognised']['stripe_w_um'], s['recognised']['gap_um'], s['recognised']['wa_um'])
            == (out['anchors'][a]['recognised']['stripes'], out['anchors'][a]['recognised']['stripe_w_um'], out['anchors'][a]['recognised']['gap_um'],
                out['anchors'][a]['recognised']['wa_um']),
            inside_envelope=abb.contains(bb.p1) and abb.contains(bb.p2),
            W_tot_equal=abs(s['gates']['W_tot_um'] - out['anchors'][a]['gates']['W_tot_um']) < 1e-6,
            L_equal=s['gates']['lengths_um'] == out['anchors'][a]['gates']['lengths_um'] == [0.13],
            metal3_total_equal=abs(s['metal_area_um2']['Metal3'] - out['anchors'][a]['metal_area_um2']['Metal3']) < 1e-6,
            connectivity_ok=s['connectivity']['four_distinct_pad_nets'] and s['connectivity']['all_sd_diffusions_reach_S_or_D'] and s['connectivity']['all_gates_reach_G'])
        delta = dict(metal3_by_net_um2={n: s['recognised']['metal3_area_by_net_um2'][n] - out['anchors'][a]['recognised']['metal3_area_by_net_um2'][n] for n in ('S', 'D')},
                     metal_area_um2={k: s['metal_area_um2'][k] - out['anchors'][a]['metal_area_um2'][k] for k in s['metal_area_um2']},
                     counts={k: s['counts'][k] - out['anchors'][a]['counts'][k] for k in s['counts']})
        out['organisations'][name] = dict(status='CHECKED', anchor=a, summary=s, checks=chk, all_pass=all(chk.values()), delta_vs_anchor=delta)
        print(name, 'all_pass', all(chk.values()), {k: v for k, v in chk.items() if not v}, delta, flush=True)
    for a, h in hist.items():
        assert sha(ROOT / 'Examples/sa005_benchmarks' / f'{a}.gds') == h
    out['historical_unchanged'] = True
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    for a, s in out['anchors'].items():
        print(a, s['gates'], s['connectivity'], s['counts'], s['metal_area_um2'])


if __name__ == '__main__':
    main()
