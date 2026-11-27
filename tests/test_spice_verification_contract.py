from types import SimpleNamespace
import json
import pytest
from klayout_power_switch_extractor.resistance.spice_verification import verify_exported_dc


@pytest.mark.parametrize('name',['../escape','C:/outside','changed.cir'])
def test_reference_verification_refuses_changed_or_unsafe_artifacts_before_execution(tmp_path,name):
    (tmp_path/'changed.cir').write_text('modified')
    (tmp_path/'coupled_result.json').write_text(json.dumps({'output_sha256':{name:'0'*64}}))
    with pytest.raises(ValueError,match='Unsafe|changed'):
        verify_exported_dc(SimpleNamespace(),tmp_path)
