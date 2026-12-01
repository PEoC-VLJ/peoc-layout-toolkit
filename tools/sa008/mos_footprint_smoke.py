"""SA-008 WP2: MOSFET prepare() footprint conformity on NMOS_NG1 and PS_NG10 (prepare only, no PSP solve).

    python tools/sa008/mos_footprint_smoke.py -> docs/SA-008/evidence/test_c_mos_prepare.json"""
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosSetup, NetBinding, MosOnResistanceExtraction  # noqa: E402

WORK = ROOT / 'validation/sa008/mos_prepare'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def one(name, gds, **kw):
    h0 = sha(gds); t = time.perf_counter()
    st = MosSetup(gate=NetBinding('marker', '9002/0'), body=NetBinding('marker', '9003/0'), **kw)
    p = MosOnResistanceExtraction(gds, load_canonical(), st, workdir=WORK / name).prepare()
    fc = p.get('footprint_conformity') or {}
    return dict(case=name, gds=str(Path(gds).relative_to(ROOT)), status=p['status'], diagnostics=p.get('diagnostics'),
                conformity_status=fc.get('status'), finger_groups_checked=fc.get('finger_groups_checked'),
                finger_groups_max_symdiff=fc.get('finger_groups_max_symmetric_difference_relative'),
                probes={n: (v['status'], v['max_piece_symmetric_difference_relative']) for n, v in (fc.get('terminals') or {}).items()},
                source_unchanged=sha(gds) == h0, wall_s=time.perf_counter() - t)


def main():
    rows = [one('NMOS_NG1', ROOT / 'Examples/sa003_nmos/NMOS_NG1_W5_L013.gds', mesh_size_um=0.15),
            one('PS_NG10', ROOT / 'Examples/sa005_benchmarks/PS_NG10.gds', mesh_size_um=0.15, backend='partitioned')]
    out = ROOT / 'docs/SA-008/evidence/test_c_mos_prepare.json'
    out.write_text(json.dumps(dict(schema='peoc.sa008.mos_prepare/1', cases=rows), indent=1, default=str), encoding='utf8')
    for r in rows:
        print(r['case'], r['status'], r['conformity_status'], r['finger_groups_checked'], r['finger_groups_max_symdiff'], r['probes'],
              round(r['wall_s'], 1), r['diagnostics'][:1] if r['status'] != 'PREPARED' else '')


if __name__ == '__main__':
    main()
