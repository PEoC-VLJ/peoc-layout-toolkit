"""Verify every file/folder referenced in the handover documents exists (final delivery, erratum E5).

    python tools/sa008/check_doc_refs.py [doc ...] -> docs/SA-008/evidence/demo_reference_check.json

A reference is a backticked token that looks like a repository path (contains '/' or ends in a known extension), or a
screenshot file name listed in a table (resolved under docs/SA-008/screenshots/). Glob patterns (*, <name>) are expanded."""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ['docs/SA-008/DEMO_GUIDE.md', 'docs/DELIVERY.md', 'docs/SA-008/USER_GUIDE.md', 'docs/SA-008/ACCEPTANCE_TEST.md', 'README.md']
EXT = ('.gds', '.json', '.md', '.py', '.png', '.lym', '.ps1', '.lyp', '.lyd25', '.zip', '.xml', '.cdl')
SEARCH = ['', 'docs/SA-008/screenshots/raw/', 'docs/SA-008/figures/', 'Examples/', 'docs/SA-008/', 'docs/SA-008/evidence/']


def candidates(text):
    for tok in re.findall(r'`([^`]+)`', text):
        tok = tok.strip()
        if ' ' in tok or tok.startswith(('python ', 'powershell', 'git ', '%', '-', '.')) or re.fullmatch(r'\d+/\d+', tok):
            continue                                   # commands, extension fragments, layer/datatype pairs
        if '/' in tok or tok.endswith(EXT):
            yield tok


def resolve(tok):
    t = tok.replace('\\', '/').rstrip('/')
    t = re.sub(r'<[^>]+>', '*', t)
    for base in SEARCH:
        hits = glob.glob(str(ROOT / (base + t)))
        if hits:
            return base + t, len(hits)
    if '/' not in t:                                   # bare file name: must be unique in the examples/docs tree
        hits = glob.glob(str(ROOT / 'Examples' / '**' / t), recursive=True) + glob.glob(str(ROOT / 'docs' / '**' / t), recursive=True)
        if len(hits) == 1:
            return Path(hits[0]).relative_to(ROOT).as_posix(), 1
    return None, 0


def main():
    docs = sys.argv[1:] or [d for d in DOCS if (ROOT / d).is_file()]
    out = dict(schema='peoc.sa008.doc_refs/1', documents={})
    bad = 0
    for d in docs:
        text = (ROOT / d).read_text(encoding='utf8')
        rows = []
        for tok in dict.fromkeys(candidates(text)):
            path, n = resolve(tok)
            rows.append(dict(reference=tok, resolved=path, matches=n, ok=n > 0))
            bad += n == 0
        out['documents'][d] = dict(references=len(rows), missing=[r['reference'] for r in rows if not r['ok']], rows=rows)
    out['all_found'] = bad == 0
    (ROOT / 'docs/SA-008/evidence/demo_reference_check.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    for d, v in out['documents'].items():
        print(d, v['references'], 'missing:', v['missing'])


if __name__ == '__main__':
    main()
