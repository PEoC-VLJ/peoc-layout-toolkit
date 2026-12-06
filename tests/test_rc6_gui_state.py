"""rc6 GUI hardening (docs/directives/rc6_GUI_hardening_decision.md), headless parts: the layer-state helper (GUI-01),
the versioned window geometry (GUI-06) and source guards for the button wiring and the lifecycle hooks (GUI-02..05).
The KLayout-side behaviour (gates G1-G12) is exercised in tools/rc6/gui_session_rc6_gui.py."""
import ast
import json
import re
from pathlib import Path

import pytest

from klayout_power_switch_extractor.ui.layer_state import LayerState, report_text
from klayout_power_switch_extractor.ui import window_state as WS

UI = Path(__file__).resolve().parents[1] / 'klayout_power_switch_extractor' / 'ui'


def P(visible=True, dither=0, width=0, transparent=False):
    return dict(visible=visible, dither_pattern=dither, width=width, transparent=transparent)


HIDDEN = dict(visible=False, dither_pattern=0, width=0, transparent=False)


def apply_all(st, cur, desired):
    """Mimic the field panel: plan, apply to the 'view' (a dict list), note what was applied."""
    changes, skipped = st.plan_apply(cur, desired)
    d = dict(changes)
    cur = [(k, d.get(k, p) if k in d else p) for k, p in cur]
    for k, p in changes:
        st.note_applied(k, p)
    return cur, skipped


def restore(st, cur):
    changes, rep = st.plan_restore(cur)
    d = dict(changes)
    cur = [(k, d.get(k, p)) for k, p in cur]
    st.finish(rep, [k for k, _ in changes], [])
    return cur, rep


# ------------------------------------------------------------------ layer state
def test_restore_returns_the_original_properties():
    orig = [('a', P()), ('b', P(dither=3)), ('c', P(width=2))]
    st = LayerState('v', 0, orig)
    cur, skipped = apply_all(st, list(orig), {k: HIDDEN for k, _ in orig})
    assert skipped == [] and all(p == HIDDEN for _, p in cur)
    cur, rep = restore(st, cur)
    assert cur == orig and sorted(rep['restored']) == ['a', 'b', 'c'] and report_text(rep) is None


def test_reordered_inserted_and_deleted_entries():
    orig = [('a', P()), ('b', P(dither=3)), ('c', P(width=2))]
    st = LayerState('v', 0, orig)
    cur, _ = apply_all(st, list(orig), {k: HIDDEN for k, _ in orig})
    cur = [cur[2], ('new', P(dither=7)), cur[0]]           # reordered, b deleted, one entry inserted
    cur, rep = restore(st, cur)
    assert dict(cur) == {'c': P(width=2), 'new': P(dither=7), 'a': P()}     # matched by key, the new entry untouched
    assert rep['unmatched'] == ['b'] and 'no longer in the layer list' in report_text(rep)


def test_duplicate_keys_are_never_modified_and_reported():
    orig = [('a', P()), ('dup', P()), ('dup', P(dither=2))]
    st = LayerState('v', 0, orig)
    assert st.ambiguous == ['dup'] and not st.can_modify('dup')
    cur, skipped = apply_all(st, list(orig), {'a': HIDDEN, 'dup': HIDDEN})
    assert skipped == ['dup'] and cur[1:] == orig[1:]
    with pytest.raises(KeyError):
        st.note_applied('dup', HIDDEN)
    cur, rep = restore(st, cur)
    assert cur == orig and rep['ambiguous'] == ['dup'] and 'ambiguous' in report_text(rep)


def test_entry_duplicated_after_apply_is_ambiguous_at_restore():
    orig = [('a', P()), ('b', P())]
    st = LayerState('v', 0, orig)
    cur, _ = apply_all(st, list(orig), {'a': HIDDEN, 'b': HIDDEN})
    cur = cur + [('a', HIDDEN)]
    cur, rep = restore(st, cur)
    assert 'a' in rep['ambiguous'] and [p for k, p in cur if k == 'a'] == [HIDDEN, HIDDEN] and dict(cur)['b'] == P()


def test_entries_added_after_the_snapshot_are_skipped_on_apply():
    st = LayerState('v', 0, [('a', P())])
    cur, skipped = apply_all(st, [('a', P()), ('late', P())], {'a': HIDDEN, 'late': HIDDEN})
    assert skipped == ['late'] and dict(cur)['late'] == P()


def test_user_modified_entry_is_left_and_reported():
    orig = [('a', P()), ('b', P())]
    st = LayerState('v', 0, orig)
    cur, _ = apply_all(st, list(orig), {'a': HIDDEN, 'b': HIDDEN})
    cur[0] = ('a', P(dither=9))                              # the user changed it meanwhile
    cur, rep = restore(st, cur)
    assert dict(cur)['a'] == P(dither=9) and dict(cur)['b'] == P() and rep['modified'] == ['a']


def test_repeated_release_is_a_no_op_and_failures_are_reported():
    orig = [('a', P()), ('b', P())]
    st = LayerState('v', 0, orig)
    cur, _ = apply_all(st, list(orig), {'a': HIDDEN, 'b': HIDDEN})
    changes, rep = st.plan_restore(cur)
    st.finish(rep, ['a'], ['b'])
    assert rep['failed'] == ['b'] and 'could not be restored' in report_text(rep)
    assert st.spent and not st.can_modify('a')
    changes2, rep2 = st.plan_restore(cur)
    assert changes2 == [] and rep2['restored'] == []
    with pytest.raises(KeyError):
        st.note_applied('a', HIDDEN)


