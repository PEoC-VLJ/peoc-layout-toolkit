"""SA-012 finalist DRC/LVS bundles (decision s.5: <= 8; interim assessment item 7): every finalist geometry that the
report describes as verified, on the exact candidate GDS the FEM-PSP evaluated. Output docs/SA-012/checkpoint3/."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / 'tools/sa012'))
sys.path.insert(0, str(ROOT / 'tools/sa003'))
import verify_bundles as vb  # noqa: E402

W = ROOT / 'validation/sa012/pilot'
FIN = [('A_O50_uniform', 'init/O50/run1/candidates/8b380b49691983fc.gds', 'Examples/sa005_benchmarks/PS_NG50.cdl', 'PS_NG50'),
       ('B_O50_hist_methodC_best', 'init/O50/run1/candidates/c93dc6cd6beeb982.gds', 'Examples/sa005_benchmarks/PS_NG50.cdl', 'PS_NG50'),
       ('B_O50_hist_methodB_best', 'init/O50/run1/candidates/674231a89e7864e0.gds', 'Examples/sa005_benchmarks/PS_NG50.cdl', 'PS_NG50'),
       ('O50_analytic_taper', 'init/O50/run1/candidates/40e67a1cd1665b19.gds', 'Examples/sa005_benchmarks/PS_NG50.cdl', 'PS_NG50'),
       ('C_O25_uniform', 'init/O25/run1/candidates/7975704260cf1502.gds', 'Examples/sa012/SA12_NG50_O25x10.cdl', 'SA12_NG50_O25x10'),
       ('D_O25_analytic_taper', 'init/O25/run1/candidates/0c78039090b47706.gds', 'Examples/sa012/SA12_NG50_O25x10.cdl', 'SA12_NG50_O25x10'),
       ('E_O25_methodB_best', 'search/O25_methodB/candidates/6b0c1a4475f403a1.gds', 'Examples/sa012/SA12_NG50_O25x10.cdl', 'SA12_NG50_O25x10'),
       ('C_O25V2CAP_uniform', 'init/O25V2CAP/run1/candidates/7975704260cf1502.gds', 'Examples/sa012/SA12_NG50_O25x10_V2CAP.cdl', 'SA12_NG50_O25x10_V2CAP')]

if __name__ == '__main__':
    for name, g, c, cell in FIN:
        if (ROOT / f'docs/SA-012/checkpoint3/drc_lvs_{name}.json').is_file():
            continue
        vb.bundle(name, W / g, ROOT / c, 'finalist', cell=cell)
