

# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import sys,json,hashlib,uuid
from klayout_power_switch_extractor.resistance.pilot import prepare_configured_pilot
from klayout_power_switch_extractor.resistance.ngspice_backend import NgspicePspBackend
from klayout_power_switch_extractor.resistance.mos_pex import VerifiedArtifact
root=Path(__file__).resolve().parents[2];out=root/'validation/dev4';info=json.loads((out/'compile_result.json').read_text());pdk=root/'third_party/ihp_sg13g2'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
osdi=out/'compile/psp103.osdi';manifest=out/'osdi_build.json'
manifest.write_text(json.dumps(dict(osdi_sha256=sha(osdi),pdk_commit='5e6d592e4002946a4616f798c357f0f3c06cf3b6',pdk_manifest_sha256=sha(pdk/'manifest.json'),compiler_version='openvaf 23.5.0 / osdi_0.3-31-gf47d557',compiler_sha256=info['compiler_sha256'],target_abi='OSDI 0.3 x86_64-pc-windows-msvc',source_entry='verilog-a/psp103/psp103.va',source_sha256=sha(pdk/'verilog-a/psp103/psp103.va'),source_closure=json.loads((pdk/'manifest.json').read_text())['files']),indent=2))
backend=NgspicePspBackend(pdk,executable=VerifiedArtifact(info['ngspice'],info['ngspice_sha256']),osdi=VerifiedArtifact(str(osdi),sha(osdi)),osdi_build_manifest=VerifiedArtifact(str(manifest),sha(manifest)),expected_version='ngspice-47')
work=out/('coupled_'+uuid.uuid4().hex[:8])
result=prepare_configured_pilot(root/'Examples/constructed_dev3/pilot_config.json',pdk,r'C:\Users\jduro\AppData\Roaming\KLayout\klayout_app.exe',work,backend=backend,execute=True)
(out/'coupled_latest.json').write_text(json.dumps(dict(output_dir=str(work),result=result),indent=2));print(json.dumps(result,indent=2))
