import pytest
from klayout_power_switch_extractor.resistance.reference_fvm import solve_reference
from klayout_power_switch_extractor.resistance.distributed_benchmarks import SHAPES,fixture,patch
from klayout_power_switch_extractor.resistance.physical_network import Electrode,ElectrodeGroup,extract_passive_resistance
from klayout_power_switch_extractor.geometry.mesh import pya as db


def test_cartesian_reference_converges_independently_to_strip_analytic_result():
    outer=((0,0),(10,0),(10,2),(0,2))
    s=Electrode('1/0',((0,0),(.2,0),(.2,2),(0,2)),'S')
    d=Electrode('1/0',((9.8,0),(10,0),(10,2),(9.8,2)),'D')
    errors=[]
    for h in [.2,.1,.05]:
        r=solve_reference(outer,s,d,spacing_um=h)
        assert r['kcl_relative_error']<1e-9 and r['power_relative_error']<1e-9
        errors.append(abs(r['resistance_ohm']-4.8))
    assert errors[2]<errors[1]<errors[0]
    assert errors[-1]<.03


@pytest.mark.parametrize('offsets',[(0,),(4,),(-7,),(0,4)])
def test_contact_contour_recovery_is_translation_invariant(offsets):
    ly=db.Layout();ly.dbu=.001;c=ly.create_cell('TOP')
    for y in offsets:c.shapes(ly.layer(1,0)).insert(db.Box(0,y*1000,10000,(y+2)*1000))
    def group(x,name):
        return ElectrodeGroup('1/0',tuple((((x,y),(x+.2,y),(x+.2,y+2),(x,y+2)),()) for y in offsets),name)
    r=extract_passive_resistance(ly,{'layers':{'1/0':.09}},group(0,'S'),group(9.8,'D'),mesh_size_um=.5)
    assert r.passive_resistance_ohm==pytest.approx(.432/len(offsets),rel=1e-7)


@pytest.mark.parametrize('name',SHAPES)
def test_rectangular_tapered_and_triangular_sheets_agree_with_independent_reference(name):
    outer=SHAPES[name];ly=fixture(outer);source=patch(.2,'S');values=[]
    for x in [3.,7.]:
        drain=patch(x,'D')
        fem=extract_passive_resistance(ly,{'layers':{'1/0':1}},source,drain,mesh_size_um=.125)
        reference=solve_reference(outer,source,drain,spacing_um=.05)
        assert fem.passive_resistance_ohm==pytest.approx(reference['resistance_ohm'],rel=.05)
        assert fem.kcl_relative_error<1e-7 and fem.power_relative_error<1e-7
        assert reference['kcl_relative_error']<1e-8 and reference['power_relative_error']<1e-8
        values.append(fem.passive_resistance_ohm)
    assert values[1]>values[0]
