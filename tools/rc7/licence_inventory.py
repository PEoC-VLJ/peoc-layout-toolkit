"""rc7 dependency and licence inventory (decision RC7_integrated_release_preparation, s.4).

Reads the built release manifest (validation/rc7/release/release-manifest.json) and the committed tree. Verifies the
vendored components against their pinned manifests, counts licence headers, classifies every packaged GDS, and writes
docs/release/rc7/licence_inventory.json. Exit 1 on a failed check.

    C:\\Python313\\python.exe tools/rc7/licence_inventory.py
"""
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / 'validation' / 'rc7' / 'release' / 'release-manifest.json'
OUT = ROOT / 'docs' / 'release' / 'rc7' / 'licence_inventory.json'
GPL = re.compile(rb'GNU General Public License|GPL-3\.0|GPLv3', re.I)
APACHE = re.compile(rb'Apache License|Apache-2\.0', re.I)
MIT = re.compile(rb'Permission is hereby granted, free of charge|\bMIT\b')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    man = json.loads(MAN.read_text(encoding='utf8'))
    files = man['files']
    checks = {}
    py = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf8'))['project']
    req = {f: [l.strip() for l in (ROOT / 'requirements' / f).read_text().splitlines() if l.strip() and not l.startswith('#')]
           for f in ('requirements-validation.txt', 'requirements-benchmarks.txt')}
    runtime = json.loads((ROOT / 'runtime/psp_ngspice_runtime_manifest.json').read_text(encoding='utf8'))
    # vendored components: hash verification against the pinned manifests
    vend = {}
    for comp, mf in (('third_party/ihp_sg13g2', 'manifest.json'), ('third_party/ihp_sg13g2_drc', 'manifest.json')):
        m = json.loads((ROOT / comp / mf).read_text(encoding='utf8'))
        bad = [n for n, r in m['files'].items() if sha(ROOT / comp / n) != r['sha256']]
        vend[comp] = dict(commit=m['commit'], files_pinned=len(m['files']), hash_mismatches=bad,
                          packaged=len([f for f in files if f.startswith(comp + '/')]), licence_file_packaged=f'{comp}/LICENSE' in files)
    pyc = 'third_party/ihp_sg13g2_pycell'
    src = json.loads((ROOT / pyc / 'SOURCES.json').read_text(encoding='utf8'))
    bad = [n for n, h in src['files_sha256'].items() if sha(ROOT / pyc / n) != h]
    tracked = [f for f in subprocess.run(['git', 'ls-files', pyc], cwd=ROOT, capture_output=True, text=True).stdout.split()]
    gpl_files = sorted(f for f in tracked if GPL.search((ROOT / f).read_bytes()) and not f.endswith('SOURCES.json'))
    vend[pyc] = dict(licence=src['license'], license_by_component=src['license_by_component'], files_pinned=len(src['files_sha256']),
                     hash_mismatches=bad, tracked=len(tracked), packaged=len([f for f in files if f.startswith(pyc + '/')]),
                     files_with_gpl_text=len(gpl_files), gpl_licence_file_packaged=f'{pyc}/libs.tech/klayout/python/pycell4klayout-api/LICENSE' in files,
                     mit_licence_file_packaged=f'{pyc}/libs.tech/klayout/python/pypreprocessor/LICENSE' in files)
    gf = 'third_party/gf180mcu_docs_excerpt'
    g = json.loads((ROOT / gf / 'SOURCES.json').read_text(encoding='utf8'))
    vend[gf] = dict(licence=g.get('license'), commit=g.get('commit'), packaged=len([f for f in files if f.startswith(gf + '/')]),
                    licence_file_packaged=f'{gf}/LICENSE' in files)
    psp = 'third_party/ihp_sg13g2/verilog-a/psp103'
    vend[psp] = dict(licence='Si2 CMC in-code licence (PSP 103.8.2 / JUNCAP 200.6.2); notice reproduced in THIRD_PARTY_NOTICES.md s.2',
                     packaged=len([f for f in files if f.startswith(psp + '/')]),
                     release_notes_packaged=f'{psp}/releasenotesPSP103.8.2.txt' in files)
    checks['vendored_hashes_verified'] = not any(v.get('hash_mismatches') for v in vend.values())
    checks['vendored_complete_in_package'] = all(v['packaged'] == v.get('tracked', v['packaged']) for v in vend.values()) and \
        vend[pyc]['packaged'] == vend[pyc]['tracked']
    checks['licence_files_packaged'] = all(v.get(k, True) for v in vend.values()
                                           for k in ('licence_file_packaged', 'gpl_licence_file_packaged', 'mit_licence_file_packaged'))
    checks['notices_packaged'] = all(f in files for f in ('LICENSE', 'NOTICE', 'third_party/THIRD_PARTY_NOTICES.md'))
    notices = (ROOT / 'third_party/THIRD_PARTY_NOTICES.md').read_text(encoding='utf8')
    users = ['tools/sa003/klayout_make_nmos.py', 'tools/sa005/klayout_make_array.py', 'tools/sa012/klayout_make_org.py',
             'tools/sa012/klayout_audit_pcell.py']
    checks['notices_name_actual_pcell_users'] = all(u in notices for u in users)
    actual = sorted(f for f in subprocess.run(['git', 'grep', '-l', '-E', r'^[[:space:]]*(import|from)[[:space:]]+(sg13g2_pycell_lib|cni)([.[:space:]]|$)',
                                               '--', '*.py'], cwd=ROOT, capture_output=True, text=True).stdout.split() if not f.startswith('third_party/'))
    checks['no_unlisted_pcell_users'] = set(actual) <= set(users)
    checks['not_presented_as_exclusively_apache'] = 'not exclusively Apache-2.0' in notices
    # GDS classification
    gds = sorted(f for f in files if f.lower().endswith('.gds'))
    cls = {}
    for f in gds:
        if f.startswith('third_party/ihp_sg13g2_drc/'):
            c = 'IHP DRC test layouts (Apache-2.0, vendored unmodified)'
        elif f.startswith(('Examples/', 'docs/')):
            c = 'generated by this project (project licence; IHP PCell output where applicable)'
        else:
            c = 'other'
        cls.setdefault(c, []).append(f)
    excluded_gds = sorted(f for f in man['excluded']['unconfirmed_rights'])
    checks['unconfirmed_layouts_absent'] = not [f for f in excluded_gds if f in files]
    checks['no_unclassified_gds'] = 'other' not in cls
    inv = dict(
        schema='peoc.rc7_licence_inventory/1', release_manifest=dict(source_commit=man['source_commit'], version=man['version']),
        runtime_dependencies=dict(python=py['requires-python'], packages=py['dependencies'],
                                  klayout='KLayout 0.30.x application (GPL-2.0-or-later; not redistributed)',
                                  mos_runtime=dict(manifest='runtime/psp_ngspice_runtime_manifest.json',
                                                   note='ngspice, OpenVAF and the compiled PSP .osdi are built or copied locally per docs/runtime/BOOTSTRAP.md; not redistributed',
                                                   keys=sorted(runtime)[:12])),
        developer_dependencies=dict(requirements=req, optional_test=py.get('optional-dependencies', {})),
        layout_generation_dependencies=dict(
            pcell_runtime='tools/sa003/pcell_runtime.py (separate KLayout process)', users=users, actual_importers=actual,
            components=['third_party/ihp_sg13g2_pycell (sg13g2_pycell_lib Apache-2.0 + 11 GPL-3.0 callbacks, pycell4klayout-api GPL-3.0, pypreprocessor MIT)'],
            plugin_runtime_reads=['third_party/ihp_sg13g2_pycell/libs.tech/klayout/python/sg13g2_pycell_lib/sg13g2_tech_mod.json (Apache-2.0)']),
        vendored=vend,
        source_distribution_obligations=[
            'GPL-3.0 components (pycell4klayout-api, 11 callbacks): shipped unmodified as source with the GPL-3.0 LICENSE; '
            'the source ZIP itself satisfies the source-availability obligation for these files.',
            'Apache-2.0 components: LICENSE files, NOTICE and per-file headers kept; no modification.',
            'MIT (pypreprocessor): LICENSE kept.',
            'PSP/JUNCAP: copyright notice, disclaimer and conditions reproduced verbatim (THIRD_PARTY_NOTICES.md s.2); acknowledgement in NOTICE.',
            'Project code: Apache-2.0 (LICENSE, NOTICE, CITATION.cff).'],
        gds_redistribution=dict(packaged_by_class={k: len(v) for k, v in cls.items()},
                                excluded_unconfirmed_rights=man['excluded']['unconfirmed_rights'],
                                derived_layouts_note='Layouts generated by this project from the IHP Open PDK PCells are generator output under the project licence; the PCell code keeps its own licence.'),
        open_items=dict(
            private_machine_information_in_runtime_files=sorted(man['open_items']['private_machine_information_retained_runtime']),
            note='Runtime provenance sidecars carry a stale absolute path with the local account name; changing historical records needs an assessor decision.'),
        checks=checks, PASS=all(checks.values()))
    OUT.write_text(json.dumps(inv, indent=1) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(dict(checks=checks, PASS=inv['PASS'], gds=inv['gds_redistribution']['packaged_by_class'],
                          gpl_files=vend[pyc]['files_with_gpl_text']), indent=1))
    return 0 if inv['PASS'] else 1


if __name__ == '__main__':
    sys.exit(main())
