# FROZEN COPY of klayout_power_switch_extractor/geometry/conforming.py at sa004-implementation (54afc65).
# Test-only reference for the SA-005 mesher-equivalence test (Test B). Not used by production code.
"""Conforming Delaunay by boundary segment recovery; no centroid-only shortcut.

All requested boundary segments must be triangulation edges before classifying
faces. Missing segments are bisected (including hole boundaries). If recovery or
area coverage fails, the input is refused rather than replacing its geometry.
"""
from __future__ import annotations
import math


def signed_area(points):
    return 0.5 * sum(x*y2-x2*y for (x,y),(x2,y2) in zip(points, points[1:]+points[:1]))


def triangulate(outer, holes, step, interior=True, refinement_regions=()):
    import numpy as np
    from scipy.spatial import Delaunay
    from klayout_power_switch_extractor.geometry.mesh import sample_polygon_boundary, point_in_polygon_with_holes
    rings = [sample_polygon_boundary(r, step) for r in [outer]+list(holes)]
    points = []; lookup = {}
    def node(p):
        key = tuple(round(float(v), 12) for v in p)
        if key not in lookup:
            lookup[key] = len(points); points.append(key)
        return lookup[key]
    constraints = []
    for ring in rings:
        ids = [node(p) for p in ring]
        constraints.extend((a,b) for a,b in zip(ids,ids[1:]+ids[:1]) if a != b)
    domain_constraints=list(constraints)
    # Recover ideal landing union contours as true internal mesh edges. Merely
    # clamping sampled points can bias resistance and break translation symmetry.
    if refinement_regions:
        from klayout_power_switch_extractor.geometry.contact_footprints import region, QUANTUM_UM
        from klayout_power_switch_extractor.geometry.mesh import pya as db, extract_polygon_coordinates
        features=db.Region();local_steps=[]
        for hull,voids in refinement_regions:
            features |= region(hull,voids)
            xs,ys=zip(*hull)
            local_steps.append(min(step/4,(max(xs)-min(xs))/4,(max(ys)-min(ys))/4))
        features.merge()
        local_step=min(local_steps)
        if local_step<=0:raise ValueError('Degenerate refinement footprint')
        for poly in features.each():
            hull,voids=extract_polygon_coordinates(poly,QUANTUM_UM)
            for ring in [hull]+voids:
                ids=[node(p) for p in sample_polygon_boundary(ring,local_step)]
                constraints.extend((a,b) for a,b in zip(ids,ids[1:]+ids[:1]) if a!=b)
    # Seed each feature interior locally; the rest keeps its global spacing.
    for hull, voids in refinement_regions:
        xs, ys = zip(*hull)
        width, height = max(xs)-min(xs), max(ys)-min(ys)
        local_step = min(step/4, width/4, height/4)
        if local_step <= 0: raise ValueError('Degenerate refinement footprint')
        nx, ny = math.ceil(width/local_step), math.ceil(height/local_step)
        if nx*ny > 200000: raise ValueError('Local refinement exceeds mesh limit')
        candidates = [p for ring in [hull]+list(voids) for p in sample_polygon_boundary(ring,local_step)]
        candidates += [(min(xs)+width*i/nx,min(ys)+height*j/ny)
                       for i in range(nx+1) for j in range(ny+1)]
        for p in candidates:
            if point_in_polygon_with_holes(*p,outer,holes) and point_in_polygon_with_holes(*p,hull,voids): node(p)
    # Split contour constraints at feature seeds that lie on them. This avoids
    # collinear T-junctions during recovery (including contacts touching edges).
    coords=np.asarray(points,dtype=float)
    split={};domains=set(domain_constraints)
    for a,b in constraints:
        delta=coords[b]-coords[a];relative=coords-coords[a]
        length2=float(np.dot(delta,delta));t=relative@delta/length2
        cross=relative[:,0]*delta[1]-relative[:,1]*delta[0]
        ids=np.flatnonzero((t>=-1e-12)&(t<=1+1e-12)&(np.abs(cross)<=1e-12*max(1.,math.sqrt(length2))))
        ids=ids[np.argsort(t[ids])].tolist()
        for u,v in zip(ids,ids[1:]):
            key=tuple(sorted((u,v)));split[key]=split.get(key,False) or (a,b) in domains
    constraints=list(split)
    boundary={edge for edge,is_domain in split.items() if is_domain}
    if interior:
        xs,ys = zip(*outer)
        nx=max(1,math.ceil((max(xs)-min(xs))/step)); ny=max(1,math.ceil((max(ys)-min(ys))/step))
        if nx*ny > 200000: raise ValueError('Mesh exceeds 200000 candidate points; coarsen mesh')
        for i in range(1,nx):
            for j in range(1,ny):
                p=(min(xs)+(max(xs)-min(xs))*i/nx,min(ys)+(max(ys)-min(ys))*j/ny)
                # Interior grid points on an existing contour must not split a
                # constraint implicitly; otherwise midpoint recovery can stall.
                on_boundary=False
                for a,b in constraints:
                    x,y=points[a];xx,yy=points[b]
                    cross=(p[0]-x)*(yy-y)-(p[1]-y)*(xx-x)
                    if abs(cross)<=1e-10*max(1,math.hypot(xx-x,yy-y)) and min(x,xx)-1e-10<=p[0]<=max(x,xx)+1e-10 and min(y,yy)-1e-10<=p[1]<=max(y,yy)+1e-10:
                        on_boundary=True;break
                if not on_boundary and point_in_polygon_with_holes(*p,outer,holes): node(p)
    for iteration in range(32):
        if len(points)>200000: raise ValueError('Boundary recovery exceeds mesh limit')
        coords=np.asarray(points,dtype=float)
        tri=Delaunay(coords)
        edges={tuple(sorted((int(t[k]),int(t[(k+1)%3])))) for t in tri.simplices for k in range(3)}
        missing=[(a,b) for a,b in constraints if tuple(sorted((a,b))) not in edges]
        if not missing: break
        missing=set(missing); refined=[];new_boundary=set()
        for a,b in constraints:
            if (a,b) in missing:
                mid=node(((points[a][0]+points[b][0])/2,(points[a][1]+points[b][1])/2))
                if mid in (a,b): raise ValueError('Boundary segment below coordinate precision')
                refined.extend([(a,mid),(mid,b)])
                if (a,b) in boundary:new_boundary.update([(a,mid),(mid,b)])
            else:
                refined.append((a,b))
                if (a,b) in boundary:new_boundary.add((a,b))
        constraints=refined
        boundary=new_boundary
    else: raise ValueError('Cannot recover all polygon/hole contours; geometry refused')
    kept=[]
    for t in tri.simplices:
        center=coords[t].mean(axis=0)
        if point_in_polygon_with_holes(*center,outer,holes):
            a,b,c=map(int,t)
            cross=float(np.linalg.det(np.array([coords[b]-coords[a],coords[c]-coords[a]])))
            extent=max(float(np.linalg.norm(coords[u]-coords[v])) for u,v in ((a,b),(b,c),(c,a)))
            # Rounded collinear contour samples may make Qhull return a sliver
            # lying on the physical boundary. It has no resolved area and must
            # not become an extra adjacent face. Coverage/incidence checks below
            # still reject any missing physical area or broken feature contour.
            coordinate_error=max(1e-12,32*np.finfo(float).eps*float(np.max(np.abs(coords[t]))))
            if abs(cross)<=8*coordinate_error*extent:continue
            kept.append((a,b,c) if cross>0 else (a,c,b))
    if not kept: raise ValueError('Empty mesh domain')
    used=sorted({i for t in kept for i in t}); remap={v:i for i,v in enumerate(used)}
    nodes=coords[used]; triangles=np.asarray([[remap[i] for i in t] for t in kept],dtype=np.int32)
    area=sum(abs(signed_area([tuple(nodes[i]) for i in t])) for t in triangles)
    expected=abs(signed_area(outer))-sum(abs(signed_area(h)) for h in holes)
    if expected<=0 or not math.isclose(area,expected,rel_tol=1e-9,abs_tol=1e-10):
        raise ValueError(f'Mesh domain coverage failed: {area} vs {expected} um2')
    # Each contour edge must survive and bound exactly one retained triangle.
    counts={}
    for t in kept:
        for k in range(3):
            key=tuple(sorted((t[k],t[(k+1)%3])));counts[key]=counts.get(key,0)+1
    bad=[(e,counts.get(tuple(sorted(e))),1 if e in boundary else 2) for e in constraints
         if counts.get(tuple(sorted(e)))!=(1 if e in boundary else 2)]
    if bad:
        e,count,expected_count=bad[0]
        raise ValueError(f'Invalid or overlapping contours: boundary conformity failed at {coords[list(e)].tolist()}: {count} vs {expected_count}')
    return nodes,triangles,area
