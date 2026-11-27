"""Explicit original/constructed multifinger PSP–PEX execution and DRC preflight."""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import argparse,json
from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
from klayout_power_switch_extractor.resistance.multifinger_verification import verify_multifinger_dc


def run(config,backend_config,klayout,output,*,prepare_only=False,verify=False,drc_root=None):
    source=Path(config).resolve();definition=json.loads(source.read_text());b=load_backend_config(backend_config)
    backend=MultifingerPspBackend(b.pdk_root,executable=b.executable,osdi=b.osdi,expected_version=b.expected_version,osdi_build_manifest=b.osdi_build_manifest,runtime_artifacts=b.runtime_artifacts)
    request,ports,recognition=build_multifinger_pilot(source,b.pdk_root,klayout,output,backend)
    out=Path(output);drc=None
    if drc_root:
        from klayout_power_switch_extractor.geometry.drc_preflight import run_drc_preflight
        drc=run_drc_preflight(source.parent/definition['gds'],drc_root,klayout,out/'drc')
    result=backend.prepare(request,out/'dc',external_ports=ports) if prepare_only else backend.solve_dc(request,out/'dc',external_ports=ports)
    if verify and result.get('spice_executed'):result['reference_verification']=verify_multifinger_dc(backend,out/'dc')
    result.update(drc_preflight=drc,lvs_scope=recognition['classification'],gds_sha256=recognition['gds_sha256'])
    (out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8');return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--backend-config',required=True);p.add_argument('--klayout',required=True);p.add_argument('--output',required=True)
    p.add_argument('--prepare-only',action='store_true');p.add_argument('--verify',action='store_true');p.add_argument('--drc-root');a=p.parse_args()
    r=run(a.config,a.backend_config,a.klayout,a.output,prepare_only=a.prepare_only,verify=a.verify,drc_root=a.drc_root)
    print(json.dumps(r,indent=2))
