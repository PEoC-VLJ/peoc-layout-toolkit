"""Generate the SA-005 benchmark family from the official PCells (see tools/sa003/pcell_runtime.py).

    python tools/sa005/make_benchmarks.py [workdir]

Family (cols x rows of NG10 unit PCells, Metal2 row buses + Metal3 comb, Metal3 headers):
    PS_NG10   1 x 1     PS_NG50  5 x 1     PS_NG200  5 x 4     PS_NG1000  10 x 10
Optimisation baselines (WP7), same devices / placement / pads / vias, only the Metal3 headers differ:
    PS_NG200_TAPER   linear staircase taper, equal Metal3 area to PS_NG200
GDS output is byte-reproducible (no timestamps)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sa003'))
from pcell_runtime import run_klayout, ROOT, sha256  # noqa: E402

OUT = ROOT / 'Examples/sa005_benchmarks'
FAMILY = [('PS_NG10', 1, 1, 'uniform'), ('PS_NG50', 5, 1, 'uniform'), ('PS_NG200', 5, 4, 'uniform'),
          ('PS_NG1000', 10, 10, 'uniform'), ('PS_NG50_TAPER', 5, 1, 'taper'), ('PS_NG200_TAPER', 5, 4, 'taper')]


def make(name, cols, rows, profile, workdir, header_um=5.0, hmin_um=1.0, pad_um=10.0):
    OUT.mkdir(parents=True, exist_ok=True)
    gds, cdl = OUT / f'{name}.gds', OUT / f'{name}.cdl'
    rec = run_klayout(Path(__file__).with_name('klayout_make_array.py'),
                      dict(out=gds, cdl=cdl, cell=name, cols=cols, rows=rows, profile=profile, header_um=header_um,
                           hmin_um=hmin_um, pad_um=pad_um), workdir=workdir, timeout=1800)
    line = next(l for l in rec['stdout'].splitlines() if l.startswith('PEOC_LAYOUT'))
    import ast
    rec.update(layout=ast.literal_eval(line[len('PEOC_LAYOUT '):]), gds_sha256=sha256(gds), cdl_sha256=sha256(cdl))
    return rec


if __name__ == '__main__':
    import tempfile
    wd = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix='peoc_pc5_'))
    only = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
    path = OUT / 'generation.json'
    recs = json.loads(path.read_text()) if path.is_file() else {}
    for name, c, r, prof in FAMILY:
        if only and name not in only:
            continue
        recs[name] = make(name, c, r, prof, wd / name)
        print(name, {k: recs[name]['layout'][k] for k in ('fingers', 'via2_S', 'via2_D', 'm3_area_drawn_um2', 'bbox')})
    path.write_text(json.dumps(recs, indent=1, default=str))
