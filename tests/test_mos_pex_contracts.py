from dataclasses import replace
from types import SimpleNamespace
import hashlib
import pytest
from klayout_power_switch_extractor.resistance.mos_pex import (
    VerifiedArtifact, MosTerminalAssociation, CompactModelBundle, CoupledDCRequest)


def test_pdk_associations_and_artifact_hashes_fail_closed(tmp_path):
    file=tmp_path/'reviewed_rule';file.write_text('explicit test fixture; not an IHP rule')
    artifact=VerifiedArtifact(str(file),hashlib.sha256(file.read_bytes()).hexdigest())
    network=SimpleNamespace(nodes={0,1,2,3},provenance={'geometry_sha256':'fixture_geometry'})
    device=MosTerminalAssociation('M1','fixture_only',1,.13,{'G':(0,),'S':(1,),'D':(2,),'B':(3,)},'fixture_geometry',artifact,'LVS fixture record')
    bundle=CompactModelBundle('fixture','tt',('fixture_only',),(artifact,),'not_installed','test')
    request=CoupledDCRequest(network,(device,),bundle,{0:1.,1:0.},27.)
    request.validate()
    for broken,match in [(replace(device,terminals={'D':(2,)}),'G/S/D/B'),
                         (replace(device,geometry_sha256='stale'),'Stale'),
                         (replace(device,width_um=-1),'dimensions')]:
        with pytest.raises(ValueError,match=match):broken.validate(network)
    file.write_text('changed PDK rule')
    with pytest.raises(ValueError,match='SHA-256'):request.validate()
