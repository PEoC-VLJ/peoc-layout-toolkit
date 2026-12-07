"""SA-012 model-instance parameters of the FEM-PSP device model (interim assessment item 2). Geometry only: runs the
extractor's official LVS recognition and per-finger terminal geometry (the same functions MosOnResistanceExtraction.prepare
uses); no PSP, FEM or operating-point evaluation.

    python tools/sa012/instance_params.py  -> docs/SA-012/pilot/instance_params.json"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.resistance.mos_extraction import KLAYOUT_EXE, PDK_ROOT  # noqa: E402
from klayout_power_switch_extractor.geometry.ihp_lvs import IhpLvsRunner  # noqa: E402
from klayout_power_switch_extractor.geometry.multifinger_ports import terminal_geometry, audit_shared_junction_geometry  # noqa: E402

CELLS = dict(PS_NG10='Examples/sa005_benchmarks/PS_NG10.gds', SA12_NG10_O5x10='Examples/sa012/SA12_NG10_O5x10.gds',
             PS_NG50='Examples/sa005_benchmarks/PS_NG50.gds', SA12_NG50_O25x10='Examples/sa012/SA12_NG50_O25x10.gds',
             SA12_NG50_O25x10_V2CAP='Examples/sa012/SA12_NG50_O25x10_V2CAP.gds')
WORK = ROOT / 'validation/sa012/instance_params'


def main():
    out = dict(schema='peoc.sa012.instance_params/1', note=__doc__, cells={})
    for name, rel in CELLS.items():
        wd = WORK / name
        rec = IhpLvsRunner(Path(PDK_ROOT), Path(KLAYOUT_EXE)).recognize(ROOT / rel, wd, top_cell=None)
        fingers = terminal_geometry(wd / 'recognition.json', wd / 'layout.lvsdb', Path(PDK_ROOT))
        sets = Counter(json.dumps(dict(model=f['model_key'], w_um=f['width_um'], l_um=f['length_um'],
                                       **{k: round(f['parameters'][k], 6) for k in ('AS', 'AD', 'PS', 'PD')}), sort_keys=True) for f in fingers)
        tot = {k: sum(f['parameters'][k] for f in fingers) for k in ('AS', 'AD', 'PS', 'PD')}
        try:
            audit = audit_shared_junction_geometry(fingers)
        except Exception as exc:                            # report, never hide
            audit = f'{type(exc).__name__}: {exc}'
        out['cells'][name] = dict(layout=rel, fingers=len(fingers), W_tot_um=sum(f['width_um'] for f in fingers),
                                  instance_parameter_sets={k: v for k, v in sets.items()}, totals=tot,
                                  instance_card='sg13_lv_nmos w=W_f l=L ng=1 m=1 (per finger; segmentation k: m = 1/k, same W, L, AS/AD/PS/PD)',
                                  shared_junction_audit=audit)
        print(name, len(fingers), dict(sets), {k: round(v, 4) for k, v in tot.items()}, flush=True)
    p = ROOT / 'docs/SA-012/pilot/instance_params.json'
    p.write_text(json.dumps(out, indent=1, default=str) + '\n', encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
