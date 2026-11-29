"""Educational layout library: representative current-density / EM analysis layouts (2D + native 2.5D).

    python tools/sa006/library_examples.py   -> Examples/library/current_density/

PS_NG50 uniform (SA-005 source) and the SA-006 optimised header (Examples/sa006_results/PS_NG50_R1.gds),
fixed current 30 mA, VGS 1.2 V, h 0.15 um, partitioned backend; |K| and EM-utilisation analysis layouts
with ONE shared colour scale per quantity, clipped to the source pad / header / stripe-0 region
(display simplification only; the scale is computed from the whole field of the baseline)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, BENCH, RAW, sha256  # noqa: E402
from klayout_power_switch_extractor.optimisation import provenance  # noqa: E402
from klayout_power_switch_extractor.resistance import field_display as fd, em_screening  # noqa: E402
from klayout_power_switch_extractor.resistance.field_layout_export import write_analysis_layout  # noqa: E402
from klayout_power_switch_extractor.resistance.mos_extraction import MosOnResistanceExtraction, MosSetup, NetBinding  # noqa: E402
from klayout_power_switch_extractor.profiles.canonical import load_canonical  # noqa: E402

OUT = ROOT / 'Examples/library/current_density'
CLIP = (-10.5, -12.5, 12.0, 3.0)
I = 0.03
cases = [('PS_NG50_uniform', BENCH / 'PS_NG50.gds'), ('PS_NG50_optimised_R1', ROOT / 'Examples/sa006_results/PS_NG50_R1.gds')]
OUT.mkdir(parents=True, exist_ok=True)
fields = []
for name, gds in cases:
    provenance.load(gds)                                     # supported / provenance-consistent
    setup = MosSetup(gate=NetBinding('marker', '9002/0'), body=NetBinding('marker', '9003/0'), mesh_size_um=0.15, backend='partitioned')
    x = MosOnResistanceExtraction(gds, load_canonical(), setup, workdir=RAW / 'library' / name)
    x.prepare()
    c = x.solve_fixed_current(I, 1.2, keep_fields=True)
    fs = c['_field']
    fields.append((name, gds, fs, em_screening.screen(fs), c['R_DS_on_ohm']))
manifest = dict(description=__doc__, current_a=I, clip_box_um=CLIP, files={})
for mode in ('sheet_current', 'em_utilisation'):
    base = fd.display_records(fields[0][2], mode, None, em_report=fields[0][3])['scale']
    scale = fd.ColourScale(base.vmin, base.vmax, base.signed, base.nbins, base.unit, fixed=True)
    for name, gds, fs, em, R in fields:
        stem = OUT / f'{name}_{mode}'
        write_analysis_layout(fs, mode, stem.with_suffix('.gds'), scale=scale, em_report=em, lyd25_path=stem.with_suffix('.lyd25'),
                              mapping_path=Path(str(stem) + '_mapping.json'), title=f'{name} {mode} at {I * 1e3:g} mA', clip_box=CLIP)
        manifest['files'][stem.name] = dict(source_gds=str(Path(gds).relative_to(ROOT)), source_sha256=sha256(gds), R_DS_on_ohm=R,
                                           mode=mode, scale=[scale.vmin, scale.vmax, scale.unit], analysis_gds=stem.with_suffix('.gds').name,
                                           script=stem.with_suffix('.lyd25').name, gds_bytes=stem.with_suffix('.gds').stat().st_size)
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf8')
print(json.dumps({k: (v['R_DS_on_ohm'], v['gds_bytes']) for k, v in manifest['files'].items()}, indent=1))
