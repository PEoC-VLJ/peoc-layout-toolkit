import numpy as np
import pytest
from klayout_power_switch_extractor.resistance.spice_operator import export_passive_operator


def triangle_edges(points):
    points=np.asarray(points,dtype=float);area=abs(np.linalg.det(np.column_stack((points[1]-points[0],points[2]-points[0]))))/2
    gradients=np.array([[points[1,1]-points[2,1],points[2,0]-points[1,0]],
        [points[2,1]-points[0,1],points[0,0]-points[2,0]],
        [points[0,1]-points[1,1],points[1,0]-points[0,0]]])/(2*area)
    stiffness=area*gradients@gradients.T
    return {(i,j):-stiffness[i,j] for i in range(3) for j in range(i+1,3)},stiffness


@pytest.mark.parametrize('points',[[[0,0],[2,0],[.1,.2]],[[0,0],[10,0],[.1,.001]],[[0,0],[1,0],[0,1]]])
def test_obtuse_and_narrow_triangle_energy_operator_is_preserved(points):
    edges,matrix=triangle_edges(points);lines,certificate=export_passive_operator(range(3),edges)
    assert certificate['material_negative_resistors']==0
    assert not certificate['coefficient_clipping']
    signed=any(g<0 for g in edges.values())
    assert all(line.startswith('BFEM') if signed else line.startswith('RPEX') for line in lines)
    rng=np.random.default_rng(42)
    for voltage in rng.normal(size=(40,3)):
        energy=sum(g*(voltage[a]-voltage[b])**2 for (a,b),g in edges.items())
        assert energy==pytest.approx(voltage@matrix@voltage,rel=1e-9,abs=1e-10)
        assert energy>=-certificate['roundoff_tolerance']*np.dot(voltage,voltage)


def test_nonpassive_operator_is_refused_without_clipping():
    with pytest.raises(ValueError,match='Nonpassive'):export_passive_operator({0,1},{(0,1):-1})
    with pytest.raises(ValueError,match='size limit'):export_passive_operator(range(5),{},dense_limit=4)
    with pytest.raises(ValueError,match='Nonfinite'):export_passive_operator({0,1},{(0,1):float('nan')})


def test_multilayer_coupling_keeps_obtuse_operators_and_passive_via():
    edges,matrix=triangle_edges([[0,0],[2,0],[.1,.2]])
    combined=dict(edges);combined.update({(a+3,b+3):g for (a,b),g in edges.items()});combined[(2,5)]=3.
    lines,certificate=export_passive_operator(range(6),combined)
    assert certificate['negative_algebraic_weights']==2
    assert all(x.startswith('BFEM') for x in lines)
    assert certificate['smallest_eigenvalue']>=-certificate['roundoff_tolerance']
