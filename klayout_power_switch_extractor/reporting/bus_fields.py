"""Physical FEM fields, per-cut currents and positive triangle energy integration."""
from pathlib import Path
import csv,json,math
import numpy as np


def write_bus_fields(network,raw,output_dir):
    out=Path(output_dir);fields=[];layers={};tri_rows=[]
    for pid,mesh in network.meshes.items():
        xy=np.asarray(mesh.nodes);tri=np.asarray(mesh.triangles,dtype=int);maps=network.mesh_node_map[pid]
        voltage=np.array([raw[f'v(n{n})'] for n in maps]);a,b,c=(xy[tri[:,i]] for i in range(3));v=voltage[tri]
        area2=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0]);area=area2/2
        gx=(v[:,0]*(b[:,1]-c[:,1])+v[:,1]*(c[:,1]-a[:,1])+v[:,2]*(a[:,1]-b[:,1]))/area2
        gy=(v[:,0]*(c[:,0]-b[:,0])+v[:,1]*(a[:,0]-c[:,0])+v[:,2]*(b[:,0]-a[:,0]))/area2
        rho=mesh.sheet_rho;jx=-gx/rho;jy=-gy/rho;power=area*(gx*gx+gy*gy)/rho;layer=mesh.provenance['layer']
        layers[layer]=layers.get(layer,0.)+float(power.sum());center=(a+b+c)/3
        fields.append(dict(polygon_id=pid,layer=layer,nodes_um=xy.tolist(),triangles=tri.tolist(),potential_v=voltage.tolist(),
            outer_um=mesh.outer_boundary,holes_um=mesh.holes,
            sheet_current_x_a_per_um=jx.tolist(),sheet_current_y_a_per_um=jy.tolist(),triangle_power_w=power.tolist(),sheet_resistance_ohm_sq=rho))
        tri_rows.extend([pid,layer,i,*center[i],jx[i],jy[i],power[i]] for i in range(len(tri)))
    vias=[]
    for cut in network.provenance.get('via_branches',[]):
        delta=raw[f'v(n{cut["lower_node"]})']-raw[f'v(n{cut["upper_node"]})'];g=cut['conductance_s']
        vias.append({**cut,'voltage_drop_v':delta,'current_a':g*delta,'power_w':g*delta*delta})
    sections=[]
    for f in fields:
        if f['layer']!='10/0':continue
        ys=[p[1] for p in f['nodes_um']]
        for fraction in [.1,.3,.5,.7,.9]:
            y=min(ys)+(max(ys)-min(ys))*fraction;current=0.
            for i,triangle in enumerate(f['triangles']):
                points=[f['nodes_um'][n] for n in triangle];intersections=[]
                for p,q in zip(points,points[1:]+points[:1]):
                    if min(p[1],q[1])<=y<max(p[1],q[1]):intersections.append(p[0]+(q[0]-p[0])*(y-p[1])/(q[1]-p[1]))
                if len(intersections)==2:current+=abs(intersections[1]-intersections[0])*f['sheet_current_y_a_per_um'][i]
            sections.append(dict(polygon_id=f['polygon_id'],layer=f['layer'],section_y_um=y,oriented_current_a_toward_positive_y=current,
                interpretation='piecewise FEM sheet-current line integral; spatial convergence required'))
    with (out/'bus_sections.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(sections[0]) if sections else ['polygon_id']);writer.writeheader();writer.writerows(sections)
    (out/'bus_fields.json').write_text(json.dumps(dict(fields=fields,via_currents=vias,section_currents=sections,layer_power_w=layers,
        total_integrated_pex_power_w=sum(layers.values())+sum(v['power_w'] for v in vias)),indent=2),encoding='utf8')
    with (out/'triangle_fields.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['polygon_id','layer','triangle','x_um','y_um','sheet_current_x_A_per_um','sheet_current_y_A_per_um','power_W']);writer.writerows(tri_rows)
    with (out/'via_currents.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(vias[0]) if vias else ['cut_id']);writer.writeheader();writer.writerows(vias)
    return dict(layer_power_w=layers,via_power_w=sum(v['power_w'] for v in vias),via_count=len(vias),
        integrated_pex_power_w=sum(layers.values())+sum(v['power_w'] for v in vias))
