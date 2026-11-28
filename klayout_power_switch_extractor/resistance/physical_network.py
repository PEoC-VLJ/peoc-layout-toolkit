"""Real-layout passive PEX: geometry -> FEM network -> solving.

No MOS channel is inferred from mask overlap. Via landing footprints are ideal
equipotential patches with an explicit lumped cut resistance; this approximation
is recorded. Numerical convergence does not validate PDK values or compact models.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Protocol
import hashlib
import json
import math
from ..geometry.mesh import MeshGenerator2D, point_in_polygon_with_holes
from ..geometry.physical_layout import extract_geometry
from ..geometry.contact_footprints import intersections, region, QUANTUM_UM
from .solvers import solve_weighted_laplacian_cg


class CompactModel(Protocol):
    def drain_current(self, *, vgs: float, vds: float, vbs: float, temperature_c: float,
                      width_um: float, length_um: float) -> float: ...


@dataclass(frozen=True)
class Electrode:
    layer: str
    polygon: tuple  # local patch in um, not the whole conductor unless specified
    port_id: str
    holes: tuple = ()


@dataclass(frozen=True)
class ElectrodeGroup:
    """One ideal external electrode with multiple explicit (outer, holes) patches.

    All patches are on one layer and share an equipotential, even when the drawn
    metal beneath them belongs to different islands. This boundary assumption is
    recorded and is not an inference that those islands are connected in GDS.
    """
    layer: str
    patches: tuple
    port_id: str


def electrode_patches(electrode):
    if isinstance(electrode, ElectrodeGroup):
        if not electrode.patches:
            raise ValueError('Electrode group must contain at least one patch')
        return electrode.patches
    return ((electrode.polygon, electrode.holes),)


@dataclass
class ResistiveNetwork:
    edges: dict
    nodes: set
    source: int
    drain: int
    meshes: dict
    provenance: dict
    node_locations: dict = field(default_factory=dict)
    external_ports: dict = field(default_factory=dict)
    mesh_node_map: dict = field(default_factory=dict)
    domains: dict = field(default_factory=dict)        # polygon_id -> dict(layer, outer, holes) (SA-004 field analysis)
    electrodes: dict = field(default_factory=dict)     # port name -> (layer, patches, contracted node) (SA-004)


@dataclass
class PassiveExtractionResult:
    status: str
    passive_resistance_ohm: float
    current_a: float
    power_w: float
    kcl_relative_error: float
    power_relative_error: float
    provenance: dict
    voltages: dict = field(default_factory=dict)
    terminal_ron_ohm: None = None
    intrinsic_transistor_ron_ohm: None = None
    classification: str = 'predictive_passive_model_not_silicon_validated'


def electrical_config_from_profile(profile, connectivity_rules):
    """Resolve explicit topology against PDK material tables; infer no process stack.

    Pass a reviewed metal/via rule set (e.g. the existing starter rules). Contact
    to semiconductor requires explicit passive material and endpoint definitions;
    no MOS channel or ohmic diffusion model is silently enabled.
    """
    phys=profile['physical_parameters'];layers={};bridges=[]
    def key(lid): return profile['layers'][lid]['name'].lower().replace(' ','')
    for lid in connectivity_rules['conductors']:
        layers[lid]=float(phys['sheet_resistances_ohm_per_sq'][key(lid)])
    for rule in connectivity_rules.get('bridges',[]):
        cut=rule.get('cut',rule.get('via'))
        bridges.append(dict(cut=cut,lower=rule['lower'],upper=rule['upper'],
                            resistance_ohm_per_cut=float(phys['via_resistances_ohm'][key(cut)])))
    return dict(layers=layers,bridges=bridges,
                material_metadata={'profile_id':profile.get('profile_id'),
                  'caution':profile.get('caution'), 'sources':phys.get('source_citations',{}),
                  'validation':'Profile parameters require independent PDK/measurement verification'})


def _round_ring(ring):
    return [(round(float(x),12),round(float(y),12)) for x,y in ring]


def build_network(snapshot, electrical, source: Electrode | ElectrodeGroup,
                  drain: Electrode | ElectrodeGroup, mesh_size_um, *, extra_electrodes=None):
    """electrical={'layers': {'8/0': R_sq}, 'bridges': [...]}.

    Bridges require cut/lower/upper and resistance_ohm_per_cut. All material
    parameters are explicit; no fallback to Cu/Al constants or missing layers.
    """
    layers=electrical['layers'];bridges=electrical.get('bridges',[])
    extra_electrodes=dict(extra_electrodes or {})
    if any(not isinstance(name,str) or not name or name in ('S','D') for name in extra_electrodes):
        raise ValueError('Auxiliary electrode names must be distinct from S/D')
    for lid,r in layers.items():
        if not math.isfinite(float(r)) or float(r)<=0: raise ValueError(f'Invalid sheet resistance: {lid}')
    meshes={};raw_edges={};positions={};parent={};counter=0
    def find(n):
        while parent[n]!=n: parent[n]=parent[parent[n]];n=parent[n]
        return n
    def union(ids):
        first=find(ids[0])
        for n in ids[1:]: parent[find(n)]=first
        return first
    domain_nodes={}
    refinements={d.polygon_id:[] for d in snapshot.domains}
    for electrode in (source,drain,*extra_electrodes.values()):
        for index,(outer,holes) in enumerate(electrode_patches(electrode)):
            hit=False
            for domain in snapshot.domains:
                if domain.layer!=electrode.layer: continue
                pieces=intersections(outer,holes,domain)
                hit=hit or bool(pieces)
                if pieces and not (region(domain.outer,domain.holes)-region(outer,holes)).is_empty():
                    refinements[domain.polygon_id].extend(pieces)
            if not hit:
                raise ValueError(f'Unresolved electrode footprint {electrode.port_id} patch {index}: no physical metal overlap')
    for rule in bridges:
        for cut in snapshot.cuts:
            if cut.layer!=rule['cut']: continue
            for layer in (rule['lower'],rule['upper']):
                landed=False
                for domain in snapshot.domains:
                    if domain.layer!=layer: continue
                    pieces=intersections(cut.outer,cut.holes,domain)
                    landed=landed or bool(pieces)
                    refinements[domain.polygon_id].extend(pieces)
                if not landed:
                    raise ValueError(f'Missing physical landing for cut {cut.polygon_id} on {layer}; not a mesh-resolution failure')
    for d in snapshot.domains:
        if d.layer not in layers: raise ValueError(f'No material for layer {d.layer}')
        mesh=MeshGenerator2D.create_polygon_mesh(list(d.outer),holes=[list(h) for h in d.holes],
            max_edge_length=mesh_size_um,sheet_rho=float(layers[d.layer]),
            provenance={**snapshot.provenance,'layer':d.layer,'polygon_id':d.polygon_id},
            refinement_regions=tuple(refinements[d.polygon_id]))
        ids=list(range(counter,counter+mesh.node_count));counter+=mesh.node_count
        domain_nodes[d.polygon_id]=(d,mesh,ids);meshes[d.polygon_id]=mesh
        for n,xy in zip(ids,mesh.nodes): parent[n]=n;positions[n]=tuple(xy)
        for (u,v),g in mesh.edges.items(): raw_edges[(ids[u],ids[v])]=g
    def patch_nodes(layer,outer,holes=()):
        # Mesh nodes are keyed by coordinates rounded to 12 decimals (conforming.py);
        # round the patch the same way so a node on a patch vertex/edge is not missed
        # (e.g. 3980000*1e-5 = 39.800000000000004 vs node 39.8). SA-003 fix.
        outer=_round_ring(outer);holes=tuple(_round_ring(h) for h in holes)
        ids=[]
        for d,mesh,nodes in domain_nodes.values():
            if d.layer==layer:
                ids.extend(n for n in nodes if point_in_polygon_with_holes(*positions[n],outer,holes))
        return ids
    def resolve_electrode(electrode):
        resolved=[]
        for index, (outer, holes) in enumerate(electrode_patches(electrode)):
            ids=patch_nodes(electrode.layer,list(outer),holes)
            if not ids:
                raise ValueError(f'Unresolved electrode footprint {electrode.port_id} patch {index}: refine mesh or correct port/layer')
            resolved.extend(ids)
        return sorted(set(resolved))
    sn=resolve_electrode(source)
    dn=resolve_electrode(drain)
    s=union(sn);d=union(dn)
    auxiliary={name:union(resolve_electrode(electrode)) for name,electrode in extra_electrodes.items()}
    via_edges=[];connected_cuts=[];unlanded=[];via_records=[]
    for rule in bridges:
        r=float(rule['resistance_ohm_per_cut'])
        if not math.isfinite(r) or r<=0: raise ValueError('Cut resistance must be finite and positive')
        if rule['lower'] not in layers or rule['upper'] not in layers:
            raise ValueError('Bridge endpoint layer has no sheet material')
        for cut in snapshot.cuts:
            if cut.layer!=rule['cut']: continue
            lower=patch_nodes(rule['lower'],list(cut.outer),cut.holes)
            upper=patch_nodes(rule['upper'],list(cut.outer),cut.holes)
            if not lower or not upper:
                # Geometric missing landing and insufficient sampling cannot be conflated.
                raise ValueError(f'Insufficient mesh resolution for physical cut landing {cut.polygon_id}; adaptive seeding failed')
            via_edges.append((union(lower),union(upper),1/r));connected_cuts.append(cut.polygon_id)
            via_records.append(dict(cut_id=cut.polygon_id,cut_layer=cut.layer,lower_layer=rule['lower'],upper_layer=rule['upper'],
                center_um=[sum(p[i] for p in cut.outer)/len(cut.outer) for i in (0,1)],outer=[tuple(p) for p in cut.outer],
                lower_node=find(lower[0]),upper_node=find(upper[0]),conductance_s=1/r,resistance_ohm=r))
    edges={}
    for u,v,g in [(a,b,g) for (a,b),g in raw_edges.items()]+via_edges:
        u,v=find(u),find(v)
        if u!=v:
            key=tuple(sorted((u,v)));edges[key]=edges.get(key,0.0)+g
    provenance={**snapshot.provenance,'profile_sha256':hashlib.sha256(json.dumps(electrical,sort_keys=True).encode()).hexdigest(),
        'electrodes':{'S':source.__dict__,'D':drain.__dict__},'mesh_size_um':mesh_size_um,
        'auxiliary_electrodes':{name:electrode.__dict__ for name,electrode in extra_electrodes.items()},
        'connected_cuts':connected_cuts,'device_channels':'disabled',
        'feature_boolean_grid_um':QUANTUM_UM,
        'refinement_method':'feature-local interior seeding and recovered ideal-landing union contour constraints',
        'meshes':{pid:{**m.provenance,'node_count':m.node_count,'triangle_count':m.triangle_count} for pid,m in meshes.items()},
        'material_metadata':electrical.get('material_metadata',{}),
        'passive_layer_mapping':dict(layers=layers,bridges=bridges),
        'quantity':'passive terminal resistance, not transistor R_ON',
        'validation':'analytic solver tests; PDK/silicon correlation not established',
        'warnings':snapshot.provenance.get('warnings',[])+[
            'Ideal equipotential electrode and cut landing patches; no contact spreading inside the patch.',
            'Multiple patches assigned to one electrode are ideal externally connected boundary contacts, not inferred GDS connections.',
            'Feature-local refinement with recovered landing-union contours; convergence checks still required.',
            'MOS, junction and semiconductor conduction are not inferred; use an explicit passive layer mapping.']}
    locations={}
    for domain,mesh,ids in domain_nodes.values():
        for n in ids:
            locations.setdefault(find(n),[]).append(dict(layer=domain.layer,x_um=positions[n][0],y_um=positions[n][1],polygon_id=domain.polygon_id))
    ports={'S':find(s),'D':find(d),**{name:find(node) for name,node in auxiliary.items()}}
    provenance['external_ports']=ports
    provenance['via_branches']=[{**v,'lower_node':find(v['lower_node']),'upper_node':find(v['upper_node'])} for v in via_records]
    maps={pid:tuple(find(n) for n in ids) for pid,(_,_,ids) in domain_nodes.items()}
    doms={pid:dict(layer=dm.layer,outer=tuple(dm.outer),holes=tuple(tuple(h) for h in dm.holes)) for pid,(dm,_,_) in domain_nodes.items()}
    elec={name:(e.layer,tuple(electrode_patches(e)),ports[name]) for name,e in (('S',source),('D',drain),*extra_electrodes.items())}
    return ResistiveNetwork(edges,{find(n) for n in parent},find(s),find(d),meshes,provenance,locations,ports,maps,doms,elec)


def solve_network(network, voltage_v=1.0, solver='sparse-direct'):
    """Passive two-terminal solve. solver: 'sparse-direct' (default, SA-002),
    'sparse-pcg', or 'legacy-cg' (the original pure-Python Jacobi-CG, kept as a
    cross-check)."""
    if not math.isfinite(voltage_v) or voltage_v<=0: raise ValueError('voltage_v must be positive and finite')
    if network.source==network.drain:
        return PassiveExtractionResult('SHORT',0.0,math.inf,math.inf,0.0,0.0,network.provenance)
    if solver!='legacy-cg':
        return _solve_network_sparse(network,voltage_v,'direct' if solver=='sparse-direct' else 'pcg')
    adjacency={n:[] for n in network.nodes}
    for (u,v),g in network.edges.items():
        if not math.isfinite(g): raise ValueError('Nonfinite network conductance')
        if g: adjacency[u].append((v,g));adjacency[v].append((u,g))
    reached={network.source};stack=[network.source]
    while stack:
        for v,g in adjacency[stack.pop()]:
            if v not in reached: reached.add(v);stack.append(v)
    if network.drain not in reached:
        return PassiveExtractionResult('OPEN',math.inf,0.0,0.0,0.0,0.0,network.provenance)
    adj={n:[(v,g) for v,g in adjacency[n] if v in reached] for n in reached}
    volts,iters=solve_weighted_laplacian_cg(reached,adj,{network.source:0.0,network.drain:voltage_v},rtol=1e-11)
    currents={u:sum(g*(volts[u]-volts[v]) for v,g in adj[u]) for u in reached}
    injected=currents[network.drain]
    if injected<=0: raise ArithmeticError('Nonpositive conducted current')
    error=max(abs(currents[u]) for u in reached if u not in (network.source,network.drain)) if len(reached)>2 else 0
    kcl=max(error,abs(injected+currents[network.source]))/injected
    p=sum(g*(volts[u]-volts[v])**2 for (u,v),g in network.edges.items() if u in reached and v in reached)
    power_error=abs(p-voltage_v*injected)/(voltage_v*injected)
    if kcl>1e-6 or power_error>1e-6: raise ArithmeticError('KCL/power balance tolerance failed')
    return PassiveExtractionResult('CONNECTED_PASSIVE',voltage_v/injected,injected,p,kcl,power_error,
        {**network.provenance,'iterations':iters,'floating_nodes_excluded':len(network.nodes)-len(reached)},volts)


def _solve_network_sparse(network, voltage_v, method):
    import numpy as np
    from .sparse_fem import matrix_from_edges, solve_dirichlet
    for g in network.edges.values():
        if not math.isfinite(g): raise ValueError('Nonfinite network conductance')
    # network.edges is exactly the assembled FEM + via operator (cotangent form of
    # (A_e/R_s) B^T B); the element-level COO assembly is sparse_fem.assemble_network.
    matrix,ids,index=matrix_from_edges(network)
    sol=solve_dirichlet(matrix,{'D':([index[network.drain]],voltage_v),'S':([index[network.source]],0.0)},method=method,rtol=1e-12)
    if sol.status=='OPEN':
        return PassiveExtractionResult('OPEN',math.inf,0.0,0.0,0.0,0.0,network.provenance)
    if not sol.converged: raise ArithmeticError(f'Sparse {method} solve did not converge')
    injected=sol.terminal_currents['D']
    if injected<=0: raise ArithmeticError('Nonpositive conducted current')
    v=np.where(sol.active,sol.potentials,0.0);res=matrix@v
    free=[k for k in np.where(sol.active)[0] if ids[k] not in (network.source,network.drain)]
    error=float(np.max(np.abs(res[free]))) if free else 0.0
    kcl=max(error,abs(injected+sol.terminal_currents['S']))/injected
    p=float(v@res)
    power_error=abs(p-voltage_v*injected)/(voltage_v*injected)
    if kcl>1e-6 or power_error>1e-6: raise ArithmeticError('KCL/power balance tolerance failed')
    volts={int(ids[k]):float(sol.potentials[k]) for k in np.where(sol.active)[0]}
    return PassiveExtractionResult('CONNECTED_PASSIVE',voltage_v/injected,injected,p,kcl,power_error,
        {**network.provenance,'solver':f'sparse-{method}','iterations':sol.iterations,'relative_residual':sol.relative_residual,
         'floating_nodes_excluded':sol.floating_nodes},volts)


def extract_passive_resistance(layout_input, electrical, source, drain, *, cell_name=None,mesh_size_um=1.0,voltage_v=1.0):
    snapshot=extract_geometry(layout_input,electrical['layers'],[b['cut'] for b in electrical.get('bridges',[])],cell_name)
    return solve_network(build_network(snapshot,electrical,source,drain,mesh_size_um),voltage_v)
