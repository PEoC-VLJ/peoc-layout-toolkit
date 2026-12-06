"""SA-010 closeout, point 5: preserve the retained raw pilot records (solver records + search ledgers) next to the closeout.

    python docs/SA-010/closeout/pack_raw_records.py

Packs ONLY the JSON records (cache_init/, cache_fine/, method_*/cache/, method_*/archive.json) of each case into
docs/SA-010/closeout/raw_records_<case>.tar.gz with a SHA-256 manifest (raw_records_manifest.json). GDS files, ngspice decks
and solver scratch are not packed. The source folders are only read (the NG50 folder is the OneDrive archive, kept intact).
Files are added in sorted order with fixed metadata (mtime 0, uid/gid 0) so the archive is reproducible."""
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOTS = {'PS_NG50': Path('C:/Users/jduro/OneDrive - KU Leuven/2.- Master/1.3 PEC/Project/validation/sa010/pilot/PS_NG50'),
         'PS_NG200': Path('C:/Users/jduro/peoc_work/sa010/PS_NG200')}


def members(root):
    for f in sorted(root.rglob('*.json')):
        rel = f.relative_to(root)
        top = rel.parts[0]
        if top in ('cache_init', 'cache_fine') or (top.startswith('method_') and (rel.parts[1] == 'cache' or rel.name == 'archive.json')):
            yield f, rel


manifest = {}
for case, root in ROOTS.items():
    files = {}
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as gz, tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for f, rel in members(root):
            data = f.read_bytes()
            files[f'{case}/{rel.as_posix()}'] = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            ti = tarfile.TarInfo(f'{case}/{rel.as_posix()}'); ti.size = len(data); ti.mtime = 0; ti.uid = ti.gid = 0; ti.mode = 0o644
            tar.addfile(ti, io.BytesIO(data))
    out = OUT / f'raw_records_{case}.tar.gz'
    out.write_bytes(buf.getvalue())
    manifest[case] = dict(source=str(root), archive=out.name, archive_sha256=hashlib.sha256(buf.getvalue()).hexdigest(),
                          archive_bytes=len(buf.getvalue()), files=len(files), raw_bytes=sum(v['bytes'] for v in files.values()), members=files)
(OUT / 'raw_records_manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf8')
print(json.dumps({c: {k: v for k, v in m.items() if k != 'members'} for c, m in manifest.items()}, indent=1))
