
from project_paths import source_file
from pathlib import Path
import hashlib
import json
import shutil
import zipfile
import pytest
from build_dist import build_distribution, verify_distribution
from install import install, uninstall
from klayout_power_switch_extractor.deployment import deploy, safe_path, validate_release

ROOT=Path(__file__).resolve().parents[1]


def test_deterministic_build_complete_manifest_and_no_legacy_sources(tmp_path):
    one=build_distribution(output_dir=tmp_path/'one',verbose=False)
    two=build_distribution(output_dir=tmp_path/'two',verbose=False)
    assert one.read_bytes()==two.read_bytes()
    with zipfile.ZipFile(one) as z:
        names=z.namelist()
        assert 'install_windows.ps1' in names and 'manage_versions.ps1' in names
        assert 'klayout_power_switch_extractor/geometry/terminal_ports.py' in names
        assert 'peoc_toolkit_navigation.py' in names
        assert 'tests/test_real_geometry.py' in names
        assert 'Testing/PEoC_IHP_S542_RON_Benchmark/sample_excerpt.mdm' in names
        assert len([n for n in names if n.endswith('.lym')])==1
        manifest=json.loads(z.read('release-manifest.json'))
        from klayout_power_switch_extractor import __version__
        assert manifest['source_version']==__version__
        assert set(manifest['files'])==set(names)-{'release-manifest.json'}
        for name,h in manifest['files'].items(): assert hashlib.sha256(z.read(name)).hexdigest()==h
        z.extractall(tmp_path/'extracted')
    validate_release(tmp_path/'extracted')
    (tmp_path/'extracted/peoc_toolkit_app.py').write_text('tamper',encoding='utf8')
    with pytest.raises(ValueError,match='hash mismatch'): validate_release(tmp_path/'extracted')


def test_installer_exact_ownership_and_custom_profile_preservation(tmp_path):
    dest=tmp_path/'install';py=dest/'python';py.mkdir(parents=True)
    (py/'peoc_toolkit_my_personal_tool.py').write_text('user')
    (py/'peoc_profiles').mkdir()
    custom=py/'peoc_profiles/ihp_sg13g2_reference_v0204.json';custom.write_text('{"user":true}')
    assert install(dest,verbose=False)==0
    assert install(dest,verbose=False)==0
    assert custom.read_text()=='{"user":true}'
    owned=json.loads((dest/'peoc-install-manifest.json').read_text())['files']
    assert 'python/peoc_toolkit_my_personal_tool.py' not in owned
    assert 'python/peoc_profiles/ihp_sg13g2_reference_v0204.json' not in owned
    changed=py/'peoc_toolkit_guide.py';changed.write_text('locally modified')
    assert uninstall(dest,verbose=False)==0
    assert changed.read_text()=='locally modified'
    assert custom.read_text()=='{"user":true}'
    assert (py/'peoc_toolkit_my_personal_tool.py').read_text()=='user'
    assert not (py/'peoc_toolkit_app.py').exists()
    assert list((dest/'_peoc_backups').rglob('peoc_toolkit_app.py'))


def test_partial_upgrade_failure_restores_hashes(tmp_path,monkeypatch):
    dest=tmp_path/'install';assert install(dest,verbose=False)==0
    before={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in dest.rglob('*') if p.is_file() and '_peoc_backups' not in p.parts}
    copy=shutil.copyfile;calls=[]
    def broken(src,target,*args,**kwargs):
        calls.append(str(target))
        if len(calls)==4: raise OSError('injected partial-copy failure')
        return copy(src,target,*args,**kwargs)
    monkeypatch.setattr(shutil,'copyfile',broken)
    with pytest.raises(OSError,match='injected'): deploy(ROOT,dest)
    after={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
           for p in dest.rglob('*') if p.is_file() and '_peoc_backups' not in p.parts}
    assert before==after


def test_unowned_conflict_and_path_escape_never_mutate(tmp_path):
    dest=tmp_path/'install';(dest/'python').mkdir(parents=True)
    target=dest/'python/peoc_toolkit_app.py';target.write_text('unowned')
    with pytest.raises(ValueError,match='Unowned'): deploy(ROOT,dest)
    assert target.read_text()=='unowned'
    assert not (dest/'_peoc_backups').exists()
    for path in ['../escape','/absolute','C:/outside']:
        with pytest.raises(ValueError): safe_path(dest,path)


def test_unmanaged_duplicate_launcher_is_refused_without_modification(tmp_path):
    dest=tmp_path/'target';(dest/'pymacros').mkdir(parents=True)
    legacy=dest/'pymacros/klayout_power_switch_extractor.lym';legacy.write_text('legacy')
    with pytest.raises(ValueError,match='legacy launcher'): deploy(ROOT,dest)
    assert legacy.read_text()=='legacy'
    assert not (dest/'_peoc_backups').exists()


def test_current_version_consistency():
    import tomllib, re
    from klayout_power_switch_extractor import __version__
    from peoc_toolkit_core import VERSION
    assert VERSION==__version__==tomllib.loads((ROOT/'pyproject.toml').read_text())['project']['version']
    for name in ['grain.xml','PEoC_Layout_Toolkit.lym']:
        assert f'<version>{__version__}</version>' in source_file(ROOT,name).read_text()


def test_synthetic_headless_result_is_explicit_and_ports_are_refused():
    from klayout_power_switch_extractor.resistance.pipeline import PowerSwitchPipeline
    p=PowerSwitchPipeline()
    with pytest.raises(NotImplementedError,match='MOS terminal'):
        p.run(ROOT/'Examples/1.gds',terminal_ports={})
    r=p.legacy_educational_estimate(ROOT/'Examples/1.gds')
    assert r.terminal_ron_ohm is None
    assert r.classification=='calibrated_legacy_educational_estimate'
    assert r.provenance['source']=='synthetic_finger_network'
    assert 'NOT TERMINAL' in r.summary[0]


def test_ui_inputs_invalidate_results_and_exports_reject_stale_geometry(tmp_path):
    from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
    d=PowerSwitchExtractionDialog(layout_input=ROOT/'Examples/1.gds');d._allow_legacy=True
    d.run_extraction();d.set_vgs(1.5)
    assert d.last_result is None
    d.run_extraction()
    layer=d.layout_loader.layout.layer(8,0)
    import klayout.db as db
    d.layout_loader.get_cell(d.get_selected_cell()).shapes(layer).insert(db.Box(0,0,100,100))
    with pytest.raises(RuntimeError,match='inputs changed'):
        d.export_signoff_report(tmp_path/'stale.html')
    assert not (tmp_path/'stale.html').exists()


def test_launcher_uses_explicit_isolated_home(tmp_path,monkeypatch):
    import sys,types
    from xml.etree import ElementTree as ET
    dest=tmp_path/'isolated';(dest/'python').mkdir(parents=True);(dest/'pymacros').mkdir()
    monkeypatch.setenv('KLAYOUT_HOME',str(dest))
    calls=[]
    monkeypatch.setitem(sys.modules,'peoc_toolkit_app',types.SimpleNamespace(launch=lambda:calls.append('launch')))
    text=ET.parse(source_file(ROOT,'PEoC_Layout_Toolkit.lym')).getroot().findtext('text')
    old_path=list(sys.path)
    try:
        env={'__file__':str(dest/'pymacros/PEoC_Layout_Toolkit.lym')}
        exec(text,env)
        assert env['_user_dir']==dest
        assert str(dest/'python') in sys.path
        assert calls==['launch']
    finally: sys.path[:]=old_path
