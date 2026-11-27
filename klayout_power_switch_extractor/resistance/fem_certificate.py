"""Constructive PSD certificate: gradient energies + positive vias + contractions."""
import hashlib,json,math
import numpy as np


def edge_digest(nodes,edges):
    return hashlib.sha256(json.dumps([sorted(nodes),sorted((int(a),int(b),float(g)) for (a,b),g in edges.items() if a in nodes and b in nodes)],separators=(',',':')).encode()).hexdigest()


def certify_network(network,active=None):
    if not network.mesh_node_map:raise ValueError('No FEM node contraction map for constructive certification')
    assembled={};triangles=0
    def add(a,b,g):
        if a!=b:
            key=tuple(sorted((int(a),int(b))));assembled[key]=assembled.get(key,0.)+float(g)
    for pid,mesh in network.meshes.items():
        ids=network.mesh_node_map[pid];nodes=np.asarray(mesh.nodes);rho=float(mesh.sheet_rho)
        if not math.isfinite(rho) or rho<=0:raise ValueError('Nonpositive physical sheet material')
        for tri in mesh.triangles:
            xyz=nodes[list(tri)];u=xyz[1]-xyz[0];v=xyz[2]-xyz[0];area2=float(u[0]*v[1]-u[1]*v[0])
            if area2<=0:raise ValueError('Nonpositive FEM triangle')
            gradients=np.array([[xyz[1,1]-xyz[2,1],xyz[2,0]-xyz[1,0]],
                [xyz[2,1]-xyz[0,1],xyz[0,0]-xyz[2,0]],[xyz[0,1]-xyz[1,1],xyz[1,0]-xyz[0,0]]])/area2
            K=(area2/(2*rho))*(gradients@gradients.T)
            for i in range(3):
                for j in range(i+1,3):add(ids[tri[i]],ids[tri[j]],-K[i,j])
            triangles+=1
    for via in network.provenance.get('via_branches',[]):
        g=via['conductance_s']
        if not math.isfinite(g) or g<=0:raise ValueError('Nonpassive via material')
        add(via['lower_node'],via['upper_node'],g)
    keys=set(assembled)|set(network.edges);scale=max([abs(x) for x in assembled.values()]+[1.])
    error=max([abs(assembled.get(k,0.)-network.edges.get(k,0.)) for k in keys]+[0.])
    if error>2e-10*scale:raise ValueError('FEM/via operator differs from positive gradient-energy construction')
    active=set(network.nodes if active is None else active)
    if any(g and ((a in active)!=(b in active)) for (a,b),g in network.edges.items()):raise ValueError('Active subset cuts a conductive component')
    return dict(method='positive_triangle_gradient_energy_plus_positive_vias_under_exact_node_contraction',
        operator_sha256=edge_digest(active,network.edges),triangles=triangles,assembly_max_absolute_delta=error,
        assembly_scale=scale,nodes=len(active),coefficient_clipping=False)
