"""Configure and prepare (or explicitly execute) the single-NMOS PSP/PEX pilot."""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

import argparse
import json
from klayout_power_switch_extractor.resistance.pilot import prepare_configured_pilot
from klayout_power_switch_extractor.resistance.ngspice_backend import NgspicePspBackend
from klayout_power_switch_extractor.resistance.mos_pex import VerifiedArtifact


def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--pdk-root',required=True)
    p.add_argument('--klayout',required=True);p.add_argument('--output',required=True);p.add_argument('--execute',action='store_true')
    for name in ('ngspice','osdi','osdi-build-manifest'):
        p.add_argument('--'+name);p.add_argument('--'+name+'-sha256')
    p.add_argument('--ngspice-version');p.add_argument('--backend-config');a=p.parse_args()
    def artifact(key):
        path=getattr(a,key);digest=getattr(a,key+'_sha256')
        if bool(path)!=bool(digest):p.error('Provide both path and SHA-256 for '+key)
        return VerifiedArtifact(path,digest) if path else None
    backend=NgspicePspBackend(a.pdk_root,executable=artifact('ngspice'),osdi=artifact('osdi'),
        osdi_build_manifest=artifact('osdi_build_manifest'),expected_version=a.ngspice_version)
    if a.backend_config:
        from pathlib import Path
        from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
        if any((a.ngspice,a.osdi,a.osdi_build_manifest,a.ngspice_version)):p.error('Use backend configuration or explicit artifact arguments, not both')
        backend=load_backend_config(a.backend_config)
        if backend.pdk_root!=Path(a.pdk_root).resolve():p.error('PDK root differs from the backend configuration')
    result=prepare_configured_pilot(a.config,a.pdk_root,a.klayout,a.output,backend=backend,execute=a.execute)
    print(json.dumps(result,indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
