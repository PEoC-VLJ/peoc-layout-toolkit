"""SA-009-C1 (C1.3, C1.4) headless parts: the overlay validity contract fails closed on geometry, and the help text does
not present SG13G2 EM conditions as universal. The dialog-side checks (fresh verify before every export, atomic settings
loading, EM text per profile) are exercised in tools/sa009_c1/gui_session_c1.py."""
from klayout_power_switch_extractor.resistance import field_display as fd
from klayout_power_switch_extractor.resistance import presentation as pres


def test_overlay_is_stale_when_geometry_changed_or_unverifiable():
    ov = fd.OverlayState('f1', 'sha', 'key', 'sheet_current')
    assert ov.check(field_id='f1', gds_sha256='sha', inputs_key='key')[0] == 'VALID'
    st, why = ov.check(field_id='f1', gds_sha256='sha', inputs_key='key', geometry_changed=True)
    assert st == 'STALE' and any('geometry changed or could not be verified' in w for w in why)


def test_scope_text_names_sg13g2_specific_parts_and_other_profiles_not_available():
    t = pres.SCOPE_TEXT
    assert 'MOSFET (IHP SG13G2 only)' in t and 'Optimisation (IHP SG13G2 only)' in t
    assert 'other profiles: NOT_AVAILABLE' in t and 'SELECTED technology profile' in t
    assert 'IHP SG13G2 Process Specification Rev. 1.2 values' not in t          # no longer presented as universal


def test_c1_reference_evidence_meets_the_criteria_and_reproduces_the_original():
    """C1.5: corrected-label rerun of the GF180 references (docs/SA-009/corrections_c1/gf180_references_c1.json)."""
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    new = json.loads((root / 'docs/SA-009/corrections_c1/gf180_references_c1.json').read_text(encoding='utf8'))['cases']
    old = json.loads((root / 'docs/SA-009/evidence/gf180_references.json').read_text(encoding='utf8'))['cases']
    for k, c in new.items():
        if 'fem_levels' not in c:
            assert c['status'] == 'OPEN' and not c['has_resistance']; continue
        assert abs(c['fem_finest_rel_error']) <= 5e-3 and c['max_kcl'] <= 1e-6 and c['current_direction_ok']
        if k in old:                                   # rerun is bit-identical to the archived values
            assert [x['R_ohm'] for x in c['fem_levels']] == [x['R_ohm'] for x in old[k]['fem_levels']]
            assert [x['R_ohm'] for x in c['fvm_levels']] == [x['R_ohm'] for x in old[k]['fvm_levels']]
        if 'per_cut' in c:
            assert c['per_cut_signs_agree'] and c['per_cut_max_abs_diff_rel_to_I'] <= 1e-3
            lv = c['fvm_levels'][-1]
            assert all(abs(i_i - i_v * 1e-3 / lv['I_A_at_1V_a']) <= 1e-15 for i_i, i_v in zip(lv['cut_currents_at_I_a'], lv['cut_currents_at_1V_a']))
    a = new['6_asymmetric_three_cuts']['per_cut']
    cur = [x['fem_current_a'] for x in a]
    assert (max(cur) - min(cur)) / max(cur) > 0.1 and abs(sum(cur) - 1e-3) <= 1e-12     # clearly unequal, conserved
