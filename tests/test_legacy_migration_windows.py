"""Actual PowerShell migration, isolated homes; never the real KLayout profile."""
from pathlib import Path
import hashlib,json,subprocess,sys,zipfile
import pytest
from project_paths import source_file
ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(sys.platform!='win32',reason='PowerShell Windows integration')
def sha(b):return hashlib.sha256(b).hexdigest()
def snapshot(p):return {str(f.relative_to(p)):sha(f.read_bytes()) for f in p.rglob('*') if f.is_file()}
@pytest.fixture
def case(tmp_path):
 s=tmp_path/'release';s.mkdir();files={'PEoC_Layout_Toolkit.lym':b'new macro','peoc_toolkit_app.py':b'# new app','klayout_power_switch_extractor/__init__.py':b'# new package'}
 for n,b in files.items():p=s/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 (s/'release-manifest.json').write_text(json.dumps({'version':'0.4.0.dev6','files':{n:sha(b) for n,b in files.items()}}))
 # Known legacy bytes supplied by a frozen scientific release reference catalog source.
 catalog=json.loads(source_file(ROOT,'legacy-hashes.json').read_text())
 import base64
 legacy=base64.b64decode(json.loads((ROOT/'tests/fixtures/legacy_launcher.json').read_text())['base64'])
 assert sha(legacy) in catalog['hashes']
 home=tmp_path/'home';home.mkdir()
 return s,home,legacy
def invoke(s,h,*args,wrapper=None):
 script=wrapper or source_file(ROOT,'install_windows.ps1')
 return subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(script),'-Source',str(s),'-Destination',str(h),*args],capture_output=True,text=True,timeout=90)
def put(h,n,b):p=h/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def test_clean_upgrade_uninstall_and_profiles(case):
 s,h,_=case;assert invoke(s,h).returncode==0
 put(h,'python/peoc_profiles/custom.json',b'personal');put(h,'pymacros/other.lym',b'foreign')
 before={n:v for n,v in snapshot(h).items() if not n.startswith('_peoc_backups') and n!='peoc-install-manifest.json'}
 assert invoke(s,h).returncode==0
 assert {n:v for n,v in snapshot(h).items() if not n.startswith('_peoc_backups') and n!='peoc-install-manifest.json'}==before
 result=invoke(s,h,'-Uninstall');assert result.returncode==0 and 'COMPLETED' in result.stdout and '0.4.0.dev6' in result.stdout
 assert not (h/'pymacros/PEoC_Layout_Toolkit.lym').exists()
 assert (h/'python/peoc_profiles/custom.json').read_bytes()==b'personal'
 assert (h/'pymacros/other.lym').read_bytes()==b'foreign'
def test_reproduce_legacy_conflict_then_migrate(case):
 s,h,legacy=case;put(h,'pymacros/PEoC_Layout_Toolkit.lym',legacy);put(h,'python/peoc_profiles/custom.json',b'custom')
 import base64
 old_init=base64.b64decode(json.loads((ROOT/'tests/fixtures/legacy_launcher.json').read_text())['package_init_base64'])
 put(h,'python/klayout_power_switch_extractor/__init__.py',old_init)
 before=snapshot(h);blocked=invoke(s,h);assert blocked.returncode!=0 and 'Unowned or modified file' in blocked.stderr;assert snapshot(h)==before
 preview=invoke(s,h,'-MigrateLegacy','-DryRun');assert 'KNOWN_LEGACY_HASH' in preview.stdout and snapshot(h)==before
 denied=invoke(s,h,'-MigrateLegacy');assert denied.returncode!=0 and snapshot(h)==before
 result=invoke(s,h,'-MigrateLegacy','-ApproveMigration');assert result.returncode==0,result.stdout+result.stderr
 backups=list((h.parent/'PEoC-migration-backups').glob('*/migration.json'));assert len(backups)==1
 d=json.loads(backups[0].read_text(encoding='utf-8-sig'));assert d['status']=='COMPLETED'
 assert (backups[0].parent/'pymacros/PEoC_Layout_Toolkit.lym').read_bytes()==legacy
 assert (h/'python/peoc_profiles/custom.json').read_bytes()==b'custom'
 assert invoke(s,h).returncode==0
