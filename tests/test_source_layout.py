"""Repository entry points remain usable after the minimal-root organization."""
from pathlib import Path
import os,subprocess,sys,types
from xml.etree import ElementTree
import pytest
from project_paths import source_file
ROOT=Path(__file__).resolve().parents[1]

def test_repository_root_has_only_standard_metadata():
    if not (ROOT/'src').is_dir():pytest.skip('Flat installation archive, not repository layout')
    # Publication metadata (Apache-2.0 LICENSE, NOTICE, CITATION.cff) and the byte-integrity policy (.gitattributes,
    # migration 2026-12-05) are the only additions to the minimal root.
    assert {p.name for p in ROOT.iterdir() if p.is_file()}=={'README.md','pyproject.toml','.gitignore','.gitattributes','LICENSE','NOTICE','CITATION.cff'}

def test_repository_macro_resolves_ui_and_explicit_home(tmp_path,monkeypatch):
    if not (ROOT/'resources').is_dir():pytest.skip('Repository resource path test')
    home=tmp_path/'isolated';monkeypatch.setenv('KLAYOUT_HOME',str(home));calls=[]
    monkeypatch.setitem(sys.modules,'peoc_toolkit_app',types.SimpleNamespace(launch=lambda:calls.append(True)))
    macro=source_file(ROOT,'PEoC_Layout_Toolkit.lym');text=ElementTree.parse(macro).getroot().findtext('text')
    paths=list(sys.path)
    try:
        scope={'__file__':str(macro)};exec(text,scope)
        assert scope['_repo']==ROOT and scope['_user_dir']==home
        assert str(ROOT/'src') in sys.path and calls==[True]
        assert not home.exists()
    finally:sys.path[:]=paths

@pytest.mark.parametrize('name',['build_dist.py','install.py','run_multifinger_pilot.py','run_native_validation.py'])
def test_entrypoints_resolve_project_from_another_working_directory(tmp_path,name):
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    p=subprocess.run([sys.executable,'-B',str(source_file(ROOT,name)),'--help'],cwd=tmp_path,env=env,capture_output=True,text=True,timeout=45)
    assert p.returncode==0,p.stdout+p.stderr
