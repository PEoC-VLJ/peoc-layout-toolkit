"""Real DB + stored official LVS; SPICE protocol tests do NOT execute PSP."""
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
import json
import math
import pytest
from klayout_power_switch_extractor.geometry.ihp_lvs import verify_pdk,read_mos_records
from klayout_power_switch_extractor.geometry.physical_layout import extract_geometry
from klayout_power_switch_extractor.resistance.physical_network import Electrode,build_network
from klayout_power_switch_extractor.resistance.mos_pex import (
    VerifiedArtifact,CompactModelBundle,CoupledDCRequest,MosTerminalAssociation,network_fingerprint)
from klayout_power_switch_extractor.resistance.lvs_binding import bind_single_mos
from klayout_power_switch_extractor.resistance.ngspice_backend import (
    NgspicePspBackend,BackendUnavailable,read_ascii_operating_point,external_access_is_open)

ROOT=Path(__file__).resolve().parents[1];FIXTURES=ROOT/'Examples/constructed_dev3';PDK=ROOT/'third_party/ihp_sg13g2'


@pytest.fixture
def pilot():
    gds=FIXTURES/'single_nmos_lvs_benchmark.gds'
    rect=lambda x,y,xx,yy,name:Electrode('8/0',((x,y),(xx,y),(xx,yy),(x,yy)),name)
    profile=json.loads((ROOT/'klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json').read_text())
    n=build_network(extract_geometry(gds,['8/0']),{'layers':{'8/0':profile['physical_parameters']['sheet_resistances_ohm_per_sq']['metal1']}},
        rect(.2,.15,.23,.45,'S'),rect(1.52,.15,1.55,.45,'D'),.025)
    anchors={}
    for terminal,(x,y) in {'S':(.33,.28),'D':(1.38,.28),'G':(.88,1.18),'B':(-.77,.28)}.items():
        _,node,p=min((math.hypot(p['x_um']-x,p['y_um']-y),node,p) for node,points in n.node_locations.items() for p in points)
        anchors[terminal]=dict(node=node,layer_id='8/0',layer_name='PEOC_GDS_8_0',x_um=p['x_um'],y_um=p['y_um'])
    recognition=json.loads((FIXTURES/'single_nmos_recognition.json').read_text())
    device=bind_single_mos(n,FIXTURES/'single_nmos_recognition.json',FIXTURES/'single_nmos_official.lvsdb',recognition['devices'][0]['device_id'],anchors,PDK)
    ports={'D':n.drain,'S':n.source}
    for terminal,(x,y) in {'G':(.75,1.05),'B':(-.9,.15)}.items():
        ports[terminal]=min((math.hypot(p['x_um']-x,p['y_um']-y),node) for node,points in n.node_locations.items() for p in points)[1]
    metadata=verify_pdk(PDK)
    bundle=CompactModelBundle(metadata['commit'],'mos_tt',('sg13_lv_nmos',),
        tuple(VerifiedArtifact(str(PDK/name),r['sha256']) for name,r in metadata['files'].items()),'ngspice','UNAVAILABLE_NOT_EXECUTED')
    request=CoupledDCRequest(n,(device,),bundle,{ports['S']:0.,ports['D']:.05,ports['G']:1.,ports['B']:0.},27.)
    return request,ports,anchors


def test_official_lvs_database_contains_one_nmos_and_four_resolved_terminals():
    records=read_mos_records(FIXTURES/'single_nmos_official.lvsdb')
    assert len(records)==1 and records[0]['model_key']=='sg13_lv_nmos'
    assert records[0]['width_um']==pytest.approx(.6) and records[0]['length_um']==pytest.approx(.13)
    assert all(records[0]['terminals'][key] for key in ['G','D','S','B'])
    assert set(records[0]['parameters'])=={'AS','AD','PS','PD'}


def test_real_lvs_binding_and_source_model_pins(pilot):
    request,ports,anchors=pilot;request.validate()
    assert request.devices[0].network_sha256==network_fingerprint(request.network)
    assert not external_access_is_open(request)


def test_wrong_terminal_and_non_contact_anchor_are_rejected(pilot):
    request,ports,anchors=pilot;bad=dict(anchors);bad['S']=anchors['D']
    args=(request.network,FIXTURES/'single_nmos_recognition.json',FIXTURES/'single_nmos_official.lvsdb',request.devices[0].device_id)
    with pytest.raises(ValueError,match='LVS S net'):bind_single_mos(*args,bad,PDK)
    p=next(p for p in request.network.node_locations[request.network.source] if .205<p['x_um']<.24 and .2<p['y_um']<.36)
    bad=dict(anchors);bad['S']=dict(node=request.network.source,layer_id='8/0',layer_name='PEOC_GDS_8_0',x_um=p['x_um'],y_um=p['y_um'])
    with pytest.raises(ValueError,match='real contact cut'):bind_single_mos(*args,bad,PDK)


