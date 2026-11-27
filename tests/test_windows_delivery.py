"""Real PowerShell 5.1, isolated destinations. Never uses the real KLayout home."""

from project_paths import source_file
import sys
from pathlib import Path
import subprocess
import zipfile
import hashlib
import pytest
from build_dist import build_distribution

pytestmark=pytest.mark.skipif(sys.platform!='win32',reason='Windows PowerShell integration')
ROOT=Path(__file__).resolve().parents[1]


def invoke(source,dest,*flags):
    proc=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',
        str(source_file(ROOT,'install_windows.ps1')),'-Source',str(source),'-Destination',str(dest),*flags],
        text=True,capture_output=True)
    return proc


def test_powershell_install_upgrade_uninstall_integrity_and_rollback(tmp_path):
    archive=build_distribution(output_dir=tmp_path/'release',verbose=False)
    source=tmp_path/'source'
    with zipfile.ZipFile(archive) as z: z.extractall(source)
    dest=tmp_path/'isolated-klayout'
    preview=invoke(source,dest,'-DryRun')
    assert preview.returncode==0,preview.stdout+preview.stderr
    assert not dest.exists()
    install=invoke(source,dest)
    assert install.returncode==0,install.stdout+install.stderr
    (dest/'python/peoc_toolkit_personal.py').write_text('user code')
    (dest/'python/peoc_profiles/custom.json').write_text('user profile')
    def hashes():
        return {p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in dest.rglob('*') if p.is_file() and '_peoc_backups' not in p.parts}
    before=hashes()
    wrapper=tmp_path/'inject_failure.ps1'
    wrapper.write_text(r'''$ErrorActionPreference='Stop'
$global:PEOC_COPY_COUNT=0
function global:Copy-Item {
    param($LiteralPath,$Destination)
    $global:PEOC_COPY_COUNT++
    if ($global:PEOC_COPY_COUNT -eq 4) { throw 'injected PowerShell copy failure' }
    Microsoft.PowerShell.Management\Copy-Item -LiteralPath $LiteralPath -Destination $Destination
}
& $args[0] -Source $args[1] -Destination $args[2]
''',encoding='utf8')
    failed=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(wrapper),
        str(source_file(ROOT,'install_windows.ps1')),str(source),str(dest)],capture_output=True,text=True)
    assert failed.returncode!=0
    assert 'injected PowerShell copy failure' in failed.stderr
    assert hashes()==before
    upgrade=invoke(source,dest)
    assert upgrade.returncode==0,upgrade.stdout+upgrade.stderr
    # Changing a bundled profile locally prevents it from being replaced/claimed.
    custom=dest/'python/peoc_profiles/ihp_sg13g2_reference_v0204.json'
    custom.write_text('customized bundled profile')
    preserve=invoke(source,dest)
    assert preserve.returncode==0,preserve.stdout+preserve.stderr
    assert custom.read_text()=='customized bundled profile'
    uninstall=invoke(source,dest,'-Uninstall')
    assert uninstall.returncode==0,uninstall.stdout+uninstall.stderr
    assert not (dest/'python/peoc_toolkit_app.py').exists()
    assert (dest/'python/peoc_toolkit_personal.py').read_text()=='user code'
    assert custom.read_text()=='customized bundled profile'
    assert (dest/'python/peoc_profiles/custom.json').read_text()=='user profile'
    (source/'peoc_toolkit_app.py').write_text('tampered package')
    bad=invoke(source,tmp_path/'must-not-exist')
    assert bad.returncode!=0 and not (tmp_path/'must-not-exist').exists()
