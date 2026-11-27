"""GF180-style *educational* multi-finger DC device / metal resistor grid.

A transistor is represented by a specified channel resistor between adjacent,
separate M1 landing islands. This is NOT semiconductor TCAD, device extraction,
or a model of intrinsic E/J/temperature inside silicon.
"""
from collections import deque
from math import hypot, isfinite, sqrt

from peoc_toolkit_resistance import grid_from_mask, rasterize_klayout, validate_physics, MAX_NODES


def connected_islands(mask):
    coords = {(x,y) for y,row in enumerate(mask) for x,v in enumerate(row) if v}
    remaining = set(coords)
    islands = []
    while remaining:
        start = next(iter(remaining))
        component = {start}
        remaining.remove(start)
        q = deque([start])
        while q:
            x,y = q.popleft()
            for n in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if n in remaining:
                    remaining.remove(n); component.add(n); q.append(n)
        islands.append(component)
    islands.sort(key=lambda group:(sum(x for x,y in group)/len(group),sum(y for x,y in group)/len(group)))
    return islands


def edge_points(left, right):
    """Find closest source/drain metal pixels across an x-directed gate gap."""
    left_front = sorted(left, key=lambda p:-p[0])[:max(15,int(len(left)*.15))]
    right_front = sorted(right, key=lambda p:p[0])[:max(15,int(len(right)*.15))]
    return min(((a,b) for a in left_front for b in right_front), key=lambda ab:
               (ab[0][0]-ab[1][0])**2 + (ab[0][1]-ab[1][1])**2)


def auto_finger_topology(mask, source_parity=1, gate_count=None):
    """Alternating 1D finger stripes. Source=odd islands by default (D-S-D).

    Requires at least two *disconnected* M1 islands; does not guess MOSFET
    source vs drain or whether interconnect above M1 shorts multiple islands.
    """
    islands = connected_islands(mask)
    if len(islands) < 2 or len(islands) > 17:
        raise ValueError('Need 2–17 separate M1 landing islands; use an isolated transistor cell.')
    if gate_count is not None and gate_count != len(islands)-1:
        raise ValueError('Layout has {} gate/active intersections but {} adjacent metal gaps; '
                         'this 1D finger model requires one gate per gap.'.format(gate_count,len(islands)-1))
    pins = [min(c, key=lambda p:(p[0]-sum(x for x,y in c)/len(c))**2 +
                    (p[1]-sum(y for x,y in c)/len(c))**2) for c in islands]
    sources = [pins[i] for i in range(len(islands)) if i % 2 == source_parity]
    drains = [pins[i] for i in range(len(islands)) if i % 2 != source_parity]
    links = [edge_points(islands[i],islands[i+1]) for i in range(len(islands)-1)]
    return {'islands':islands, 'source_pins': sources, 'drain_pins': drains,
            'device_links':links, 'island_pins':pins, 'fingers':len(links),
            'source_island_ids':[i+1 for i in range(len(islands)) if i % 2 == source_parity],
            'drain_island_ids':[i+1 for i in range(len(islands)) if i % 2 != source_parity]}


def effective_finger_resistance(ron_at_vref, vgs, vref, vth, temp_c=20., alpha_device=0.):
    """Transparent, *user-calibrated* first-order R_on(Vgs,T), not a PDK transistor model."""
    vals = [float(v) for v in (ron_at_vref,vgs,vref,vth,temp_c,alpha_device)]
    if not all(isfinite(x) for x in vals) or vals[0] <= 0 or vals[2] <= vals[3] or vals[5] < 0:
        raise ValueError('Provide R_on > 0, Vref > Vth, nonnegative temperature coefficient.')
    r, gate, reference, threshold, temp, alpha = vals
    factor = 1. + alpha*(temp-20.)
    if factor <= 0:
        raise ValueError('Nonphysical device temperature factor.')
    if gate <= threshold:
        return float("inf")  # ideal OFF; no leakage or subthreshold model
    return r * (reference-threshold)/(gate-threshold) * factor