def test_second_apply_keeps_the_first_snapshot_as_original():
    orig = [('a', P(dither=4))]
    st = LayerState('v', 0, orig)
    cur, _ = apply_all(st, list(orig), {'a': HIDDEN})
    cur, _ = apply_all(st, cur, {'a': P(visible=True, dither=1, width=1)})   # second draw with another shown layer
    cur, rep = restore(st, cur)
    assert cur == orig


# ------------------------------------------------------------------ window geometry
SCREENS = [(0, 0, 1280, 758), (-3360, 0, 1680, 1002), (-1680, 0, 1680, 1002)]


def test_encode_place_round_trip():
    t = WS.encode(100, 50, 700, 600, False)
    assert json.loads(t)['schema'] == WS.SCHEMA
    g, why = WS.place(t, SCREENS)
    assert why is None and g == dict(x=100, y=50, width=700, height=600, maximised=False)


def test_secondary_monitor_and_maximised_flag():
    g, why = WS.place(WS.encode(-3000, 20, 900, 800, True), SCREENS)
    assert why is None and g['x'] == -3000 and g['maximised'] is True


def test_removed_monitor_uses_the_default():
    g, why = WS.place(WS.encode(-3000, 20, 900, 800, False), [(0, 0, 1280, 758)])
    assert g is None and 'not on an available screen' in why


def test_partly_visible_window_is_moved_inside_and_oversize_clamped():
    g, why = WS.place(WS.encode(1000, 700, 900, 900, False), [(0, 0, 1280, 758)])
    assert why is None and g['width'] == 900 and g['height'] == 758 and g['x'] == 380 and g['y'] == 0
    g, why = WS.place(WS.encode(1250, 10, 900, 400, False), [(0, 0, 1280, 758)])
    assert g is None                                             # only 30 px of the title bar visible: not reachable


@pytest.mark.parametrize('text', ['', None, 'not json', '[1, 2]', '{"schema": "other/1"}', 'DEEP',
                                  json.dumps(dict(schema=WS.SCHEMA, x=True, y=0, width=700, height=600, maximised=False)),
                                  json.dumps(dict(schema=WS.SCHEMA, x=10 ** 400, y=0, width=700, height=600, maximised=False)),
                                  json.dumps(dict(schema=WS.SCHEMA, x=0, y=0, width=700.5, height=600, maximised=False)),
                                  json.dumps(dict(schema=WS.SCHEMA, x=0, y=0, width=10, height=600, maximised=False)),
                                  json.dumps(dict(schema=WS.SCHEMA, x=0, y=0, width=700, height=600, maximised=1)),
                                  json.dumps(dict(schema=WS.SCHEMA, x=0, y=0, width=700, height=600))],
                         ids=lambda t: str(t)[:40])
def test_malformed_settings_fall_back_without_raising(text):
    text = '[' * 100000 if text == 'DEEP' else text
    g, why = WS.place(text, SCREENS)
    assert g is None and why


def test_no_screen_information_falls_back():
    assert WS.place(WS.encode(0, 0, 700, 600, False), [])[0] is None


def test_degenerate_geometry_is_not_stored():
    assert WS.encode(0, 0, 0, 0, False) is None and WS.encode(0, 0, 700, 600, False) is not None


# ------------------------------------------------------------------ source guards (GUI-02..05)
def _src(name):
    return (UI / name).read_text(encoding='utf8')


@pytest.mark.parametrize('name', ['probe_tool.py', 'field_panel.py', 'optimiser_panel.py'])
def test_no_native_qt_slot_is_bound_directly_to_clicked(name):
    """GUI-02: `btn.clicked = self.close` passes `checked` to the native slot (TypeError, window stays open)."""
    bad = re.findall(r'\.clicked\s*=\s*self\.(close|hide|reject|accept|done|show|deleteLater)\b', _src(name))
    assert bad == []


def test_lifecycle_hooks_are_present():
    tree = ast.parse(_src('probe_tool.py'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ProbeResistanceDialog')
    meth = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
    assert {'keyPressEvent', 'closeEvent', 'reject', 'may_draw', 'reopen', 'shutdown', 'show_help', 'save_geometry',
            'restore_geometry', 'clear_overlay', 'draw_overlay', 'fit_to_screen'} <= meth
    src = _src('probe_tool.py')
    assert 'WindowContextHelpButtonHint' not in src and 'QMessageBox(self)' not in src and '.exec_()' not in src.split('def show_help')[1].split('def ')[0]


def test_compare_completion_is_guarded():
    src = _src('optimiser_panel.py')
    body = src.split('def poll_compare_job')[1].split('\n    def ')[0]
    assert body.index('may_draw') < body.index('self.compare()')


def test_compare_fields_are_no_longer_exempt_from_freshness_checks():
    """rc6 G6 (assessment of 2026-12-06): a Compare field is checked against its own comparison context before export,
    draw and reuse; the former unconditional exemption is gone."""
    fp = _src('field_panel.py'); op = _src('optimiser_panel.py')
    guard = fp.split('def _export_guard')[1].split('\n    def ')[0]
    assert 'verify_compare' in guard and 'compare_owned' in guard
    valid = fp.split('    def _valid(self)')[1].split('\n    def ')[0]
    assert 'verify_compare' in valid
    for fn in ('def start_compare_job', 'def compute_compare'):
        assert '_compare_context(' in op.split(fn)[1].split('\n    def ')[0]
    for fn in ('def poll_compare_job', '    def compare(self)'):
        assert 'verify_compare(' in op.split(fn)[1].split('\n    def ')[0]
    assert 'profile_sha256' in op                       # the canonical profile identity (no profile_digest key there)


def test_shutdown_bounds_the_optimisation_run():
    src = _src('probe_tool.py').split('    def shutdown(self)')[1].split('\n    def ')[0]
    assert 'stop_process(' in src and 'request_cancel=o.cancel' in src
