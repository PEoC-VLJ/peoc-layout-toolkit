"""SA-012 final review package (scientific review gate after the pilot assessment).

    python tools/sa012/package_final.py  -> validation/sa012/review/SA-012_final_review.zip (+ .sha256)
                                            docs/SA-012/final/review_manifest.json

Contents: the three SA-012 decisions, all of docs/SA-012 (pilot evidence unchanged, corrective, WP5, final), the SA-012
tools, the co-design and exact-area code, the SA-012 tests, the SA-012 example layouts and the raw corrective phase
records (evaluator cache records and run logs; no field exports). The pilot manifest docs/SA-012/review_manifest.json
is included unchanged."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ['docs/directives/SA-012_plan_acceptance.md', 'docs/directives/SA-012_interim_assessment.md',
           'docs/directives/SA-012_pilot_assessment.md', 'docs/SA-012', 'tools/sa012', 'Examples/sa012',
           'klayout_power_switch_extractor/codesign', 'klayout_power_switch_extractor/ui/codesign_panel.py',
           'klayout_power_switch_extractor/ui/codesign_worker.py', 'klayout_power_switch_extractor/optimisation/exact_area.py',
           'klayout_power_switch_extractor/optimisation/finger_model.py', 'klayout_power_switch_extractor/optimisation/evaluate.py',
           'tests/test_sa012_analytic.py', 'tests/test_sa012_exact_area.py', 'tests/test_sa012_codesign.py', 'tests/test_sa006_mos.py']
RAW = ['validation/sa012/corrective/run.log', 'validation/sa012/codesign_gui/run.log']
RAW_GLOBS = ['validation/sa012/corrective/**/cache/*.json']
OUT = ROOT / 'validation/sa012/review'
MAN = ROOT / 'docs/SA-012/final/review_manifest.json'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    files = []
    for inc in INCLUDE:
        p = ROOT / inc
        files += sorted(f for f in (p.rglob('*') if p.is_dir() else [p]) if f.is_file() and '__pycache__' not in f.parts and f != MAN)
    files += [ROOT / r for r in RAW if (ROOT / r).is_file()]
    for g in RAW_GLOBS:
        files += sorted(ROOT.glob(g))
    rel = lambda f: str(f.relative_to(ROOT)).replace('\\', '/')
    rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    man = dict(schema='peoc.sa012.final_review_manifest/1', revision=rev,
               note='raw phase records (validation/...) are git-ignored and shipped in the ZIP only', files={rel(f): sha(f) for f in files})
    MAN.parent.mkdir(parents=True, exist_ok=True)
    MAN.write_text(json.dumps(man, indent=1) + '\n', encoding='utf8', newline='\n')
    OUT.mkdir(parents=True, exist_ok=True)
    z = OUT / 'SA-012_final_review.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in files + [MAN]:
            zi = zipfile.ZipInfo(rel(f), date_time=(2026, 12, 7, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, f.read_bytes())
    h = sha(z)
    (OUT / 'SA-012_final_review.zip.sha256').write_text(f'{h}  SA-012_final_review.zip\n', encoding='utf8', newline='\n')
    print(len(files) + 1, 'files', z.stat().st_size, h)


if __name__ == '__main__':
    main()
