from pathlib import Path
import json
import pytest
from klayout_power_switch_extractor.resistance.multifinger import prepare_device_inventory


def test_original_ten_fingers_keep_distinct_device_and_net_identities():
    recognition=json.loads((Path(__file__).resolve().parents[1]/'docs/dev3_original_lvs_latest.json').read_text())
    inventory=prepare_device_inventory(recognition)
    assert inventory['device_count']==10
    assert not inventory['equal_current_assumed'] and not inventory['equivalent_width_mos_created']
    assert inventory['devices']==recognition['devices']
    assert inventory['devices'][0]['terminals']['D']!=inventory['devices'][1]['terminals']['D']
    assert inventory['terminal_ron_ohm'] is None
    recognition['devices'][1]['device_id']=recognition['devices'][0]['device_id']
    with pytest.raises(ValueError,match='Duplicate'):prepare_device_inventory(recognition)
