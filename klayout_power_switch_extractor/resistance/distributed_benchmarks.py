"""Constructed rectangular/trapezoidal/triangular sheets; independent FVM checks.

No experimental correlation is inferred. Run with --output to retain all meshes,
potential distributions, independent-grid results and unchanged geometry hashes.
"""
from pathlib import Path
import argparse
import hashlib
import json
from ..geometry.mesh import pya as db
from ..geometry.physical_layout import extract_geometry
from .physical_network import Electrode,build_network,solve_network
from .reference_fvm import solve_reference

SHAPES={'rectangle':((0,0),(10,0),(10,6),(0,6)),
        'trapezoid':((0,0),(10,0),(10,2),(0,6)),
        'triangle':((0,0),(10,0),(0,6))}


def patch(x,terminal):
    return Electrode('1/0',((x,.5),(x+.4,.5),(x+.4,1.1),(x,1.1)),terminal)


def fixture(outer):
    ly=db.Layout();ly.dbu=.001;cell=ly.create_cell('CONSTRUCTED_REFERENCE_NOT_EXPERIMENT')
    cell.shapes(ly.layer(1,0)).insert(db.DPolygon([db.DPoint(*p) for p in outer]).to_itype(ly.dbu))
    return ly


def run_cases(meshes=(.5,.25,.125,.0625),reference_steps=(.1,.05,.025),fixture_dir=None):
    results=[]
    for name,outer in SHAPES.items():
        ly=fixture(outer);snap=extract_geometry(ly,['1/0']);geometry_sha=snap.provenance['geometry_sha256']
        if fixture_dir:
            path=Path(fixture_dir)/f'{name}_constructed.gds';path.parent.mkdir(parents=True,exist_ok=True)
            options=db.SaveLayoutOptions();options.gds2_write_timestamps=False
            ly.write(str(path),options)
            gds_sha=hashlib.sha256(path.read_bytes()).hexdigest()
        else:gds_sha=None
        for position,x in [('near',3.),('far',7.)]:
            source,drain=patch(.2,'S'),patch(x,'D')
            case=dict(shape=name,contact_position=position,outer_um=outer,source=source.__dict__,drain=drain.__dict__,
                geometry_sha256=geometry_sha,gds_sha256=gds_sha,sheet_rho_ohm_sq=1.,voltage_v=1.,fem=[],fvm=[])
            for h in meshes:
                network=build_network(snap,{'layers':{'1/0':1.}},source,drain,h);result=solve_network(network)
                mesh=next(iter(network.meshes.values()))
                row=dict(mesh_target_um=h,resistance_ohm=result.passive_resistance_ohm,
                    kcl_relative_error=result.kcl_relative_error,power_relative_error=result.power_relative_error,
                    node_count=mesh.node_count,area_um2=mesh.provenance['area_um2'])
                if h==meshes[-1]:
                    # Original mesh nodes map through contracted Dirichlet patches.
                    from ..geometry.mesh import point_in_polygon_with_holes
                    potentials=[]
                    for i,(px,py) in enumerate(mesh.nodes):
                        if point_in_polygon_with_holes(px,py,source.polygon,source.holes):v=0.
                        elif point_in_polygon_with_holes(px,py,drain.polygon,drain.holes):v=1.
                        else:v=result.voltages.get(i)
                        if v is None:raise ArithmeticError('Unmapped physical mesh node')
                        potentials.append(v)
                    row.update(nodes_um=mesh.nodes.tolist(),triangles=mesh.triangles.tolist(),potential_v=potentials,
                               min_potential_v=min(potentials),max_potential_v=max(potentials))
                case['fem'].append(row)
            for h in reference_steps:
                reference=solve_reference(outer,source,drain,spacing_um=h)
                if h!=reference_steps[-1]:
                    reference.pop('positions_um');reference.pop('potential_v')
                case['fvm'].append(reference)
            case['last_fem_increment_relative']=abs(case['fem'][-1]['resistance_ohm']-case['fem'][-2]['resistance_ohm'])/case['fem'][-1]['resistance_ohm'] if len(meshes)>1 else None
            case['fem_fvm_difference_relative']=abs(case['fem'][-1]['resistance_ohm']-case['fvm'][-1]['resistance_ohm'])/case['fvm'][-1]['resistance_ohm']
            assert extract_geometry(ly,['1/0']).provenance['geometry_sha256']==geometry_sha
            results.append(case)
    return dict(classification='constructed_numerical_validation_not_experimental',cases=results,
        independent_method='Cartesian cell-centred finite volume, stair-step boundary, direct sparse solve',
        limitations=['Refine both algorithms: neither last mesh is exact','Ideal equipotential patches','No MOS, no calibrated silicon prediction'])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--fixture-dir');args=parser.parse_args()
    Path(args.output).write_text(json.dumps(run_cases(fixture_dir=args.fixture_dir),indent=2),encoding='utf8')


if __name__=='__main__':main()
