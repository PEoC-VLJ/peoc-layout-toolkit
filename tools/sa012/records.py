"""SA-012 baseline and preregistration records (decision s.2, s.4, s.6, s.9).

    python tools/sa012/records.py  -> docs/SA-012/baseline.json, docs/SA-012/checkpoint1/preregistration.json

The preregistration is written BEFORE any WP3 (init/search/fine) attempt; its digest is recorded in the ledger file's
companion and in CHECKPOINT1.md. It never reads electrical results."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / 'tools/sa012'))
from ledger import CAPS  # noqa: E402

BASE_REV = '7c17b74'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree_digest(d, pattern='**/*'):
    h = hashlib.sha256()
    n = 0
    for p in sorted(Path(d).glob(pattern)):
        if p.is_file() and '__pycache__' not in p.parts:
            h.update(str(p.relative_to(d)).replace('\\', '/').encode() + b'\0' + sha(p).encode() + b'\n')
            n += 1
    return dict(sha256=h.hexdigest(), files=n, rule='sha256 over sorted "relpath\\0sha256(file)\\n" lines')


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def baseline():
    rt = json.loads((ROOT / 'runtime/psp_ngspice_runtime_manifest.json').read_text())
    ver = subprocess.run([sys.executable, str(ROOT / 'tools/runtime/verify_psp_runtime.py')], cwd=ROOT, capture_output=True, text=True)
    return dict(
        schema='peoc.sa012.baseline/1',
        baseline_revision=git('rev-parse', BASE_REV), baseline_branch='develop',
        branch='sa012-joint-device-metallisation',
        pdk=dict(path='IHP-Open-PDK-main', pinned_commit='5e6d592',
                 pcell_tech_json=sha(ROOT / 'third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech.json')),
        pcell_tree=tree_digest(ROOT / 'third_party/ihp_sg13g2_pycell'),
        canonical_profile=dict(path='klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json',
                               sha256=sha(ROOT / 'klayout_power_switch_extractor/profiles/canonical/ihp_sg13g2_spec_rev1p2.json')),
        psp_runtime=dict(manifest='runtime/psp_ngspice_runtime_manifest.json', manifest_sha256=sha(ROOT / 'runtime/psp_ngspice_runtime_manifest.json'),
                         pinned={k: v.get('sha256') for k, v in rt['backend_json'].items() if isinstance(v, dict)},
                         verify_exit_code=ver.returncode, verify_status=(ver.stdout.strip().splitlines() or [''])[-1][:400]),
        historical_sources={p: sha(ROOT / 'Examples/sa005_benchmarks' / f'{p}.gds') for p in ('PS_NG50', 'PS_NG10')},
        sa010_archive=dict(path='docs/SA-010/pilot/PS_NG50/pilot_PS_NG50.json', sha256=sha(ROOT / 'docs/SA-010/pilot/PS_NG50/pilot_PS_NG50.json')),
        source_files={str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in sorted(
            list((ROOT / 'klayout_power_switch_extractor/optimisation').glob('*.py'))
            + [ROOT / 'klayout_power_switch_extractor/resistance/mos_extraction.py', ROOT / 'klayout_power_switch_extractor/resistance/mos_coupled.py',
               ROOT / 'tools/sa005/klayout_make_array.py'])})


def preregistration():
    pre = json.loads((ROOT / 'docs/SA-012/checkpoint2/prechecks.json').read_text(encoding='utf8'))
    gen = json.loads((ROOT / 'Examples/sa012/generation.json').read_text(encoding='utf8'))
    a = pre['anchors']['PS_NG50']
    return dict(
        schema='peoc.sa012.preregistration/1',
        written_before='any WP3 attempt (init/search/fine/emfine/seg); only smoke (NG10) and capacity bounds had run',
        anchor=dict(layout='Examples/sa005_benchmarks/PS_NG50.gds', sha256=a['sha256'], role='historical external incumbent, never regenerated '
                    'for evaluation (the generator reproduces it byte-identically: Examples/sa012/generation.json)'),
        envelope=dict(bbox_um=a['bbox_um'], wa_um=a['recognised']['wa_um'], rule='every organisation bbox inside the anchor bbox; '
                      'pads, markers, labels, Metal3 headers and comb x-geometry identical (XOR empty)'),
        reference_planes=dict(metal3_pads_um=a['recognised']['pads'], markers='9000..9003/0 identical', g_b_pads='Metal2, identical'),
        grid_um=0.005,
        electrical_size=dict(W_tot_um=250.0, L_um=0.13, model='sg13_lv_nmos (official PCell nmos, unmodified PSP)', rows=1, equal_width=True),
        organisations={k: dict(status=v['status'], params=v.get('params'), reason=v.get('reason')) for k, v in gen['organisations'].items()},
        candidate_set_note='25x10 and 50x5 admissible; 100x2.5 and 125x2 EXCLUDED before any electrical result (single row, fixed pads/feed: '
                           'the minimum array length exceeds WA). Two admissible organisations < 3: claims restricted (decision s.3).',
        metal3_targets_um2=dict(O50=a['recognised']['metal3_area_by_net_um2'],
                                O25=pre['organisations']['SA12_NG50_O25x10']['summary']['recognised']['metal3_area_by_net_um2'],
                                O25V2CAP=pre['organisations']['SA12_NG50_O25x10_V2CAP']['summary']['recognised']['metal3_area_by_net_um2'],
                                rule='within an organisation uniform/taper/optimised keep per-net Metal3 area (optimisation.sa010_methods.CommonSpace); '
                                     'between organisations total Metal3 equal, per-net differs by +/-34.25 um^2 (stripes follow the device height) - disclosed'),
        lower_layer_resources=dict(rule='non-Metal3 geometry invariant within an organisation; between organisations Metal1/Metal2/Via1/Via2/Cont are '
                                        'recipe-determined (intrinsic to the device height) and reported; V2CAP variant caps Via2 to the anchor count '
                                        '(resource-matched sensitivity). Strict equal-all-metal is not representable (Metal2 bus tied to device height).',
                                   deltas_vs_anchor={k: v.get('delta_vs_anchor') for k, v in pre['organisations'].items()}),
        routing_recipe='tools/sa012/klayout_make_org.py (= tools/sa005/klayout_make_array.py PS_NG recipe; unit cells spread over WA; Via2 rows optional cap)',
        search_space='SA-010 FAMILY20 Metal3 stripe profile family (optimisation.sa010_methods), unchanged',
        operating_points=dict(primary=dict(I_D_a=0.030, V_GS_v=1.2, V_BS_v=0.0, T_C=27, corner='mos_tt', mode='matched current, full FEM-PSP'),
                              em_low=dict(I_D_a=0.00375, note='actual nonlinear solve at the low current; never rescaled')),
        numerics=dict(h_coarse_um=0.15, h_fine_um=0.075, segmentation_default='one width segment per Contact row',
                      segmentation_checks_um_per_segment=[1.0, 2.5], repeat_tolerance_rel=1e-5,
                      improvement_rule='favourable at fine mesh AND |paired fine difference| > paired coarse-fine sensitivity indicator',
                      tolerances='accepted solver tolerances unchanged'),
        attempt_plan=dict(smoke=['PS_NG10', 'SA12_NG10_O5x10'],
                          init=['A_O50_uniform', 'A_O50_uniform_repeat (independent workdir)', 'B_O50_hist_methodC_best', 'B_O50_hist_methodB_best',
                                'O50_analytic_taper', 'C_O25_uniform', 'D_O25_analytic_taper', 'C_O25V2CAP_uniform'],
                          search=dict(method='SA-010 Method B, unchanged', organisation='O25', start='better of C/D seeds at coarse 30 mA', budget=20,
                                      fairness='= historical SA-010 per-method budget that produced the O50 incumbents'),
                          fine='<= 8 distinct geometries in priority order A, B, E, C, D, O50 taper, C(V2CAP), B(methodB)',
                          emfine=['A', 'B', 'E', 'C'], segmentation='B and the best O25 at 1.0 and 2.5 um per segment, h 0.15'),
        ablation=dict(A='O50 uniform (historical layout)', B='O50 historical Metal3 incumbent (SA-010 Method C best geometry, reused, not re-run)',
                      C='O25 uniform Metal3', D='O25 analytic taper', E='O25 Method B optimised'),
        budgets=CAPS, ceilings=dict(total_wall_h=6, attempt_wall_min=30, memory_gb=24, workers=1),
        claims_scope='resistance-only and EM-aware rankings separate; no reliability, fabrication, silicon, efficiency or dynamic claims')


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    return sha(path)


if __name__ == '__main__':
    b = write(ROOT / 'docs/SA-012/baseline.json', baseline())
    p = write(ROOT / 'docs/SA-012/checkpoint1/preregistration.json', preregistration())
    print('baseline', b, '\npreregistration', p)
