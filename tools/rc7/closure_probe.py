"""Distribution closure probe for the five rc7 workflows (run with clean CPython inside an extracted release package).

Geometry and data only: no electrical solve, no ledger write. Each probe reads the pinned files its workflow needs at run
time and fails closed if one is missing or changed. Prints one JSON record.

    python tools/rc7/closure_probe.py <extracted package root> <scratch dir>
"""
import json
import sys
import traceback
from pathlib import Path

PKG, WORK = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
sys.path[:0] = [str(PKG), str(PKG / 'src')]
out = dict(schema='peoc.rc7_closure_probe/1', probes={})


def probe(name, fn):
    try:
        out['probes'][name] = dict(PASS=True, value=fn())
    except Exception as exc:
        out['probes'][name] = dict(PASS=False, error=f'{type(exc).__name__}: {exc}', trace=traceback.format_exc()[-1500:])


def package():
    import klayout_power_switch_extractor as k
    return dict(version=k.__version__, from_package=Path(k.__file__).resolve().is_relative_to(PKG))


def manual_probes():
    from klayout_power_switch_extractor.profiles import canonical   # noqa: F401  (canonical SG13G2 profile loads)
    from klayout_power_switch_extractor.resistance import probe_extraction   # noqa: F401
    p = PKG / 'klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json'
    return dict(canonical_profile=p.is_file(), runtime_manifest=(PKG / 'runtime/psp_ngspice_runtime_manifest.json').is_file())


def metal3_optimisation():
    from klayout_power_switch_extractor.optimisation import provenance, geometry as G
    s = G.recognise(PKG / 'Examples/sa005_benchmarks/PS_NG50.gds')
    s2, cand, _ = provenance.load(PKG / 'Examples/sa006_results/PS_NG50_R1.gds')       # library example + sidecar
    return dict(source=s.gds_sha256[:12], library_example=cand is not None and cand.status == 'GENERATED')


def explorer():
    from klayout_power_switch_extractor.explorer import assembly, service, engine   # noqa: F401  (backend; Qt panel needs KLayout)
    return dict(code_digest=assembly.code_digest()[:12], panel_file=(PKG / 'klayout_power_switch_extractor/ui/explorer_panel.py').is_file())


def codesign():
    from klayout_power_switch_extractor.codesign import contract, family, verification
    family.verify_sources()
    orgs = family.enumerate_organisations()
    res = contract.organisation_resources()
    reg = verification.registry()
    base, h, ok = verification.baseline_path('A')
    if not ok:
        raise RuntimeError(f'pinned baseline A missing or changed: {base}')
    return dict(organisations=len(orgs), resources=len(res), drc_lvs_records=len(reg), baseline=Path(base).name,
                budgets=bool(contract.budgets()))


def mlcodesign():
    from klayout_power_switch_extractor.mlcodesign import references as REF, payloads, verification, recipes  # noqa: F401
    from klayout_power_switch_extractor.multilayer import proposals   # noqa: F401  (reads the PCell rule values)
    r = {}
    for org in ('O50_B', 'O25_taper'):
        ident = REF.identity(org)
        REF.evaluation_objects(org, WORK / org)        # regenerates the reference; fails closed if not byte-identical
        r[org] = dict(reference=REF.reference_gds(org).name, recorded=bool(REF.recorded_point(org)), identity=bool(ident))
    r['frozen_manifest'] = bool(REF.frozen_manifest())
    r['archived_rows'] = len(payloads.archived())
    r['drc_lvs_records'] = len(verification.registry())
    return r


for n, f in (('package', package), ('manual_probes', manual_probes), ('metal3_optimisation', metal3_optimisation),
             ('resistance_explorer', explorer), ('device_metal3_codesign', codesign), ('multilayer_via_codesign', mlcodesign)):
    probe(n, f)
out['PASS'] = all(p['PASS'] for p in out['probes'].values())
print(json.dumps(out, indent=1, default=str))
