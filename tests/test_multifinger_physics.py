from pathlib import Path
from dataclasses import replace
import json,copy
import pytest
from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
from klayout_power_switch_extractor.resistance.ngspice_backend import external_access_is_open
from klayout_power_switch_extractor.resistance.ngspice_diagnostics import classify_ngspice_output
from klayout_power_switch_extractor.resistance.fem_certificate import certify_network
from klayout_power_switch_extractor.resistance.spice_operator import export_passive_operator
ROOT=Path(__file__).resolve().parents[1];EX=ROOT/'Examples/constructed_dev5';PDK=ROOT/'third_party/ihp_sg13g2'


@pytest.fixture(scope='module')
def physical_request(tmp_path_factory):
    backend=MultifingerPspBackend(PDK,expected_version='ngspice-47')
    request,ports,recognition=build_multifinger_pilot(EX/'constructed_connected.json',PDK,None,tmp_path_factory.mktemp('multi')/'build',backend,recognition_bundle=EX/'connected_lvs')
    return backend,request,ports


def test_all_ten_physical_fingers_are_bound_without_aggregation(physical_request):
    backend,r,ports=physical_request;backend._validate(r,ports)
    assert len(r.devices)==10 and len({d.device_id for d in r.devices})==10
    assert all(d.width_um==10 and d.length_um==.13 for d in r.devices)
    assert not external_access_is_open(r)
    audit=r.network.provenance['semiconductor_partition_audit']
    assert audit['status']=='SHARED_JUNCTION_PARTITION_MATCHES_PHYSICAL_REGIONS'
    assert len(audit['groups'])==11 and audit['max_area_delta_um2']<1e-8
    assert r.network.provenance['ideal_excitations']['G']['kind']=='ideal_lvs_net_bias_not_physical_metal'


def test_original_disconnected_metal2_remains_open_without_spice(tmp_path):
    b=MultifingerPspBackend(PDK,expected_version='ngspice-47')
    r,p,_=build_multifinger_pilot(EX/'original_open.json',PDK,None,tmp_path/'build',b,recognition_bundle=EX/'original_lvs')
    result=b.solve_dc(r,tmp_path/'dc',external_ports=p)
    assert result['status']=='OPEN' and not result['spice_executed'] and result['terminal_secant_resistance_ohm'] is None
    assert (tmp_path/'dc/coupled.cir').read_text().count('XPEOC')==10


def test_swapped_finger_terminals_and_dropped_devices_are_rejected(physical_request):
    b,r,p=physical_request;d=r.devices[0];terms=dict(d.terminals);terms['D'],terms['S']=terms['S'],terms['D']
    with pytest.raises(ValueError,match='binding'):b._validate(replace(r,devices=(replace(d,terminals=terms),*r.devices[1:])),p)
    with pytest.raises(ValueError,match='every recognized'):b._validate(replace(r,devices=r.devices[:-1]),p)


def test_constructive_energy_certificate_preserves_signed_operator(physical_request):
    _,r,_=physical_request;certificate=certify_network(r.network)
    lines,record=export_passive_operator(r.network.nodes,r.network.edges,dense_limit=0,construction_certificate=certificate)
    assert record['material_negative_resistors']==0 and not record['coefficient_clipping']
    assert all(float(line.split()[-1])>0 for line in lines if line.startswith('RPEX'))
    corrupt=copy.deepcopy(r.network);key=next(iter(corrupt.edges));corrupt.edges[key]+=1
    with pytest.raises(ValueError,match='differs'):certify_network(corrupt)


@pytest.mark.parametrize('text',["Unknown model type psp103va - ignored","Unknown model type unrelated - ignored","Error: circuit not parsed"])
def test_active_or_unclassified_model_failure_is_fatal(text):
    with pytest.raises(RuntimeError):classify_ngspice_output('',text)


def test_unused_nqs_warning_is_classified_not_discarded():
    record=classify_ngspice_output('','Unknown model type pspnqs103va - ignored')
    assert record['classified_model_warnings'][0]['category']=='UNUSED_RF_NQS_DECLARATION'
    with pytest.raises(RuntimeError):classify_ngspice_output('','Unknown model type pspnqs103va - ignored',active_types=('pspnqs103va',))


def test_nonfinite_multifinger_raw_is_rejected(physical_request):
    b,r,_=physical_request
    with pytest.raises(ValueError,match='Nonfinite'):b.evaluate_operating_point(r,{'bad':float('nan')})
