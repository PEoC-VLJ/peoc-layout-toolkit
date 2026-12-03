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
