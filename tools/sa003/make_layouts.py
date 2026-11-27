"""Generate the SA-003 realistic layouts with the official PCells (see pcell_runtime.py)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pcell_runtime import run_klayout, ROOT, sha256  # noqa: E402

OUT = ROOT / 'Examples/sa003_nmos'


def make(name, w_um, l_um, ng, route_um=8.0, workdir=None, extra_pmos=0):
    OUT.mkdir(parents=True, exist_ok=True)
    gds, cdl = OUT / f'{name}.gds', OUT / f'{name}.cdl'
    rec = run_klayout(Path(__file__).with_name('klayout_make_nmos.py'),
                      dict(out=gds, cdl=cdl, cell=name, w_um=w_um, l_um=l_um, ng=ng, route_um=route_um, extra_pmos=extra_pmos), workdir=workdir)
    line = next(l for l in rec['stdout'].splitlines() if l.startswith('PEOC_LAYOUT'))
    rec.update(layout=line, gds_sha256=sha256(gds), cdl_sha256=sha256(cdl))
    return rec


if __name__ == '__main__':
    import tempfile
    wd = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix='peoc_pc_'))
    recs = {}
    for name, w, l, ng, pm in [('NMOS_NG10_W5_L013', 50, 0.13, 10, 0), ('NMOS_NG1_W5_L013', 5, 0.13, 1, 0),
                               ('NMOS_NG10_PLUS_PMOS', 50, 0.13, 10, 1)]:
        recs[name] = make(name, w, l, ng, workdir=wd / name, extra_pmos=pm)
        print(name, recs[name]['layout'])
    (OUT / 'generation.json').write_text(json.dumps(recs, indent=1, default=str))
