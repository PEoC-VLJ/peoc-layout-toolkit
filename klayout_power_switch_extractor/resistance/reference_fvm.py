"""Independent Cartesian finite-volume reference with stair-step boundaries.

This constructs no FEM triangles or cotangent edges. Cell-centre membership is
tested with KLayout, and the resulting sparse system is solved directly. Oblique
boundaries and contact pads have O(h) geometry error: refine this reference too.
Explicit numerical benchmark only; not an alternative extraction fallback.
"""
import math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from ..geometry.contact_footprints import region, QUANTUM_UM
from ..geometry.mesh import pya as db


def solve_reference(outer,source,drain,*,holes=(),spacing_um=.1,sheet_rho=1.,voltage_v=1.):
    if any(not math.isfinite(v) or v<=0 for v in (spacing_um,sheet_rho,voltage_v)):
        raise ValueError('Positive finite spacing, sheet resistance and voltage required')
    metal_region=region(outer,holes);source_region=region(source.polygon,source.holes);drain_region=region(drain.polygon,drain.holes)
    polygons=[p.dup() for p in metal_region.each()]
    src=[p.dup() for p in source_region.each()];dst=[p.dup() for p in drain_region.each()]
    xs,ys=zip(*outer);xmin,ymin=min(xs),min(ys)
    nx,ny=math.ceil((max(xs)-xmin)/spacing_um),math.ceil((max(ys)-ymin)/spacing_um)
    if nx*ny>250000:raise ValueError('Reference grid exceeds 250000 cells')
    cells={};fixed={}
    for i in range(nx):
        for j in range(ny):
            x,y=xmin+(i+.5)*spacing_um,ymin+(j+.5)*spacing_um
            p=db.Point(round(x/QUANTUM_UM),round(y/QUANTUM_UM))
            if not any(poly.inside(p) for poly in polygons):continue
            key=(i,j);cells[key]=(x,y)
            s=any(poly.inside(p) for poly in src);d=any(poly.inside(p) for poly in dst)
            if s and d:raise ValueError('SHORT: reference contact cells overlap')
            if s:fixed[key]=0.
            if d:fixed[key]=voltage_v
    if not any(v==0 for v in fixed.values()) or not any(v==voltage_v for v in fixed.values()):
        raise ValueError('Reference contact unresolved: refine independent grid')
    adjacent={key:[p for p in ((key[0]-1,key[1]),(key[0]+1,key[1]),(key[0],key[1]-1),(key[0],key[1]+1)) if p in cells] for key in cells}
    reached={p for p,v in fixed.items() if v==0};stack=list(reached)
    while stack:
        for p in adjacent[stack.pop()]:
            if p not in reached:reached.add(p);stack.append(p)
    if not any(p in reached for p,v in fixed.items() if v==voltage_v):
        return dict(status='OPEN',resistance_ohm=math.inf,classification='constructed_fvm_reference')
    unknown={p:i for i,p in enumerate(sorted(reached)) if p not in fixed}
    # Re-index after filtering fixed cells.
    unknown={p:i for i,p in enumerate(unknown)}
    rows=[];cols=[];data=[];rhs=np.zeros(len(unknown));g=1/sheet_rho
    for p,i in unknown.items():
        rows.append(i);cols.append(i);data.append(len(adjacent[p])*g)
        for q in adjacent[p]:
            if q in fixed:rhs[i]+=g*fixed[q]
            else:rows.append(i);cols.append(unknown[q]);data.append(-g)
    solution=spsolve(coo_matrix((data,(rows,cols)),shape=(len(unknown),len(unknown))).tocsr(),rhs) if unknown else []
    values={p:v for p,v in fixed.items() if p in reached}
    values.update({p:float(solution[i]) for p,i in unknown.items()})
    currents={p:sum(g*(values[p]-values[q]) for q in adjacent[p]) for p in reached}
    current=sum(currents[p] for p in values if fixed.get(p)==voltage_v)
    power=sum(g*(values[p]-values[q])**2 for p in reached for q in adjacent[p])/2
    residual=max((abs(currents[p]) for p in unknown),default=0.)
    residual=max(residual,abs(current+sum(currents[p] for p in values if fixed.get(p)==0)))
    return dict(status='CONNECTED_PASSIVE',resistance_ohm=voltage_v/current,current_a=current,power_w=power,
        kcl_relative_error=residual/current,power_relative_error=abs(power-voltage_v*current)/(voltage_v*current),
        spacing_um=spacing_um,cell_count=len(reached),positions_um=[cells[p] for p in sorted(reached)],
        potential_v=[values[p] for p in sorted(reached)],classification='constructed_cartesian_fvm_reference_not_experimental')
