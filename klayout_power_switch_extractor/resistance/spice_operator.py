"""Certified reciprocal passive FEM multiport; never invent material resistors.

Positive graph weights use ordinary resistors. A signed cotangent graph is an
algebraic representation, not a network of material resistors. Export its entire
reciprocal PSD nodal operator as a voltage-controlled multiport when needed.
The current law is exactly i=Kv, so instantaneous absorbed power is v.T K v.
No coefficient is clipped. Uncertifiable operators are refused explicitly.
"""
import math
import numpy as np
from scipy.linalg import eigvalsh


def export_passive_operator(nodes,edges,*,dense_limit=4096,construction_certificate=None):
    nodes=sorted(nodes);index={n:i for i,n in enumerate(nodes)}
    if len(nodes)>dense_limit and construction_certificate is not None:
        from .fem_certificate import edge_digest
        if construction_certificate['operator_sha256']!=edge_digest(set(nodes),edges):raise ValueError('Stale FEM construction certificate')
        rows={n:[] for n in nodes};lines=[];negative=0
        for i,((a,b),g) in enumerate(sorted(edges.items())):
            if a in index and b in index and g:
                if g>0:lines.append(f'RPEX{i} n{a} n{b} {1/g:.17g}')
                else:
                    negative+=1;rows[a].append(f'({g:.17g})*(v(n{a})-v(n{b}))');rows[b].append(f'({g:.17g})*(v(n{b})-v(n{a}))')
        lines.extend(f'BFEM{i} n{n} 0 I={{'+ '+'.join(rows[n])+'}' for i,n in enumerate(nodes) if rows[n])
        return lines,dict(representation='positive_conductance_backbone_plus_certified_reciprocal_algebraic_correction',
            negative_algebraic_weights=negative,material_negative_resistors=0,**construction_certificate)
    if len(nodes)>dense_limit:raise ValueError('Passivity certification size limit; partition explicitly before export')
    matrix=np.zeros((len(nodes),len(nodes)))
    active=[]
    for (a,b),g in sorted(edges.items()):
        if a not in index or b not in index:continue
        if not math.isfinite(g):raise ValueError('Nonfinite FEM conductance')
        if a==b:raise ValueError('Self edge in passive operator')
        i,j=index[a],index[b];matrix[i,i]+=g;matrix[j,j]+=g;matrix[i,j]-=g;matrix[j,i]-=g
        if g:active.append((a,b,g))
    scale=max(float(np.linalg.norm(matrix,ord=np.inf)),1e-30)
    eigen=eigvalsh(matrix,subset_by_index=[0,0])[0] if nodes else 0.
    tolerance=64*np.finfo(float).eps*max(1,len(nodes))*scale
    if eigen < -tolerance:raise ValueError('Nonpassive FEM operator: negative energy eigenvalue')
    signed=any(g<0 for a,b,g in active)
    if signed:
        # A complete multiport, not separate negative two-terminal resistors.
        rows={n:[] for n in nodes}
        for a,b,g in active:
            rows[a].append(f'({g:.17g})*(v(n{a})-v(n{b}))')
            rows[b].append(f'({g:.17g})*(v(n{b})-v(n{a}))')
        lines=[f'BFEM{i} n{n} 0 I={{'+ '+'.join(rows[n])+'}' for i,n in enumerate(nodes) if rows[n]]
    else:lines=[f'RPEX{i} n{a} n{b} {1/g:.17g}' for i,(a,b,g) in enumerate(active)]
    record=dict(representation='reciprocal_psd_nodal_multiport' if signed else 'positive_resistor_graph',
        negative_algebraic_weights=int(sum(g<0 for a,b,g in active)),material_negative_resistors=0,
        smallest_eigenvalue=float(eigen),roundoff_tolerance=tolerance,operator_scale=scale,
        nodes=len(nodes),coefficient_clipping=False,energy_identity='P = v.T K v >= 0 within reported numerical tolerance')
    return lines,record
