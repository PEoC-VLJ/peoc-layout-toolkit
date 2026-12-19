"""rc7 final decision s.2: replace the machine-specific absolute `source_gds` path in the ten provenance sidecars
Examples/sa006_results/*.json with the repository-relative path of the same source layout. Nothing else changes.

Before: records each file's SHA-256 and git blob, and confirms the blob is recoverable from the accepted tags.
After: verifies byte-for-byte that only the `source_gds` value changed, that the parsed records are otherwise equal,
that the new path is relative, contained and names a file whose SHA-256 equals the recorded `source_sha256`.
Writes docs/release/rc7/sidecar_correction.json (old values only as SHA-256, no personal identifiers).

    C:\\Python313\\python.exe tools/rc7/correct_sa006_sidecars.py
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / 'Examples' / 'sa006_results'
OUT = ROOT / 'docs' / 'release' / 'rc7' / 'sidecar_correction.json'
TAGS = ['sa006-implementation', 'v0.5.0rc6', 'v0.5.0rc7']
FIELD = re.compile(rb'("source_gds"\s*:\s*)"((?:[^"\\]|\\.)*)"')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)


def main():
    rows, ok = [], True
    for f in sorted(RES.glob('*.json')):
        rel = f.relative_to(ROOT).as_posix()
        old = f.read_bytes()
        blob = git('hash-object', str(f)).stdout.strip()
        recoverable = {t: git('rev-parse', f'{t}:{rel}').stdout.strip() == blob for t in TAGS}
        rec = json.loads(old)
        src_old = rec['source_gds']
        m = [x for x in FIELD.finditer(old)]
        assert len(m) == 1, rel
        if not Path(src_old.replace('\\', '/')).is_absolute():
            rows.append(dict(file=rel, status='ALREADY_RELATIVE', sha256=sha(old)))
            continue
        tail = src_old.replace('\\', '/').split('/')
        k = tail.index('Examples')                               # the repository-relative part of the old path
        new_rel = '/'.join(tail[k:])
        target = ROOT / new_rel
        assert target.resolve().is_file() and ROOT in target.resolve().parents, new_rel
        assert sha(target.read_bytes()) == rec['source_sha256'], f'{rel}: source identity differs'
        new = old[:m[0].start(2)] + new_rel.encode() + old[m[0].end(2):]
        new_rec = json.loads(new)
        only_field = {k: v for k, v in rec.items() if k != 'source_gds'} == {k: v for k, v in new_rec.items() if k != 'source_gds'}
        same_outside = old[:m[0].start(2)] == new[:m[0].start(2)] and old[m[0].end(2):] == new[m[0].start(2) + len(new_rel):]
        ok &= only_field and same_outside and all(recoverable.values())
        f.write_bytes(new)
        rows.append(dict(file=rel, field='source_gds', old_sha256=sha(old), old_git_blob=blob,
                         old_recoverable_from_tags=recoverable,
                         old_value='absolute path of a former local working copy (withheld; SHA-256 of the string below)',
                         old_value_sha256=sha(src_old.encode('utf8')), new_value=new_rel, new_sha256=sha(new),
                         source_sha256_matches_new_path=True, only_this_field_changed=only_field,
                         bytes_outside_value_identical=same_outside, line_endings_crlf_kept=old.count(b'\r\n') == new.count(b'\r\n')))
    OUT.write_text(json.dumps(dict(schema='peoc.rc7_sidecar_correction/1',
                                   decision='docs/directives/RC7_final_publication_authorisation.md s.2',
                                   dependent_records_not_modified=['docs/SA-008/evidence/baseline_before.json',
                                                                   'docs/SA-008/evidence/baseline_after.json',
                                                                   'docs/rc6_hardening/release/release-manifest.json'],
                                   dependent_note='historical records of the original bytes; they keep the old SHA-256 values, which remain valid for the tagged history',
                                   files=rows, PASS=bool(ok)), indent=1) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(dict(PASS=bool(ok), files=len(rows), changed=sum('new_value' in r for r in rows)), indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
