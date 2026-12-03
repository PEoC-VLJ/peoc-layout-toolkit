"""SA-009-C1: reproduce the assessor's headless findings and record the outcome (run before and after the corrections).

Usage: python tools/sa009_c1/reproduce_findings.py <label>   ->  docs/SA-009/corrections_c1/findings_<label>.json
GUI-side findings (silent SG13G2 fallback, exports without a fresh check, config application, EM text in the details)
are reproduced in the GUI session (tools/sa009_c1/gui_session_c1.py)."""
import copy
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import klayout.db as db  # noqa: E402
from klayout_power_switch_extractor.profiles.technology import validate, load_profile, ProfileError  # noqa: E402
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec  # noqa: E402

OUT = ROOT / 'docs/SA-009/corrections_c1'; OUT.mkdir(parents=True, exist_ok=True)
SYN = json.loads((ROOT / 'Examples/sa009/synthetic_two_metal_profile.json').read_text(encoding='utf8'))


def outcome(fn):
    try:
        r = fn()
        return dict(outcome='returned', value=r)
    except ProfileError as exc:
        return dict(outcome='ProfileError (refused)', errors=exc.errors[:6])
    except Exception as exc:
        return dict(outcome=f'UNHANDLED {type(exc).__name__}', message=str(exc)[:200], trace=traceback.format_exc()[-300:])


def mutate(path, value):
    raw = copy.deepcopy(SYN); node = raw
    keys = path.split('.')
    for k in keys[:-1]:
        node = node[int(k)] if k.isdigit() else node[k]
    node[int(keys[-1]) if keys[-1].isdigit() else keys[-1]] = value
    return raw


def v(raw):
    errs, warns = validate(raw)
    return dict(errors=errs[:6], n_errors=len(errs))


def main(label):
    res = {}
    # C1.1 aliases
    res['C1.1_leading_zero_alias_conductor'] = outcome(lambda: v(mutate('conductors.1.gds', '0' + SYN['conductors'][0]['gds'])))
    res['C1.1_whitespace_alias'] = outcome(lambda: v(mutate('conductors.1.gds', ' 211/0')))
    res['C1.1_alias_cut_vs_conductor'] = outcome(lambda: v(mutate('cuts.0.gds', '0211/00')))
    res['C1.1_alias_recorded_vs_conductor'] = outcome(lambda: v(mutate('recorded_only', {'contacts': {'C': '211/000'}})))
    # C1.1 engine: marker alias of a process layer
    ly = db.Layout(); ly.dbu = 0.001; top = ly.create_cell('TOP')
    top.shapes(ly.layer(211, 0)).insert(db.DBox(0, 0, 10, 1))
    top.shapes(ly.layer(9001, 0)).insert(db.DBox(9, 0, 10, 1))              # valid B marker; only A uses an alias
    st = load_profile(copy.deepcopy(SYN))
    r = extract_probe_resistance(ly, st, ProbeSpec('0211/0', 'LowerMetal'), ProbeSpec('9001/0', 'LowerMetal'), cell_name='TOP', mesh_size_um=0.5)
    res['C1.1_engine_marker_alias_of_process_layer'] = dict(status=r['status'], diagnostics=[str(x)[:160] for x in r['diagnostics']])
    # C1.2 malformed types
    for name, path, val in [('unit_list', 'conductors.0.sheet_resistance.unit', []), ('cut_lower_list', 'cuts.0.lower', []),
                            ('conductor_name_list', 'conductors.0.name', []), ('recorded_contacts_list', 'recorded_only', {'contacts': ['33/0']}),
                            ('level_float', 'conductors.0.level', 1.5), ('level_bool', 'conductors.0.level', True),
                            ('nominal_bool', 'conductors.0.sheet_resistance.nominal', True), ('nominal_huge', 'conductors.0.sheet_resistance.nominal', 1e308),
                            ('gds_int', 'conductors.0.gds', 211), ('cuts_dict', 'cuts', {'a': 1}), ('thickness_list', 'conductors.0.thickness', [1]),
                            ('source_list', 'source', ['x']), ('refcond_list', 'reference_conditions', [27])]:
        res[f'C1.2_{name}'] = outcome(lambda p=path, x=val: v(mutate(p, x)))
        res[f'C1.2_{name}_load'] = outcome(lambda p=path, x=val: (load_profile(mutate(p, x)).profile_id))
    # C1.2 thickness vs elevation contradiction
    res['C1.2_thickness_vs_elevation'] = outcome(lambda: v(mutate('conductors.0.elevation', {'unit': 'um', 'bottom': 0.0, 'top': 100.0})))
    # C1.2 non-finite JSON tokens in a file
    p = OUT / f'_tmp_nan_{label}.json'
    p.write_text(json.dumps(SYN).replace('"nominal": 0.08', '"nominal": NaN'), encoding='utf8')
    from klayout_power_switch_extractor.profiles.technology import read_profile
    res['C1.2_nan_token_in_file'] = outcome(lambda: (read_profile(p)[0]['conductors'][0]['sheet_resistance']['nominal'].__repr__()))
    p.unlink()
    (OUT / f'findings_{label}.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf8')
    for k, x in res.items():
        print(k, '->', x.get('outcome') or x.get('status'), (x.get('value') or {}).get('n_errors', '') if isinstance(x.get('value'), dict) else '')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'before')
