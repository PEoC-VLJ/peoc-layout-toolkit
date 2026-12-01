"""Conforming Delaunay by boundary segment recovery; no centroid-only shortcut.

All requested boundary segments must be triangulation edges before classifying
faces. Missing segments are bisected (including hole boundaries). If recovery or
area coverage fails, the input is refused rather than replacing its geometry.

SA-005 (WP3): same algorithm and the same point insertion order as the SA-004 mesher
(frozen copy: tests/reference/conforming_sa004.py), with the Python-level loops that
dominated the profile vectorised:
  * point-in-polygon tests (mesh.points_in_polygon, identical decisions);
  * the interior-grid "on an existing contour" test (per-constraint lattice index ranges
    instead of a scan of every constraint for every grid point);
  * contour splitting (bounding-box prefilter before the exact collinearity test);
  * edge recovery bookkeeping and triangle classification (array operations).
The output (nodes, triangles) is identical to the reference for identical input
(Test B checks this bit for bit). The fixed 200000-point refusal is replaced by an
explicit, configurable MeshBudget; exceeding it raises MeshResourceError before the
large allocation.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class MeshBudget:
    """Controlled resource limits for meshing (replaces the fixed 200000-point refusal).

    max_domain_points: candidate/mesh points of one conductor domain (Delaunay input).
    max_local_points: candidate points of one local refinement footprint.
    max_total_nodes: sum over all domains of one network (checked by build_network from an
                     estimate before meshing, and again on the result).
    The defaults keep a full NG1000 contact-resolved benchmark at h = 0.15 um well inside
    32 GB; they are a resource policy, not an accuracy statement."""
    max_domain_points: int = 4_000_000
    max_local_points: int = 200_000
    max_total_nodes: int = 6_000_000


DEFAULT_BUDGET = MeshBudget()


class MeshResourceError(ValueError):
    """Controlled capacity limitation (code MESH_RESOURCE_LIMIT)."""
    code = 'MESH_RESOURCE_LIMIT'

    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


def signed_area(points):
    return 0.5 * sum(x*y2-x2*y for (x,y),(x2,y2) in zip(points, points[1:]+points[:1]))


def _encode(a, b, n):
    lo = a if a < b else b; hi = b if a < b else a
    return lo * n + hi


MERGE_TOL_UM = 1e-9


def triangulate(outer, holes, step, interior=True, refinement_regions=(), budget=None, info=None):
    """Conforming triangulation (see module docstring). If boundary recovery fails because two seeds
    are closer than the coordinate key resolution (e.g. a lattice point and a footprint sample
    1e-12 um apart that round to different 12-decimal keys), the domain is meshed again with seeds
    closer than MERGE_TOL_UM merged into one node (boundary vertices are never moved). The retry is
    recorded in `info` (fallback); domains that mesh without it are unchanged (Test B)."""
    groups = (info or {}).get('refinement_groups')            # SA-008: contraction group per refinement region (optional)
    try:
        out = _triangulate(outer, holes, step, interior, refinement_regions, budget, None, groups=groups)
        if info is not None:
            info['fallback'] = None
        return out
    except MeshResourceError:
        raise
    except ValueError as exc:
        msg = str(exc)
        if 'coordinate precision' not in msg and 'Cannot recover' not in msg:
            raise
        merges = []
        out = _triangulate(outer, holes, step, interior, refinement_regions, budget, MERGE_TOL_UM, merges, groups=groups)
        if info is not None:
            kinds = {}
            for new_kind, kept_kind, dist in merges:
                kinds[f'{new_kind} -> {kept_kind}'] = kinds.get(f'{new_kind} -> {kept_kind}', 0) + 1
            info['fallback'] = dict(reason=msg, action=f'near-duplicate seeds merged (tolerance {MERGE_TOL_UM} um)',
                                    merges=len(merges), merges_by_kind=kinds, max_merge_distance_um=max((m[2] for m in merges), default=0.0),
                                    domain_boundary_points_moved=sum(1 for m in merges if m[0] == 'domain_boundary'),
                                    note='a point is merged INTO an earlier node; domain-boundary samples (incl. every polygon and '
                                         'hole vertex) are inserted first and are never moved')
        return out


def _closed_member(px, py, polys, tol=1e-9):
    """Points (arrays) inside or on the contour of any (hull, voids) polygon."""
    return _member_index(px, py, polys, tol) >= 0


def _member_index(px, py, polys, tol=1e-9):
    """Index of the first (hull, voids) polygon containing each point (closed, contour tolerance tol); -1 if none."""
    import numpy as np
    from .mesh import points_in_polygon_with_holes
    idx = np.full(len(px), -1, np.int64)
    out = np.zeros(len(px), bool)
    for k, (hull, voids) in enumerate(polys):
        hx = [p[0] for p in hull]; hy = [p[1] for p in hull]
        sel = np.flatnonzero((px >= min(hx) - tol) & (px <= max(hx) + tol) & (py >= min(hy) - tol) & (py <= max(hy) + tol) & ~out)
        if not sel.size:
            continue
        hit = points_in_polygon_with_holes(px[sel], py[sel], hull, voids)
        for ring in [hull] + list(voids):
            a = np.asarray(ring, float); b = np.roll(a, -1, axis=0); e = b - a
            qx, qy = px[sel][:, None], py[sel][:, None]
            t = np.clip(((qx - a[:, 0]) * e[:, 0] + (qy - a[:, 1]) * e[:, 1]) / np.maximum((e * e).sum(axis=1), 1e-300), 0, 1)
            dist = np.hypot(a[:, 0] + t * e[:, 0] - qx, a[:, 1] + t * e[:, 1] - qy).min(axis=1)
            hit |= dist <= tol
        out[sel] |= hit
        idx[sel[hit]] = k
    return idx


def _triangulate(outer, holes, step, interior, refinement_regions, budget, merge_tol, merges=None, groups=None):
    import numpy as np
    from scipy.spatial import Delaunay
    from .mesh import sample_polygon_boundary, points_in_polygon_with_holes
    budget = budget or DEFAULT_BUDGET
    rings = [sample_polygon_boundary(r, step) for r in [outer]+list(holes)]
    points = []; lookup = {}; near = {}; kind = []; phase = ['domain_boundary']
    def node(p):
        key = tuple(round(float(v), 12) for v in p)
        if key not in lookup:
            if merge_tol:
                cx, cy = math.floor(key[0] / merge_tol), math.floor(key[1] / merge_tol)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        j = near.get((cx + dx, cy + dy))
                        if j is not None and abs(points[j][0] - key[0]) <= merge_tol and abs(points[j][1] - key[1]) <= merge_tol:
                            lookup[key] = j
                            if merges is not None:
                                merges.append((phase[0], kind[j], max(abs(points[j][0] - key[0]), abs(points[j][1] - key[1]))))
                            return j
                near[(cx, cy)] = len(points)
            lookup[key] = len(points); points.append(key); kind.append(phase[0])
        return lookup[key]
    constraints = []
    for ring in rings:
        ids = [node(p) for p in ring]
        constraints.extend((a,b) for a,b in zip(ids,ids[1:]+ids[:1]) if a != b)
    domain_constraints=list(constraints)
    # Recover ideal landing union contours as true internal mesh edges. Merely
    # clamping sampled points can bias resistance and break translation symmetry.
    phase[0] = 'feature_contour'
    feature_polys=[]; feature_groups=None
    if refinement_regions:
        from .contact_footprints import region, QUANTUM_UM
        from .mesh import pya as db, extract_polygon_coordinates
        features=db.Region();local_steps=[]
        for hull,voids in refinement_regions:
            features.insert(region(hull,voids))
            xs,ys=zip(*hull)
            local_steps.append(min(step/4,(max(xs)-min(xs))/4,(max(ys)-min(ys))/4))
        features.merge()
        local_step=min(local_steps)
        if local_step<=0:raise ValueError('Degenerate refinement footprint')
        for poly in features.each():
            hull,voids=extract_polygon_coordinates(poly,QUANTUM_UM)
            feature_polys.append((hull,voids))
            for ring in [hull]+voids:
                ids=[node(p) for p in sample_polygon_boundary(ring,local_step)]
                constraints.extend((a,b) for a,b in zip(ids,ids[1:]+ids[:1]) if a!=b)
    if feature_polys and groups is not None and len(groups)==len(refinement_regions):
        # contraction components: merged patch polygons joined when they hold regions of the same group label
        rep=np.array([[float(h[0][0]),float(h[0][1])] for h,_ in refinement_regions])
        comp=_member_index(rep[:,0],rep[:,1],feature_polys)
        parent=list(range(len(feature_polys)))
        def _find(a):
            while parent[a]!=a:
                parent[a]=parent[parent[a]]; a=parent[a]
            return a
        first={}
        for k,lab in enumerate(groups):
            if comp[k]<0 or lab is None: continue
            if lab in first: parent[_find(int(comp[k]))]=_find(first[lab])
            else: first[lab]=int(comp[k])
        feature_groups=np.array([_find(i) for i in range(len(feature_polys))],dtype=np.int64)
    # Seed each feature interior locally; the rest keeps its global spacing.
    phase[0] = 'feature_seed'
    for hull, voids in refinement_regions:
        xs, ys = zip(*hull)
        width, height = max(xs)-min(xs), max(ys)-min(ys)
        local_step = min(step/4, width/4, height/4)
        if local_step <= 0: raise ValueError('Degenerate refinement footprint')
        nx, ny = math.ceil(width/local_step), math.ceil(height/local_step)
        if nx*ny > budget.max_local_points:
            raise MeshResourceError(f'Local refinement needs {nx*ny} candidate points > budget {budget.max_local_points}',
                                    stage='local_refinement', requested=nx*ny, budget=budget.max_local_points)
        candidates = [p for ring in [hull]+list(voids) for p in sample_polygon_boundary(ring,local_step)]
        candidates += [(min(xs)+width*i/nx,min(ys)+height*j/ny)
                       for i in range(nx+1) for j in range(ny+1)]
        cx = np.fromiter((p[0] for p in candidates), float, len(candidates))
        cy = np.fromiter((p[1] for p in candidates), float, len(candidates))
        keep = points_in_polygon_with_holes(cx, cy, outer, holes)
        idx = np.flatnonzero(keep)
        if idx.size:
            keep2 = points_in_polygon_with_holes(cx[idx], cy[idx], hull, voids)
            for k in idx[keep2]:
                node(candidates[k])
    # Split contour constraints at feature seeds that lie on them. This avoids
    # collinear T-junctions during recovery (including contacts touching edges).
    coords=np.asarray(points,dtype=float)
    order=np.argsort(coords[:,0],kind='stable'); sx=coords[order,0]
    split={};domains=set(domain_constraints)
    for a,b in constraints:
        pa=coords[a]; delta=coords[b]-pa
        length2=float(np.dot(delta,delta))
        pad=1e-6+1e-9*math.sqrt(length2)
        lo_x,hi_x=min(pa[0],coords[b][0])-pad,max(pa[0],coords[b][0])+pad
        lo_y,hi_y=min(pa[1],coords[b][1])-pad,max(pa[1],coords[b][1])+pad
        cand=order[np.searchsorted(sx,lo_x,'left'):np.searchsorted(sx,hi_x,'right')]
        cand=cand[(coords[cand,1]>=lo_y)&(coords[cand,1]<=hi_y)]
        relative=coords[cand]-pa
        t=relative@delta/length2
        cross=relative[:,0]*delta[1]-relative[:,1]*delta[0]
        sel=(t>=-1e-12)&(t<=1+1e-12)&(np.abs(cross)<=1e-12*max(1.,math.sqrt(length2)))
        ids=cand[sel]; ts=t[sel]
        ids=ids[np.argsort(ts)].tolist()
        for u,v in zip(ids,ids[1:]):
            key=tuple(sorted((u,v)));split[key]=split.get(key,False) or (a,b) in domains
    constraints=list(split)
    boundary={edge for edge,is_domain in split.items() if is_domain}
    phase[0] = 'interior_grid'
    if interior:
        xs,ys = zip(*outer)
        x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
        nx=max(1,math.ceil((x1-x0)/step)); ny=max(1,math.ceil((y1-y0)/step))
        if nx*ny > budget.max_domain_points:
            raise MeshResourceError(f'Mesh needs {nx*ny} candidate points > domain budget {budget.max_domain_points}; coarsen mesh '
                                    'or raise the budget', stage='interior_grid', requested=nx*ny, budget=budget.max_domain_points)
        if nx > 1 and ny > 1:
            gx=x0+(x1-x0)*np.arange(1,nx)/nx            # identical expression to the scalar loop
            gy=y0+(y1-y0)*np.arange(1,ny)/ny
            onb=np.zeros((nx-1,ny-1),bool)
            # Interior grid points on an existing contour must not split a constraint
            # implicitly; otherwise midpoint recovery can stall. Only lattice points inside
            # a segment's (tolerance-padded) bounding box can satisfy the scalar test.
            for a,b in constraints:
                x,y=points[a];xx,yy=points[b]
                tol=1e-10*max(1,math.hypot(xx-x,yy-y))
                i0=np.searchsorted(gx,min(x,xx)-1e-10,'left');i1=np.searchsorted(gx,max(x,xx)+1e-10,'right')
                j0=np.searchsorted(gy,min(y,yy)-1e-10,'left');j1=np.searchsorted(gy,max(y,yy)+1e-10,'right')
                if i0>=i1 or j0>=j1: continue
                px=gx[i0:i1][:,None];py=gy[j0:j1][None,:]
                cross=(px-x)*(yy-y)-(py-y)*(xx-x)
                onb[i0:i1,j0:j1]|=np.abs(cross)<=tol
            PX=np.repeat(gx,ny-1);PY=np.tile(gy,nx-1)
            cand=np.flatnonzero(~onb.ravel())
            ins=points_in_polygon_with_holes(PX[cand],PY[cand],outer,holes)
            for k in cand[ins]:
                node((PX[k],PY[k]))
    if len(points) > budget.max_domain_points:
        raise MeshResourceError(f'Domain mesh has {len(points)} points > budget {budget.max_domain_points}',
                                stage='seeding', requested=len(points), budget=budget.max_domain_points)
    phase[0] = 'recovery_midpoint'
    for iteration in range(32):
        if len(points) > budget.max_domain_points:
            raise MeshResourceError('Boundary recovery exceeds the mesh budget', stage='recovery', requested=len(points),
                                    budget=budget.max_domain_points)
        coords=np.asarray(points,dtype=float)
        tri=Delaunay(coords)
        simp=tri.simplices.astype(np.int64); n=len(points)
        e=np.concatenate([simp[:,[0,1]],simp[:,[1,2]],simp[:,[2,0]]])
        e.sort(axis=1)
        edges=set((e[:,0]*n+e[:,1]).tolist())
        missing={(a,b) for a,b in constraints if _encode(a,b,n) not in edges}
        if not missing and feature_polys:
            # SA-008 (F-C2 class): a triangle whose three vertices lie in/on an ideal-patch union but whose
            # centroid lies outside it (re-entrant corners, thin channels) would be contracted into the
            # equipotential patch. Insert its centroid as a Steiner point and re-triangulate.
            # only triangles whose three vertices will be contracted into ONE node: same merged patch polygon,
            # or separate polygons of the same contraction group (one electrode's patches, e.g. the contacts of a
            # finger group; touching patches join a group). Vertices of unrelated patches are never contracted.
            member=_member_index(coords[:,0],coords[:,1],feature_polys)
            if feature_groups is not None:
                member=np.where(member>=0,feature_groups[np.maximum(member,0)],-1)
            ms=member[simp]
            allin=(ms[:,0]>=0)&(ms[:,0]==ms[:,1])&(ms[:,1]==ms[:,2])
            if allin.any():
                cen=coords[simp[allin]].mean(axis=1)
                outside=~_closed_member(cen[:,0],cen[:,1],feature_polys,tol=0.0)
                outside&=points_in_polygon_with_holes(cen[:,0],cen[:,1],outer,holes)
                if outside.any():
                    phase[0]='patch_notch'
                    before=len(points)
                    for q in cen[outside]:
                        node((float(q[0]),float(q[1])))
                    phase[0]='recovery_midpoint'
                    if len(points)>before:
                        continue
        if not missing: break
        refined=[];new_boundary=set()
        for a,b in constraints:
            if (a,b) in missing:
                mid=node(((points[a][0]+points[b][0])/2,(points[a][1]+points[b][1])/2))
                if mid in (a,b): raise ValueError(f'Boundary segment below coordinate precision at {points[a]} - {points[b]} (iteration {iteration})')
                refined.extend([(a,mid),(mid,b)])
                if (a,b) in boundary:new_boundary.update([(a,mid),(mid,b)])
            else:
                refined.append((a,b))
                if (a,b) in boundary:new_boundary.add((a,b))
        constraints=refined
        boundary=new_boundary
    else: raise ValueError('Cannot recover all polygon/hole contours; geometry refused')
    simp=tri.simplices
    ct=coords[simp]                                         # (M,3,2)
    center=ct.mean(axis=1)
    inside=points_in_polygon_with_holes(center[:,0],center[:,1],outer,holes)
    s_in=simp[inside]; c_in=ct[inside]
    cross=np.linalg.det(np.stack([c_in[:,1]-c_in[:,0],c_in[:,2]-c_in[:,0]],axis=1)) if len(s_in) else np.zeros(0)
    d=np.stack([c_in[:,0]-c_in[:,1],c_in[:,1]-c_in[:,2],c_in[:,2]-c_in[:,0]],axis=1)
    extent=np.sqrt((d*d).sum(axis=2)).max(axis=1) if len(s_in) else np.zeros(0)
    # Rounded collinear contour samples may make Qhull return a sliver
    # lying on the physical boundary. It has no resolved area and must
    # not become an extra adjacent face. Coverage/incidence checks below
    # still reject any missing physical area or broken feature contour.
    coordinate_error=np.maximum(1e-12,32*np.finfo(float).eps*np.abs(c_in).reshape(len(s_in),-1).max(axis=1)) if len(s_in) else np.zeros(0)
    ok=~(np.abs(cross)<=8*coordinate_error*extent)
    s_in=s_in[ok]; cross=cross[ok]
    kept=np.where((cross>0)[:,None],s_in,s_in[:,[0,2,1]]).astype(np.int64)
    if not len(kept): raise ValueError('Empty mesh domain')
    used,inv=np.unique(kept,return_inverse=True)
    nodes=coords[used]; triangles=inv.reshape(kept.shape).astype(np.int32)
    a,b,c=nodes[triangles[:,0]],nodes[triangles[:,1]],nodes[triangles[:,2]]
    tw=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
    area=float(math.fsum(np.abs(tw)/2))
    expected=abs(signed_area(outer))-sum(abs(signed_area(h)) for h in holes)
    if expected<=0 or not math.isclose(area,expected,rel_tol=1e-9,abs_tol=1e-10):
        raise ValueError(f'Mesh domain coverage failed: {area} vs {expected} um2')
    # Each contour edge must survive and bound exactly one retained triangle.
    n=len(points)
    ke=np.concatenate([kept[:,[0,1]],kept[:,[1,2]],kept[:,[2,0]]]); ke.sort(axis=1)
    codes,cnt=np.unique(ke[:,0]*n+ke[:,1],return_counts=True)
    count_of=dict(zip(codes.tolist(),cnt.tolist()))
    for e_ in constraints:
        got=count_of.get(_encode(e_[0],e_[1],n)); want=1 if e_ in boundary else 2
        if got!=want:
            raise ValueError(f'Invalid or overlapping contours: boundary conformity failed at {coords[list(e_)].tolist()}: {got} vs {want}')
    return nodes,triangles,area
