"""Extract a shared-coordinate *illustrative* layer stack from the actual KLayout cell.

Each layout layer is sampled onto one common 2D grid. No conduction is
inferred from graphical overlap and no semiconductor 3D PDE is solved.
"""
import math

KINDS = {'well', 'active', 'poly', 'contact', 'metal', 'via', 'implant'}


def stack_specs(profile, populated_keys):
    """Return physical-geometry display layers, excluding mask/marker types."""
    layers = profile.get('layers', {})
    out=[]
    for key, details in layers.items():
        if key not in populated_keys or not isinstance(details,dict):
            continue
        kind = str(details.get('kind','')).lower()
        if kind not in KINDS:
            continue
        try:
            start=float(details['z_start_um'])
            height=float(details.get('height_um',
                           float(details['z_top_um'])-start if 'z_top_um' in details else 0))
        except (ValueError,TypeError,KeyError):
            continue
        if height <= 0 or not math.isfinite(height+start):
            continue
        out.append({'key':key,'name':str(details.get('name',key)), 'kind':kind,
                    'z0':start,'z1':start+height,'color':str(details.get('color','0x777777'))})
    return sorted(out,key=lambda x:(x['z0'],x['z1']))


def extract_cell_stack(db,layout,cell,profile,limit=38):
    """Return layer rasters with a COMMON bbox and spatial sampling.

    Requires KLayout Region.area(Box) and database-unit geometry. Sampling is
    schematic, with threshold 8%; narrow features may vanish or grow.
    """
    indexes={}
    for idx in layout.layer_indexes():
        info=layout.get_info(idx)
        key=f'{int(info.layer)}/{int(info.datatype)}'
        if not cell.begin_shapes_rec(idx).at_end():indexes[key]=idx
    specs=stack_specs(profile,set(indexes))
    if not specs:raise ValueError('No displayable mapped layers in active cell.')
    regions={spec['key']:db.Region(cell.begin_shapes_rec(indexes[spec['key']])) for spec in specs}
    left=min(r.bbox().left for r in regions.values())
    right=max(r.bbox().right for r in regions.values())
    bottom=min(r.bbox().bottom for r in regions.values())
    top=max(r.bbox().top for r in regions.values())
    width=right-left;height=top-bottom
    if width<=0 or height<=0:raise ValueError('No 2D area for 3D view.')
    step=max(1,int(math.ceil(max(width,height)/max(12,min(80,int(limit))))))
    nx=int(math.ceil(width/step));ny=int(math.ceil(height/step))
    for spec in specs:
        reg=regions[spec['key']]
        voxels=[]
        for y in range(ny):
            by=bottom+y*step
            for x in range(nx):
                bx=left+x*step
                if reg.area(db.Box(bx,by,bx+step,by+step))>=step*step*0.08:
                    voxels.append((x,y))
        spec['cells']=voxels
    dbu=float(layout.dbu)
    return {'layers':specs,'nx':nx,'ny':ny,
            'step_um':step*dbu,'origin_um':(left*dbu,bottom*dbu),
            'source_cell':str(cell.name),
            'notice':'Mask rasterization + illustrative Z; fields solved only on Metal1.'}


def projected_field_lookup(solution, stack, field):
    """Map display-grid x,y to nearest solved sheet-grid x,y by physical XY."""
    if not solution:return {}
    if field=='j':data=solution.get('jmap',{})
    elif field=='v':data=solution.get('volts',{})
    else:data=solution.get('emap',{})
    if not data:return {}
    result={}
    try:
        gx0,gy0=solution['origin_um'];step=float(solution.get('pixel_um',solution.get('step_um')))
    except (ValueError,TypeError,KeyError):
        # Older result layouts may lack origin_um: use provided Metal1 grid.
        return {}
    ox,oy=stack['origin_um'];s=stack['step_um']
    for spec in stack['layers']:
        if spec['kind']!='metal':continue
        for x,y in spec['cells']:
            i=int(round((ox+(x+0.5)*s-gx0)/step-.5))
            j=int(round((oy+(y+0.5)*s-gy0)/step-.5))
            if (i,j) in data:result[(spec['key'],x,y)]=float(data[(i,j)])
    return result


def exposed_tile_edges(occupancy, x, y):
    """External 2D polygon edges; internal tile seams must not be extruded."""
    edges=[]
    if (x+1,y) not in occupancy: edges.append('right')
    if (x-1,y) not in occupancy: edges.append('left')
    if (x,y+1) not in occupancy: edges.append('top')
    if (x,y-1) not in occupancy: edges.append('bottom')
    return tuple(edges)