def _weighted_cg(nodes, neighbour, fixed, rtol=1e-9, maxiter=8000):
    free = sorted(set(nodes)-set(fixed))
    lookup = {node:i for i,node in enumerate(free)}
    n = len(free)
    diag = [sum(g for v,g in neighbour[u]) for u in free]
    rhs = [sum(g*fixed[v] for v,g in neighbour[u] if v in fixed) for u in free]
    off = [[(lookup[v],g) for v,g in neighbour[u] if v in lookup] for u in free]
    if any(d <= 0 for d in diag):
        raise ValueError('A disconnected island has no electrical boundary.')
    def mat(x):return [diag[i]*x[i]-sum(g*x[j] for j,g in off[i]) for i in range(n)]
    if not n:return dict(fixed),0
    x = [sum(fixed.values())/max(len(fixed),1)]*n
    ax = mat(x)
    residual = [rhs[i]-ax[i] for i in range(n)]
    z = [residual[i]/diag[i] for i in range(n)]
    direction = z[:]
    rz = sum(residual[i]*z[i] for i in range(n))
    base = max(sqrt(sum(v*v for v in rhs)), 1e-20)
    for iteration in range(maxiter):
        if sqrt(sum(v*v for v in residual)) <= rtol*base:
            return {**fixed,**dict(zip(free,x))},iteration
        ad = mat(direction)
        dad = sum(direction[i]*ad[i] for i in range(n))
        if dad <= 0:raise ArithmeticError('Network lost positive definiteness.')
        step = rz/dad
        x = [x[i]+step*direction[i] for i in range(n)]
        residual = [residual[i]-step*ad[i] for i in range(n)]
        z = [residual[i]/diag[i] for i in range(n)]
        rz2 = sum(residual[i]*z[i] for i in range(n))
        direction = [z[i]+(rz2/rz if rz else 0)*direction[i] for i in range(n)]
        rz = rz2
    raise ArithmeticError('Network solver did not converge; reduce mesh size.')


