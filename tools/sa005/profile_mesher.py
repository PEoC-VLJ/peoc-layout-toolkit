"""WP3 evidence: cProfile of network construction (meshing) on PS_NG10, h = 0.15 um.

    python tools/sa005/profile_mesher.py <code_root> <label>

Run once with the sa004-implementation code (git worktree, unmodified) and once with this tree, on
the same GDS and machine; writes docs/SA-005/evidence/wp3_mesher_profile_<label>.json."""
import cProfile, io, json, pstats, sys, time
from pathlib import Path

code = Path(sys.argv[1]).resolve(); label = sys.argv[2]
HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(code))
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding  # noqa: E402
import klayout_power_switch_extractor
assert Path(klayout_power_switch_extractor.__file__).resolve().is_relative_to(code)
s = MosSetup(gate=NetBinding('marker', marker='9002/0'), body=NetBinding('marker', marker='9003/0'), mesh_size_um=0.15)
ex = MosOnResistanceExtraction(HERE / 'Examples/sa005_benchmarks/PS_NG10.gds', load_canonical(), s, workdir=HERE / f'validation/sa005/wp3_{label}')
pr = cProfile.Profile(); pr.enable(); t0 = time.perf_counter()
rec = ex.prepare()
wall = time.perf_counter() - t0; pr.disable()
st = pstats.Stats(pr); st.sort_stats('cumulative')
rows = []
for (f, line, fn), (cc, nc, tt, ct, callers) in st.stats.items():
    rows.append(dict(function=f'{Path(f).name}:{line}({fn})', ncalls=nc, tottime_s=tt, cumtime_s=ct))
rows.sort(key=lambda r: -r['cumtime_s'])
net = ex.network
out = dict(label=label, code_root=str(code), benchmark='PS_NG10', mesh_size_um=0.15, status=rec['status'], wall_s=wall,
           timings_s=rec['timings_s'], triangles=rec['numerics']['triangles'], network_nodes=rec['numerics']['network_nodes'],
           R_matrix_nnz=rec['numerics']['matrix_nnz'],
           mesh_nodes=int(sum(m.node_count for m in net.meshes.values())),
           top_cumulative=rows[:30], top_self=sorted(rows, key=lambda r: -r['tottime_s'])[:20])
(HERE / f'docs/SA-005/evidence/wp3_mesher_profile_{label}.json').write_text(json.dumps(out, indent=1, default=str))
print(label, rec['status'], round(wall, 1), rec['timings_s'].get('mesh_s'))
