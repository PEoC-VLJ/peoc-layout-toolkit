"""SA-007 WP1: drain-side cut-set proof on the actual benchmark geometry (tools/sa007/drain_cutset.py)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('drain_cutset', ROOT / 'tools/sa007/drain_cutset.py')
dc = importlib.util.module_from_spec(spec); spec.loader.exec_module(dc)


@pytest.mark.parametrize('name,cap_ma', [('PS_NG50', 26.78), ('PS_NG200', 26.78), ('PS_NG1000', 26.87)])
def test_drain_cutset_proof_per_benchmark(name, cap_ma):
    b = dc.audit(name)
    assert b['topology_proof'] == 'PROVEN'
    assert b['T5_capacity']['stage2']['capacity_a'] * 1e3 == pytest.approx(cap_ma, abs=1e-9)
    assert all(t['separated'] and t['c2_single_header_chord'] for t in b['T4_topology'])
    assert b['operating_points']['I_ref']['classification'] == 'INFEASIBLE_PROVEN'


def test_cut_detects_a_bridge():
    """A Metal3 bridge from a source column into the drain header (a path around C2) must break the separation."""
    import klayout.db as db
    from klayout_power_switch_extractor.optimisation import geometry as G
    st = G.recognise(ROOT / 'Examples/sa005_benchmarks/PS_NG50.gds')
    ly = db.Layout(); ly.read(st.gds); top = ly.top_cell()
    m3 = dc.region(ly, top, dc.M3)
    v2 = db.Region(top.begin_shapes_rec(ly.find_layer(*dc.V2)))
    s = st.stripes[-3]                          # drain stripe left of the first source column: has Via2 cuts
    bridge = G._box(s.x0, st.y_dh - 0.5, st.wa - (st.stripes[-1].x1 - st.stripes[-1].x0), st.y_dh)   # touches the header right of x_c
    t = dc.drain_topology((m3 + db.Region(bridge)).merged(), v2, st, 'bridged')
    assert not t['separated'] or not t['c2_single_header_chord']