def test_mesh_or_material_change_invalidates_device_node_binding(pilot):
    request,*_=pilot;network=request.network
    network.edges=dict(network.edges);edge=next(iter(network.edges));network.edges[edge]*=2
    with pytest.raises(ValueError,match='Stale MOS association'):request.validate()


def test_export_is_actual_pex_and_official_psp_without_default_diffusion_geometry(pilot,tmp_path):
    request,ports,_=pilot;backend=NgspicePspBackend(PDK)
    record=backend.prepare(request,tmp_path/'deck',external_ports=ports)
    deck=(tmp_path/'deck/coupled.cir').read_text()
    assert record['status']=='PREPARED_NOT_EXECUTED' and record['terminal_ron_ohm'] is None
    assert '.lib "cornerMOSlv.lib" mos_tt' in deck and 'sg13_lv_nmos w=' in deck and '.temp 27' in deck
    assert all('Vsense_'+terminal in deck for terminal in ['G','D','S','B'])
    assert len([line for line in deck.splitlines() if line.startswith('RPEX')])==sum(bool(g) for g in request.network.edges.values())
    assert all(key+'=' in deck for key in ['as','ad','ps','pd'])


def test_missing_backend_does_not_invoke_simulator_or_generate_ron(pilot,tmp_path,monkeypatch):
    request,ports,_=pilot
    monkeypatch.setattr('subprocess.run',lambda *a,**k:pytest.fail('Simulator invoked despite missing executable/OSDI'))
    with pytest.raises(BackendUnavailable):NgspicePspBackend(PDK).solve_dc(request,tmp_path/'must_not_exist',external_ports=ports)
    assert not (tmp_path/'must_not_exist').exists()


def test_disconnected_external_terminal_stays_open_even_with_no_spice(pilot,tmp_path):
    request,ports,_=pilot;n=request.network;isolated=max(n.nodes)+1;n.nodes=set(n.nodes)|{isolated};n.source=isolated
    device=replace(request.devices[0],network_sha256=network_fingerprint(n))
    request=replace(request,devices=(device,),terminal_biases_v={**request.terminal_biases_v,isolated:0.})
    result=NgspicePspBackend(PDK).solve_dc(request,tmp_path/'no_spice',external_ports={**ports,'S':isolated})
    assert result['status']=='OPEN' and result['terminal_current_a']==0 and result['terminal_ron_ohm'] is None


def test_ascii_protocol_parser_refuses_multiple_or_nonfinite_points(tmp_path):
    file=tmp_path/'point.raw'
    template='Title: protocol fixture, NOT a PSP simulation\nNo. Variables: 2\nNo. Points: 1\nVariables:\n0 v(n0) voltage\n1 i(vbias0) current\nValues:\n0 1.0\n-0.1\n'
    file.write_text(template);assert read_ascii_operating_point(file)=={'v(n0)':1.,'i(vbias0)':-.1}
    file.write_text(template.replace('-0.1','nan'))
    with pytest.raises(ValueError):read_ascii_operating_point(file)
    file.write_text(template.replace('Points: 1','Points: 2'))
    with pytest.raises(ValueError):read_ascii_operating_point(file)


def test_dc_balance_protocol_is_not_a_claim_of_psp_execution(tmp_path):
    # Prescribed currents/voltages test the adapter's accounting, not a MOS law.
    network=SimpleNamespace(nodes=set(range(6)),edges={(0,1):1.,(2,3):1.},source=0,drain=3)
    device=SimpleNamespace(terminals={'S':(1,),'D':(2,),'G':(4,),'B':(5,)})
    request=SimpleNamespace(network=network,devices=(device,),terminal_biases_v={0:0.,3:1.,4:1.,5:0.})
    raw={f'v(n{n})':v for n,v in enumerate([0,.1,.9,1.,1.,0.])}
    raw.update({'i(vsense_d)':.1,'i(vsense_s)':-.1,'i(vsense_g)':0.,'i(vsense_b)':0.,
                'i(vbias0)':.1,'i(vbias3)':-.1,'i(vbias4)':0.,'i(vbias5)':0.})
    result=NgspicePspBackend(PDK).evaluate_operating_point(request,raw)
    assert result['status']=='DC_BALANCE_CHECKED' and 'not_proof' in result['classification']
    assert result['local_vgs_v']==pytest.approx(.9) and result['local_vbs_v']==pytest.approx(-.1)
    assert result['kcl_relative_error']<1e-12 and result['power_relative_error']<1e-12
    assert result['terminal_ron_ohm'] is None
    with pytest.raises(ArithmeticError):NgspicePspBackend(PDK).evaluate_operating_point(request,{**raw,'i(vsense_d)':.2})
    with pytest.raises(ValueError):NgspicePspBackend(PDK).evaluate_operating_point(request,{k:v for k,v in raw.items() if k!='v(n1)'})