def solve_transistor(grid, topology, rho_ohm_m, thickness_um,
                     ron_finger_ohm, vds=0.1, temp_c=20., alpha_metal=0.004):
    """Metal sheet links + resistive channel links. D=Vds, S=0.

    Assumes all separate external D pin points are driven by the same ideal
    voltage source and all S pin points tied to an ideal ground bus.
    """
    rho0, thickness, v = validate_physics(rho_ohm_m,thickness_um,vds)
    vals=(float(ron_finger_ohm), float(temp_c), float(alpha_metal))
    if (any(not isfinite(x) for x in vals[1:]) or vals[0]<=0
            or (not isfinite(vals[0]) and vals[0]!=float('inf'))):
        raise ValueError('Invalid channel resistance or temperature.')
    rho = rho0 * (1.+vals[2]*(vals[1]-20.))
    if rho <= 0:raise ValueError('Nonphysical temperature-adjusted metal resistivity.')
    mask=grid['mask']; nodes = {(x,y) for y,row in enumerate(mask) for x,a in enumerate(row) if a}
    if len(nodes)>MAX_NODES:raise ValueError('Too many occupied mesh cells.')
    sheet_g = thickness*1e-6/rho
    neighbour={p:[] for p in nodes}
    metal_edges=[]
    for x,y in nodes:
        for v1 in ((x+1,y),(x,y+1)):
            if v1 in nodes:
                neighbour[(x,y)].append((v1,sheet_g));neighbour[v1].append(((x,y),sheet_g))
                metal_edges.append(((x,y),v1,sheet_g))
    # Guard against an outer pad being left unconnected yet held at D by the
    # ideal bus. Such a configuration can otherwise return a plausible but
    # physically misleading result.
    for island in topology['islands']:
        if not any(a in island or b in island for a,b in topology['device_links']):
            raise ValueError('Unconnected metal island: no modeled channel bridge.')
    if vals[0] == float('inf'):
        # Explicit ideal switch-OFF: isolated source/drain metal islands are
        # equipotential with their own bus. No semiconductor leakage assumed.
        potentials = {}
        for island, pin in zip(topology['islands'], topology['island_pins']):
            for node in island:
                potentials[node] = v if pin in topology['drain_pins'] else 0.
        zeros={node:0. for node in nodes}
        return {'schema':1,'model':'ideal OFF channel + distributed Metal1 (no leakage)',
                'assumptions':['Ideal OFF: no channel conduction or leakage.'],
                'resistance_ohm':float('inf'), 'device_only_parallel_ohm':float('inf'),
                'total_current_A':0.,'vds_V':v,'metal_power_W':0.,
                'device_power_W':0.,'total_power_W':0.,'power_IV_W':0.,
                'rho_effective_ohm_m':rho,'r_on_each_finger_ohm':float('inf'),
                'fingers':topology['fingers'],'drain_island_ids':topology['drain_island_ids'],
                'source_island_ids':topology['source_island_ids'],
                'metal_islands':len(topology['islands']),'iterations':0,
                'nodes':len(nodes),'step_um':grid['step_um'],'origin_um':grid['origin_um'],
                'mask':mask,'volts':potentials,'jmap':zeros,
                'jvectors':{node:(0.,0.) for node in nodes},'emap':zeros,
                'device_links':topology['device_links'],'drain_pins':topology['drain_pins'],
                'source_pins':topology['source_pins']}
    ch_g=1./vals[0]
    for a,b in topology['device_links']:
        if a not in nodes or b not in nodes:raise ValueError('Device bridge endpoint outside conductor.')
        if a==b:raise ValueError('Zero-length channel bridge.')
        neighbour[a].append((b,ch_g));neighbour[b].append((a,ch_g))
    drain = set(topology['drain_pins']); source = set(topology['source_pins'])
    if not drain or not source or drain & source:raise ValueError('Invalid D/S terminal assignment.')
    fixed={p:v for p in drain};fixed.update({p:0. for p in source})
    # Each metal island must connect to an external bus or to a channel.
    reached=set(fixed); todo=deque(fixed)
    while todo:
        for q,g in neighbour[todo.popleft()]:
            if q not in reached:reached.add(q);todo.append(q)
    if reached != nodes:raise ValueError('Unconnected metal island; inspect contact topology.')
    volts,iterations = _weighted_cg(nodes,neighbour,fixed)
    total_I=sum(g*(volts[p]-volts[q]) for p in drain for q,g in neighbour[p] if q not in drain)
    pmetal=sum(g*(volts[a]-volts[b])**2 for a,b,g in metal_edges)
    pdev=sum(ch_g*(volts[a]-volts[b])**2 for a,b in topology['device_links'])
    if total_I<=0:raise ValueError('No DC current through device network.')
    jmap={}; jvectors={}; emap={}
    spacing=grid['step_um']*1e-6
    for x,y in nodes:
        p=(x,y)
        def derivative(a,b):
            if a in volts and b in volts:return (volts[a]-volts[b])/(2*spacing)
            if a in volts:return (volts[a]-volts[p])/spacing
            if b in volts:return (volts[p]-volts[b])/spacing
            return 0.
        ex=-derivative((x+1,y),(x-1,y))
        ey=-derivative((x,y+1),(x,y-1))
        emap[p]=hypot(ex,ey)
        jvectors[p]=(ex/rho,ey/rho)
        jmap[p]=hypot(*jvectors[p])
    return {'schema':1,'model':'single-layer M1 distributed sheet + one resistor per finger',
            'assumptions':['D and S pin sets have ideal external equipotential buses.',
                           'Channel is lumped per finger; semiconductor fields not simulated.',
                           '2D metal sheet J is thickness-averaged; no vias/contact resistance.',
                           'Temperature is imposed, not solved; mesh convergence necessary.'],
            'resistance_ohm':v/total_I,'device_only_parallel_ohm':vals[0]/topology['fingers'],
            'total_current_A':total_I,'vds_V':v,'metal_power_W':pmetal,'device_power_W':pdev,
            'total_power_W':pmetal+pdev,'power_IV_W':total_I*v,'rho_effective_ohm_m':rho,
            'r_on_each_finger_ohm':vals[0],'fingers':topology['fingers'],
            'drain_island_ids':topology['drain_island_ids'],
            'source_island_ids':topology['source_island_ids'],
            'metal_islands':len(topology['islands']), 'iterations':iterations,
            'nodes':len(nodes),'step_um':grid['step_um'],'origin_um':grid['origin_um'],
            'mask':mask,'volts':volts,'jmap':jmap,'jvectors':jvectors,'emap':emap,
            'device_links':topology['device_links'], 'drain_pins':topology['drain_pins'],
            'source_pins':topology['source_pins']}


