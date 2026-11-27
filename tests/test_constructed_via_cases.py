from pathlib import Path
import json,hashlib
import pytest
from klayout_power_switch_extractor.resistance.physical_network import Electrode,extract_passive_resistance

FIXTURES=Path(__file__).resolve().parents[1]/'Examples/constructed_dev3'


@pytest.mark.parametrize('name',['source_no_vias','source_three_vias','metal_bypass'])
def test_constructed_via_banks_do_not_imply_mos_conduction(name):
    metadata=json.loads((FIXTURES/'metal_cases.json').read_text());case=next(c for c in metadata['cases'] if c['name']==name)
    file=FIXTURES/case['file'];assert hashlib.sha256(file.read_bytes()).hexdigest()==case['sha256']
    source=Electrode('10/0',((0,0),(4,0),(4,2),(0,2)),'S');drain=Electrode('10/0',((8,0),(12,0),(12,2),(8,2)),'D')
    result=extract_passive_resistance(file,metadata['electrical'],source,drain,mesh_size_um=.5)
    assert result.status==case['status']
    assert len(result.provenance['connected_cuts'])==case['connected_cut_count']
    assert result.terminal_ron_ohm is None and result.kcl_relative_error<1e-7 and result.power_relative_error<1e-7
    if name=='metal_bypass':assert result.passive_resistance_ohm>2.
