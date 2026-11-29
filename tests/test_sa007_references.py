"""SA-007 Tests C/D: independent reference implementations (tools/sa007/fv_reference.py, coupled_reference.py)."""
import importlib.util
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/sa007'))
from fv_reference import FVProblem, richardson  # noqa: E402
from sa002_fixtures import write_gds, sg13g2, M1, PA, PB  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402


def test_fv_rectangle_exact_and_conservative():
    p = FVProblem({'M1': ([(0, 0, 10, 2)], 0.11)}, {'A': ('M1', (0, 0, 0.5, 2)), 'B': ('M1', (9.5, 0, 10, 2))}, [], 0.1)
    assert p.R == pytest.approx(0.11 * 9 / 2, rel=1e-12)
    assert p.kcl_rel < 1e-10
    assert p.flux_x('M1', 5.0, 0, 2)[0] == pytest.approx(p.I, rel=1e-12)


def test_fv_series_via_network_exact():
    """Full-width via between two strips: FV equals the analytic series network (same model definition as the FEM)."""
    p = FVProblem({'M1': ([(0, 0, 10, 2)], 1.0), 'M2': ([(9, 0, 25, 2)], 0.5)}, {'A': ('M1', (0, 0, 0.5, 2)), 'B': ('M2', (24.5, 0, 25, 2))},
                  [('M1', 'M2', (9, 0, 10, 2), 10.0)], 0.25)
    assert p.R == pytest.approx(1.0 * 8.5 / 2 + 10.0 + 0.5 * 14.5 / 2, rel=1e-10)


def test_richardson_recovers_known_order():
    vals = [1.0 + 0.3 * h ** 1.5 for h in (0.4, 0.2, 0.1)]
    ext, p, _ = richardson(vals)
    assert p == pytest.approx(1.5, rel=1e-9) and ext == pytest.approx(1.0, abs=1e-12)


def test_fem_vs_fv_constriction_and_partial_chord_estimator(tmp_path):
    A, B = (0, 0.5, 0.5, 1.5), (9.5, 2.5, 10, 3.5)
    g = write_gds(tmp_path / 'c.gds', {M1: [(0, 0, 10, 4)], PA: [A], PB: [B]})
    rs = sg13g2().conductors['Metal1'].sheet_resistance_ohm_sq
    fv = FVProblem({'M1': ([(0, 0, 10, 4)], rs)}, {'A': ('M1', A), 'B': ('M1', B)}, [], 0.025)
    r = extract_probe_resistance(str(g), sg13g2(), ProbeSpec(PA), ProbeSpec(PB), mesh_size_um=0.1, keep_fields=True, excitation={'current_a': 1e-3})
    assert abs(r['resistance']['R_eff_ohm'] / fv.R - 1) < 5e-3
    cs = r['_field'].cross_section('8/0', (3.0, 0.0), (3.0, 2.0))       # partial chord (one end inside the conductor)
    ref = fv.flux_x('M1', 3.0, 0.0, 2.0)[0] / fv.I
    assert abs(cs['I_line_a'] / 1e-3 / ref - 1) < 1e-3                  # I_line: the estimator for partial chords (F-C1)
    full = r['_field'].cross_section('8/0', (3.0, -0.1), (3.0, 4.1))     # complete cut: both estimators equal the current
    assert full['I_consistent_a'] == pytest.approx(1e-3, rel=1e-9)


def test_coupled_linear_control_matches_analytic():
    spec = importlib.util.spec_from_file_location('coupled_reference', ROOT / 'tools/sa007/coupled_reference.py')
    cr = importlib.util.module_from_spec(spec); spec.loader.exec_module(cr)
    a = cr.analytic_linear(0.1, 0.01)
    got = cr.project_solve('coupled', 0.1, devices='conductance', g_dev=0.01, tag='pytest_lin')
    c = cr.compare(a, got, 1e-9, 1e-9)
    assert c['ok'], c
    assert math.isfinite(a['R']) and a['R'] > 0
