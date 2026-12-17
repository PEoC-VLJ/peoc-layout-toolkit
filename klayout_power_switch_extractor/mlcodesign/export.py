"""Non-destructive export of a Multilayer & Via co-design candidate (decision s.6 E): a byte copy of the generated GDS plus a
manifest (resources, geometry identity, configuration, provenance, verification status, results).

The manifest states the candidate's ACTUAL verification status: VERIFIED only for bytes with a pinned DRC/LVS bundle; a new
candidate is exported as NOT_VERIFIED (construction-level rule check only) and must pass the pinned DRC/LVS decks before any
use. Refuses: an existing target or manifest, a target equal to a reference / source / the candidate itself, a stale
candidate (bytes or geometry differ from the prepared record) and a candidate that is not construction-LEGAL."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from ..codesign.family import ROOT
from ..multilayer.resources import sha256
from .references import NG50_SOURCE, REFERENCES
from .verification import status_of

EXPORTABLE = ('LEGAL', 'NOT_REPRESENTABLE')     # NOT_REPRESENTABLE: legal construction whose evaluation is unavailable


class ExportRefused(ValueError):
    pass


def protected_paths():
    return {(ROOT / r['gds']).resolve() for r in REFERENCES.values()} | {(ROOT / NG50_SOURCE).resolve()}


def export_candidate(cand, target, *, config=None, results=None, provenance=None):
    from ..codesign.job import candidate_snapshot
    src = Path(cand.get('gds') or '')
    target = Path(target)
    if not src.is_file():
        raise ExportRefused('the candidate GDS does not exist (prepare the candidates first)')
    if target.resolve() in protected_paths() or target.resolve() == src.resolve():
        raise ExportRefused('refusing to write over a reference, a source layout or the candidate itself')
    man_path = Path(str(target) + '.manifest.json')
    if target.exists() or man_path.exists():
        raise ExportRefused(f'{target} (or its manifest) already exists: choose a new file (export never overwrites)')
    if cand.get('status') not in EXPORTABLE:
        raise ExportRefused(f"candidate status {cand.get('status')} is not exportable ({'; '.join(cand.get('reasons') or []) or '-'})")
    h = sha256(src)
    if h != cand.get('gds_sha256'):
        raise ExportRefused(f'stale candidate: file SHA-256 {h[:12]} != recorded {str(cand.get("gds_sha256"))[:12]} (prepare again)')
    snap = (cand.get('snapshot') or {}).get('snapshot')
    if snap and candidate_snapshot(src).get('snapshot') != snap:
        raise ExportRefused('the candidate file geometry differs from the prepared snapshot (prepare again)')
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    if sha256(target) != h:
        target.unlink(missing_ok=True)
        raise ExportRefused('copy verification failed (bytes differ); nothing exported')
    ver = status_of(h)
    man = dict(schema='peoc.sa013.mlcodesign_export/1', exported=time.strftime('%Y-%m-%dT%H:%M:%S'), file=target.name, sha256=h,
               candidate={k: cand.get(k) for k in ('name', 'organisation', 'recipe', 'recipe_text', 'contract', 'resource_class', 'status',
                                                   'reasons', 'spec', 'allocation', 'construction', 'representability', 'budget',
                                                   'external_preservation', 'prediction', 'via_groups')},
               verification=ver,
               verification_note=('VERIFIED: a pinned DRC/LVS bundle exists on exactly these bytes' if ver['status'] == 'VERIFIED' else
                                  'NOT VERIFIED: construction-level rule check only; run the pinned SG13G2 DRC and LVS decks before any use'),
               geometry_snapshot=cand.get('snapshot'), config=config, provenance=provenance, results=results,
               scope='static matched-current FEM-PSP extraction; EM is a scoped screen, not a reliability sign-off; no silicon, '
                     'fabrication, efficiency or dynamic claim; not a fabrication-ready chip (isolated device test cell)')
    man_path.write_text(json.dumps(man, indent=1, default=str) + '\n', encoding='utf8', newline='\n')
    return man
