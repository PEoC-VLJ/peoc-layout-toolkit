"""Non-destructive export of a selected co-design candidate: a byte copy of the evaluated/verified GDS plus a manifest.

Refuses: an existing target file, a target equal to any source/anchor/baseline layout, and a candidate whose bytes no
longer match the recorded identity (stale)."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from .family import ROOT, VERIFIED, FAMILY, sha256
from .verification import BASELINES, status_of


class ExportRefused(ValueError):
    pass


def protected_paths():
    ps = [ROOT / v['gds'] for v in VERIFIED.values()] + [ROOT / b['gds'] for b in BASELINES.values()] + [ROOT / FAMILY['anchor']]
    return {p.resolve() for p in ps}


def export_candidate(design, target, *, result=None, profile_digest=None, provenance=None):
    """design: public design record (gds, gds_sha256, identity, ...). result: optional evaluation summary to record.
    -> manifest dict. The manifest is written next to the GDS as <target>.manifest.json."""
    src = Path(design.get('gds') or '')
    target = Path(target)
    if not src.is_file():
        raise ExportRefused('the candidate GDS does not exist (generate the design first)')
    if target.resolve() in protected_paths() or target.resolve() == src.resolve():
        raise ExportRefused('refusing to write over a source, anchor, baseline or the candidate itself')
    man_path = Path(str(target) + '.manifest.json')
    if target.exists() or man_path.exists():
        raise ExportRefused(f'{target} (or its manifest) already exists: choose a new file (export never overwrites)')
    if (design.get('verification') or {}).get('status') not in (None, 'VERIFIED') or design.get('status') not in (None, 'GENERATED'):
        raise ExportRefused('the candidate is not a successfully generated, VERIFIED design')
    h = sha256(src)
    if h != design.get('gds_sha256'):
        raise ExportRefused(f'stale candidate: file SHA-256 {h[:12]} != recorded {str(design.get("gds_sha256"))[:12]} (generate again)')
    ver = status_of(h)
    snap = (design.get('snapshot') or {}).get('snapshot')
    if snap:                                            # the bytes on disk must still be the evaluated geometry
        from ..codesign.job import candidate_snapshot
        if candidate_snapshot(src).get('snapshot') != snap:
            raise ExportRefused('the candidate file geometry differs from the prepared snapshot (generate again)')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    if sha256(target) != h:
        target.unlink(missing_ok=True)
        raise ExportRefused('copy verification failed (bytes differ); nothing exported')
    man = dict(schema='peoc.sa012.codesign_export/1', exported=time.strftime('%Y-%m-%dT%H:%M:%S'), file=str(target), sha256=h,
               design={k: design.get(k) for k in ('name', 'organisation', 'kind', 'kind_text', 'geometry_hash', 'heights_um', 'repair_jog',
                                                  'area_error_dbu2', 'targets_dbu2', 'identity')},
               family=FAMILY['id'], verification=ver, profile_digest=profile_digest, geometry_snapshot=design.get('snapshot'),
               provenance=provenance,
               result=result, scope='static matched-current FEM-PSP extraction; EM is a scoped screen, not a reliability sign-off; '
                                    'no silicon, fabrication, efficiency or dynamic claim')
    man_path.write_text(json.dumps(man, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    return man
