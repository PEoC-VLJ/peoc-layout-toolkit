"""Optional Matplotlib scientific plots of constructed, independently checked cases."""
from pathlib import Path
import json


def render_benchmarks(results,output_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.tri as mtri
    import numpy as np
    from scipy.spatial import cKDTree
    matplotlib.rcParams.update({'svg.hashsalt':'PEoC-dev3','font.family':'DejaVu Sans','font.size':9})
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    cases=results['cases'];summary=[]
    fig,axes=plt.subplots(3,2,figsize=(10,10),constrained_layout=True)
    for ax,case in zip(axes.flat,cases):
        ax.plot([r['mesh_target_um'] for r in case['fem']],[r['resistance_ohm'] for r in case['fem']],'o-',label='Conforming P1 FEM')
        ax.plot([r['spacing_um'] for r in case['fvm']],[r['resistance_ohm'] for r in case['fvm']],'s--',label='Independent Cartesian FVM')
        previous,last=case['fvm'][-2:];ratio=previous['spacing_um']/last['spacing_um']
        extrapolated=(ratio*last['resistance_ohm']-previous['resistance_ohm'])/(ratio-1)
        ax.axhline(extrapolated,color='#999999',ls=':',label='FVM O(h) extrapolation (estimate)')
        ax.set(xscale='log',xlabel='Global / reference target [um]',ylabel='Passive R [ohm]',
               title=f'{case["shape"]} / {case["contact_position"]} contact')
        ax.invert_xaxis();ax.grid(alpha=.25)
        summary.append(dict(shape=case['shape'],position=case['contact_position'],
            fem_ohm=case['fem'][-1]['resistance_ohm'],fvm_ohm=last['resistance_ohm'],
            fvm_first_order_extrapolated_ohm=extrapolated,
            fem_extrapolated_difference_relative=abs(case['fem'][-1]['resistance_ohm']-extrapolated)/extrapolated,
            last_fem_increment_relative=case['last_fem_increment_relative']))
    axes.flat[0].legend(fontsize=7)
    fig.suptitle('Constructed sheets: convergence of two different discretizations\nIdeal local pads; 1 ohm/square; 1 V; not experimental validation')
    for suffix in ('png','svg'):fig.savefig(out/f'convergence.{suffix}',dpi=160,metadata={'Date':None} if suffix=='svg' else {})
    plt.close(fig)
    fig,axes=plt.subplots(3,2,figsize=(10,9),constrained_layout=True)
    for ax,case in zip(axes.flat,cases):
        row=case['fem'][-1];nodes=np.asarray(row['nodes_um']);triangulation=mtri.Triangulation(nodes[:,0],nodes[:,1],row['triangles'])
        values=np.asarray(row['potential_v'])
        if values.min()<-1e-6 or values.max()>1+1e-6:raise ArithmeticError('Potential exceeds plotting tolerance; inspect raw solve')
        contour=ax.tricontourf(triangulation,np.clip(values,0,1),levels=np.linspace(0,1,21),cmap='viridis',vmin=0,vmax=1)
        hull=np.asarray(case['outer_um']+case['outer_um'][:1]);ax.plot(hull[:,0],hull[:,1],color='black',lw=.6)
        for key,color in [('source','#00bfff'),('drain','#ff4b4b')]:
            polygon=np.asarray(case[key]['polygon'])
            ax.add_patch(plt.Polygon(polygon,closed=True,facecolor=plt.get_cmap('viridis')(0. if key=='source' else 1.),edgecolor=color,lw=2))
        ax.set(title=f'{case["shape"]} / {case["contact_position"]}',xlabel='X [um]',ylabel='Y [um]',aspect='equal')
        fig.colorbar(contour,ax=ax,label='Potential [V]',shrink=.7)
        # Independent potential-profile check on identical physical locations.
        probes=np.array([[2.,.8],[5.,.8],[8.,.8]])
        fem=np.asarray(mtri.LinearTriInterpolator(triangulation,row['potential_v'])(probes[:,0],probes[:,1]))
        reference=case['fvm'][-1];_,indices=cKDTree(reference['positions_um']).query(probes)
        fvm=np.asarray(reference['potential_v'])[indices]
        summary[cases.index(case)]['potential_probe_comparison']=dict(points_um=probes.tolist(),fem_v=fem.tolist(),fvm_nearest_cell_v=fvm.tolist(),max_difference_v=float(np.max(np.abs(fem-fvm))))
    fig.suptitle('Constructed GDS sheets: spatial potential after local injection/extraction\nBlue outline = Source; red outline = Drain; no MOS model')
    for suffix in ('png','svg'):fig.savefig(out/f'potential_maps.{suffix}',dpi=160,metadata={'Date':None} if suffix=='svg' else {})
    plt.close(fig)
    (out/'comparison_summary.json').write_text(json.dumps(dict(classification='constructed_numerical_crosscheck_not_experimental',
        extrapolation_caution='O(h) assumption; not an exact reference or certified error bound',cases=summary),indent=2),encoding='utf8')
    return summary
