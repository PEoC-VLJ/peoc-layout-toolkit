"""Explicit relocatable backend configuration; never search for unpinned tools."""
from pathlib import Path
import json
from .mos_pex import VerifiedArtifact
from .ngspice_backend import NgspicePspBackend


def load_backend_config(path):
    path=Path(path).resolve();data=json.loads(path.read_text(encoding='utf8'));base=path.parent
    def artifact(key):
        r=data[key];return VerifiedArtifact(str((base/r['path']).resolve()),r['sha256'])
    return NgspicePspBackend((base/data['pdk_root']).resolve(),executable=artifact('ngspice'),
        osdi=artifact('osdi'),osdi_build_manifest=artifact('osdi_build_manifest'),expected_version=data['ngspice_version'],
        runtime_artifacts=tuple(VerifiedArtifact(str((base/r['path']).resolve()),r['sha256']) for r in data.get('runtime_artifacts',[])))