def inspect_mos_pcell(db, layout, cell, metal_id='34/0', active_id='22/0',
                      gate_id='30/0', contact_id='33/0', nplus_id='32/0'):
    """Verify that metal-contact-active and gate-active masks overlap.

    Does NOT assign S/D polarity or guarantee LVS/valid transistor model.
    """
    found={}
    for idx in layout.layer_indexes():
        info=layout.get_info(idx);found[f'{int(info.layer)}/{int(info.datatype)}']=idx
    required=[metal_id,active_id,gate_id,contact_id,nplus_id]
    missing=[s for s in required if s not in found or cell.begin_shapes_rec(found[s]).at_end()]
    if missing:raise ValueError('Missing device masks: '+', '.join(missing))
    regions={s:db.Region(cell.begin_shapes_rec(found[s])) for s in required}
    if (regions[nplus_id] & regions[active_id]).area()<=0:
        raise ValueError('No Nplus/COMP overlap. The NMOS doping mask was not verified.')
    if (regions[metal_id] & regions[contact_id] & regions[active_id]).area()<=0:
        raise ValueError('No overlapping Metal1/Contact/Active geometries; cannot verify landing pads.')
    gates = regions[gate_id] & regions[active_id]
    count=sum(1 for _ in gates.each())
    if count<1:raise ValueError('No gate/active crossing. This is not a recognized MOS layout.')
    return {'gate_fingers':count, 'contact_metal_active':True,'nplus_active':True,'technology':'GF180-compatible masks'}


def export_device_result(result, output_dir, stem='PEoC_MOS_DC'):
    """Export a human-readable results summary and XY field values (no KLayout dependency)."""
    import csv
    import json
    from pathlib import Path
    target=Path(output_dir)
    target.mkdir(parents=True,exist_ok=True)
    summary={key:value for key,value in result.items() if key not in
             ('mask','volts','jmap','jvectors','emap','device_links','source_pins','drain_pins')}
    def clean(value):
        if isinstance(value,float) and not isfinite(value):
            return 'Infinity' if value>0 else '-Infinity'
        if isinstance(value,(tuple,list)):
            return [clean(x) for x in value]
        if isinstance(value,dict):
            return {k:clean(v) for k,v in value.items()}
        return value
    jsonpath=target/(stem+'.json')
    jsonpath.write_text(json.dumps(clean(summary),indent=2,allow_nan=False)+'\n',encoding='utf-8')
    csvpath=target/(stem+'_field.csv')
    with csvpath.open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['x_um','y_um','V','Jx_A_per_m2','Jy_A_per_m2',
                         'J_A_per_m2','Ex_V_per_m','Ey_V_per_m','E_V_per_m'])
        ox,oy=result['origin_um'];step=result['step_um']
        # E points in the same direction as J in homogeneous metal (J=sigma E).
        rho=result['rho_effective_ohm_m']
        for (x,y),v in sorted(result['volts'].items()):
            jx,jy=result['jvectors'][(x,y)]
            writer.writerow([ox+(x+.5)*step,oy+(y+.5)*step,v,jx,jy,
                             result['jmap'][(x,y)],rho*jx,rho*jy,result['emap'][(x,y)]])
    return jsonpath,csvpath
