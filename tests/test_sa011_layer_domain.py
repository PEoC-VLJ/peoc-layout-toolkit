"""SA-011 final passive acceptance s.4: the candidate-search layer filter must not change the electrical domain.
Two Metal1 candidates with a parallel Metal2 path through Via1 (synthetic, tmp_path; no ledger)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'sa011'))
import closeout_layer_domain as cl  # noqa: E402
from klayout_power_switch_extractor.profiles.registry import make_stack  # noqa: E402


def test_layer_filter_does_not_restrict_electrical_domain(tmp_path):
    st = make_stack('sg13g2:target')
    full = cl.write_fixture(tmp_path / 'full.gds', True)
    m1o = cl.write_fixture(tmp_path / 'm1.gds', False)
    a = cl.solve(full, ['Metal1'], st)
    b = cl.solve(full, ['Metal1', 'Metal2'], st)
    c = cl.solve(m1o, ['Metal1'], st)
    assert a['origins'] == ['USER', 'USER'] and a['candidates'] == b['candidates']
    assert a['operator_identity'] == b['operator_identity'] and a['R'] == b['R']
    assert a['vias'] == 12 and any('10/0' in k for k in a['meshed'])          # Metal2 and the vias are in the domain
    assert a['R'] < 0.9 * c['R']                                              # the parallel path lowers R
    assert abs(c['R'] - 0.11 * 19.0) / (0.11 * 19.0) < 0.05                  # Metal1-only strip ~ Rs * L / W
