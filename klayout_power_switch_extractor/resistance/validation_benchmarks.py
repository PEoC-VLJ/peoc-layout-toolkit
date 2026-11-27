"""Reproducible, explicitly constructed solver benchmarks; not device extraction.

python -m klayout_power_switch_extractor.resistance.validation_benchmarks --output results.json
"""
from pathlib import Path
import argparse
import hashlib
import json
from ..geometry.mesh import pya as db
from ..geometry.physical_layout import extract_geometry
from .physical_network import Electrode, build_network, solve_network


def rectangle(layer, box, terminal):
    x,y,xx,yy=box
    return Electrode(layer,((x,y),(xx,y),(xx,yy),(x,yy)),terminal)


def make_layout(boxes):
    ly=db.Layout();ly.dbu=.001;cell=ly.create_cell('EXPLICIT_NUMERICAL_BENCHMARK')
    for lid,box in boxes:
        layer,dt=map(int,lid.split('/'))
        cell.shapes(ly.layer(layer,dt)).insert(db.DBox(*box).to_itype(ly.dbu))
    return ly


def solve_record(layout,electrical,s,d,step):
    snapshot=extract_geometry(layout,electrical['layers'],[r['cut'] for r in electrical.get('bridges',[])])
    network=build_network(snapshot,electrical,s,d,step);result=solve_network(network)
    return dict(mesh_target_um=step,resistance_ohm=result.passive_resistance_ohm,
        nodes=sum(m.node_count for m in network.meshes.values()),kcl_relative_error=result.kcl_relative_error,
        power_relative_error=result.power_relative_error,geometry_sha256=snapshot.provenance['geometry_sha256'])


def run_benchmarks():
    sheet=make_layout([('1/0',(0,0,10,2))]);e={'layers':{'1/0':1}}
    s=rectangle('1/0',(0,0,.2,2),'S');contacts=[];local=[]
    for x in (4.8,9.8):
        for h in (.5,.25,.125):
            row=solve_record(sheet,e,s,rectangle('1/0',(x,0,x+.2,2),'D'),h)
            row.update(contact_x_um=x,analytic_resistance_ohm=(x-.2)/2)
            contacts.append(row)
        for h in (.5,.25,.125,.0625):
            row=solve_record(sheet,e,s,rectangle('1/0',(x,.75,x+.2,1.25),'D'),h)
            row.update(contact_x_um=x);local.append(row)
    via=make_layout([('1/0',(0,0,10,2)),('2/0',(0,0,10,2)),('3/0',(4.923,.913,5.083,1.073))])
    config={'layers':{'1/0':.1,'2/0':.1},'bridges':[dict(cut='3/0',lower='1/0',upper='2/0',resistance_ohm_per_cut=1)]}
    vias=[solve_record(via,config,rectangle('1/0',(0,0,.2,2),'S'),rectangle('2/0',(9.8,0,10,2),'D'),h) for h in (.5,.25,.125,.0625)]
    return dict(classification='constructed_analytic_and_numerical_benchmarks_not_silicon_validation',
        analytic_contact_position=contacts,local_pad_position=local,subgrid_via=vias,
        assumptions=['Ideal equipotential contact/cut patches','Explicit constant sheet/cut parameters','No MOS model'])


def audit_experimental_gds(path):
    """Describe actual Metal2/Via1 geometry without guessing D/S identification."""
    path=Path(path);ly=db.Layout();ly.read(str(path));cell=ly.top_cell()
    def reg(l,d):
        idx=ly.find_layer(l,d)
        return db.Region(cell.begin_shapes_rec(idx)) if idx is not None else db.Region()
    vias=list(reg(19,0).each());islands=[]
    for i,poly in enumerate(reg(10,0).merged().each()):
        hits=[j for j,via in enumerate(vias) if not (db.Region(poly)&db.Region(via)).is_empty()]
        islands.append(dict(index=i,bbox_um=str(poly.bbox().to_dtype(ly.dbu)),via1_overlap_count=len(hits),via_indices=hits))
    return dict(path=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),dbu_um=ly.dbu,
        top_cell=cell.name,via1_cut_count=len(vias),metal2_islands=islands,
        source_drain_assignment='Not inferred: explicit user-selected ports required',
        three_added_source_vias_variant='Not separately identified; supplied path has original fixture hash',
        intrinsic_transistor_ron_ohm=None,terminal_ron_ohm=None)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True)
    parser.add_argument('--gds');args=parser.parse_args()
    result=run_benchmarks()
    if args.gds:result['experimental_gds']=audit_experimental_gds(args.gds)
    Path(args.output).write_text(json.dumps(result,indent=2),encoding='utf8')


if __name__=='__main__':main()
