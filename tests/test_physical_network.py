import math
import pytest
import klayout.db as db
from klayout_power_switch_extractor.resistance.physical_network import (
    Electrode, extract_passive_resistance, build_network, solve_network,
)
from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry


def layout(boxes):
    ly=db.Layout();ly.dbu=.001;c=ly.create_cell('test')
    for lid,rect in boxes:
        no,dt=map(int,lid.split('/'))
        c.shapes(ly.layer(no,dt)).insert(db.DBox(*rect).to_itype(ly.dbu))
    return ly


def port(lid,rect,name):
    x,y,xx,yy=rect
    return Electrode(lid,((x,y),(xx,y),(xx,yy),(x,yy)),name)


def test_sheet_analytic_local_patches_and_power():
    ly=layout([('1/0',(0,0,20,10))]);electrical={'layers':{'1/0':2}}
    s=port('1/0',(0,0,1,10),'S');d=port('1/0',(19,0,20,10),'D')
    r=extract_passive_resistance(ly,electrical,s,d,mesh_size_um=.5)
    # Equipotential patches remove their interior sheet drop: L_eff = 18 um.
    assert r.passive_resistance_ohm==pytest.approx(3.6,rel=1e-7)
    assert r.kcl_relative_error<1e-7
    assert r.power_relative_error<1e-7
    assert r.power_w==pytest.approx(r.current_a)
    assert r.terminal_ron_ohm is None
    assert r.intrinsic_transistor_ron_ohm is None
    assert r.provenance['device_channels']=='disabled'


def test_open_isolated_source_and_disabled_mos_channels():
    ly=layout([('1/0',(0,0,10,10)),('1/0',(20,0,30,10)),('2/0',(0,0,30,10))])
    # Merely overlapping metal on another layer does not create a connection.
    r=extract_passive_resistance(ly,{'layers':{'1/0':1,'2/0':1}},
         port('1/0',(0,0,2,10),'S'),port('1/0',(28,0,30,10),'D'),mesh_size_um=1)
    assert r.status=='OPEN' and math.isinf(r.passive_resistance_ohm)
    assert r.current_a==0


def test_short_overlapping_electrodes_not_mos_conduction():
    ly=layout([('1/0',(0,0,10,10))]);p=port('1/0',(0,0,2,10),'same')
    r=extract_passive_resistance(ly,{'layers':{'1/0':1}},p,p,mesh_size_um=1)
    assert r.status=='SHORT' and r.passive_resistance_ohm==0
    assert r.terminal_ron_ohm is None


def test_contact_position_and_patch_size_sensitivity():
    ly=layout([('1/0',(0,0,20,10))]);e={'layers':{'1/0':1}}
    s=port('1/0',(0,0,1,10),'S')
    far=extract_passive_resistance(ly,e,s,port('1/0',(19,0,20,10),'D'),mesh_size_um=.5)
    near=extract_passive_resistance(ly,e,s,port('1/0',(9,0,10,10),'D'),mesh_size_um=.5)
    small=extract_passive_resistance(ly,e,s,port('1/0',(19,4,20,6),'D'),mesh_size_um=.5)
    assert near.passive_resistance_ohm<far.passive_resistance_ohm<small.passive_resistance_ohm


def test_via_series_network_actual_cut_and_convergence():
    ly=layout([('1/0',(0,0,10,2)),('2/0',(8,0,18,2)),('3/0',(8,0,10,2))])
    e={'layers':{'1/0':1,'2/0':2},'bridges':[{'cut':'3/0','lower':'1/0','upper':'2/0','resistance_ohm_per_cut':5}]}
    results=[]
    for h in [1,.5,.25]:
        r=extract_passive_resistance(ly,e,port('1/0',(0,0,1,2),'S'),port('2/0',(17,0,18,2),'D'),mesh_size_um=h)
        results.append(r.passive_resistance_ohm)
        assert len(r.provenance['connected_cuts'])==1
        assert r.passive_resistance_ohm==pytest.approx(15.5,rel=1e-6)  # 7/2 + 5 + 2*7/2
    assert max(results)-min(results)<1e-6


def test_parallel_contact_cuts_reduce_vertical_resistance():
    ly=layout([('1/0',(0,0,10,10)),('2/0',(0,0,10,10)),('3/0',(0,0,2,2)),('3/0',(8,8,10,10))])
    e={'layers':{'1/0':1,'2/0':1},'bridges':[{'cut':'3/0','lower':'1/0','upper':'2/0','resistance_ohm_per_cut':4}]}
    r=extract_passive_resistance(ly,e,port('1/0',(0,0,10,10),'S'),port('2/0',(0,0,10,10),'D'),mesh_size_um=1)
    assert r.passive_resistance_ohm==pytest.approx(2)


def test_gds_hierarchy_hash_and_no_mutation(tmp_path):
    ly=layout([('1/0',(0,0,20,10))]);child=ly.top_cell();top=ly.create_cell('top')
    top.insert(db.CellInstArray(child.cell_index(),db.Trans(10000,20000)))
    gds=tmp_path/'hier.gds';ly.write(str(gds));before=gds.read_bytes()
    snap=extract_geometry(gds,['1/0'],cell_name='top')
    assert min(x for x,y in snap.domains[0].outer)==10
    assert snap.provenance['gds_sha256'] and snap.provenance['geometry_sha256']
    assert gds.read_bytes()==before


def test_missing_material_and_unresolved_patch_fail_closed():
    ly=layout([('1/0',(0,0,10,10))])
    with pytest.raises(ValueError,match='sheet resistance'):
        extract_passive_resistance(ly,{'layers':{'1/0':-1}},port('1/0',(0,0,1,10),'S'),port('1/0',(9,0,10,10),'D'))
    with pytest.raises(ValueError,match='Unresolved electrode'):
        extract_passive_resistance(ly,{'layers':{'1/0':1}},port('1/0',(50,50,51,51),'S'),port('1/0',(9,0,10,10),'D'))


def test_pdk_adapter_requires_explicit_material_and_topology():
    import json
    from pathlib import Path
    from klayout_power_switch_extractor.resistance.physical_network import electrical_config_from_profile
    from klayout_power_switch_extractor.geometry.connectivity import get_starter_rules
    path=Path(__file__).resolve().parents[1]/'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json'
    profile=json.loads(path.read_text())
    e=electrical_config_from_profile(profile,get_starter_rules('IHP SG13G2'))
    assert e['layers']['8/0']==.1
    assert e['bridges'][0]['resistance_ohm_per_cut']==3.5
    assert 'verification' in e['material_metadata']['validation']
    del profile['physical_parameters']['via_resistances_ohm']['via1']
    with pytest.raises(KeyError): electrical_config_from_profile(profile,get_starter_rules('IHP SG13G2'))