def test_modified_and_unknown_uninstall(case):
 s,h,_=case;put(h,'pymacros/PEoC_Layout_Toolkit.lym',b'unknown');before=snapshot(h)
 p=invoke(s,h,'-Uninstall');assert 'UNKNOWN' in p.stdout and 'BLOCKED' in p.stdout and 'OK;' not in p.stdout;assert snapshot(h)==before
 (h/'pymacros/PEoC_Layout_Toolkit.lym').unlink();assert invoke(s,h).returncode==0
 put(h,'pymacros/PEoC_Layout_Toolkit.lym',b'personal modification')
 p=invoke(s,h,'-Uninstall');assert 'PARTIAL' in p.stdout and (h/'pymacros/PEoC_Layout_Toolkit.lym').read_bytes()==b'personal modification'
 assert invoke(s,h).returncode!=0
 assert invoke(s,h,'-MigrateLegacy','-ApproveMigration','-IncludeModified').returncode==0
 assert any(p.read_bytes()==b'personal modification' for p in (h.parent/'PEoC-migration-backups').glob('*/pymacros/PEoC_Layout_Toolkit.lym'))
def test_migration_and_install_failure_roll_back(case):
 s,h,legacy=case;put(h,'macros/old.lym',legacy);before=snapshot(h)
 assert invoke(s,h,'-MigrateLegacy','-ApproveMigration','-MigrationFailAfter','1').returncode!=0;assert snapshot(h)==before
 put(h,'pymacros/PEoC_Layout_Toolkit.lym',b'unknown blocker');before=snapshot(h)
 assert invoke(s,h,'-MigrateLegacy','-ApproveMigration').returncode!=0;assert snapshot(h)==before
@pytest.mark.parametrize('bad',[b'{broken',b'{"schema":1,"version":null,"files":{}}'])
def test_corrupt_manifest_migration_and_process_block(case,tmp_path,bad):
 s,h,legacy=case;put(h,'peoc-install-manifest.json',bad);put(h,'pymacros/PEoC_Layout_Toolkit.lym',legacy)
 assert invoke(s,h).returncode!=0
 assert invoke(s,h,'-MigrateLegacy','-ApproveMigration').returncode==0
 wrapper=tmp_path/'running.ps1';wrapper.write_text("param($Source,$Destination)\nfunction global:Get-Process { param($Name,$ErrorAction) [pscustomobject]@{ProcessName='klayout_app';Id=12345} }\n& '"+str(source_file(ROOT,'install_windows.ps1'))+"' -Source $Source -Destination $Destination\n")
 before=snapshot(h);p=invoke(s,h,wrapper=wrapper);assert p.returncode!=0 and 'PID=12345' in p.stderr and snapshot(h)==before

def test_injected_copy_failure_restores_active_installation(case,tmp_path):
 s,h,_=case;assert invoke(s,h).returncode==0
 def active():return {n:v for n,v in snapshot(h).items() if not n.startswith('_peoc_backups')}
 before=active();wrapper=tmp_path/'copy_failure.ps1'
 wrapper.write_text("param($Source,$Destination)\n$global:copies=0\nfunction global:Copy-Item { param($LiteralPath,$Destination) $global:copies++;if($global:copies -eq 2){throw 'injected copy failure'};Microsoft.PowerShell.Management\\Copy-Item -LiteralPath $LiteralPath -Destination $Destination }\n& '"+str(source_file(ROOT,'install_windows.ps1'))+"' -Source $Source -Destination $Destination\n")
 p=invoke(s,h,wrapper=wrapper);assert p.returncode!=0 and 'injected copy failure' in p.stderr;assert active()==before

def test_preview_hashes_bind_approval(case,tmp_path):
 s,h,legacy=case;put(h,'pymacros/PEoC_Layout_Toolkit.lym',legacy);plan=tmp_path/'preview.json'
 assert invoke(s,h,'-MigrateLegacy','-DryRun','-MigrationPlanPath',str(plan)).returncode==0
 put(h,'pymacros/PEoC_Layout_Toolkit.lym',b'changed after preview');before=snapshot(h)
 p=invoke(s,h,'-MigrateLegacy','-ApproveMigration','-MigrationPlanPath',str(plan))
 assert p.returncode!=0 and 'changed since preview' in p.stderr and snapshot(h)==before
