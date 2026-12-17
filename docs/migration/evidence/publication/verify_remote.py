"""Remote-state gates for the publication directive (2026-12-06 §3-§5). Read-only.
Usage: python -I verify_remote.py <repo> <phase: branches|tags|final> <out.json>"""
import json, subprocess, sys
repo, phase, out = sys.argv[1:4]
sys.path.insert(0, 'C:/Users/jduro/peoc_work/consolidation')
DEV = '641b1d8bf12fc6340327c9c7a53a0074cfa735b5'
RC6 = '0b4017fafc8d2f037f290371ba9437513676ba2c'
MAIN = 'c749d8bbc287601261e72816aa5c89418b433300'
SA009C1 = '6959fc6376f6eaf4c96e451f914bf19609c022b3'
SA010 = 'ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5'
RETIRE = {'sa008-release': 'd30580c1531a37f098a5d42d4f7ca4f49144a63e', 'sa009-multiprofile': 'f3164ede47f2547935ed62b5e4d53d63a2e2b39b',
          'sa009-corrections': SA009C1, 'sa010-physics-ml-optimisation': SA010}
NEWTAGS = {'sa009-c1': SA009C1, 'sa010-pilot-closeout': 'f9442577ace32d0ff091be89fea6aa4eee7ef920'}
src = open('C:/Users/jduro/peoc_work/consolidation/verify_integration.py', encoding='utf8').read()
EXPECTED_TAGS = eval(src[src.index('EXPECTED_TAGS = {') + len('EXPECTED_TAGS = '):src.index('}\nPROTECTION_PATHS') + 1])

def git(*a, ok=(0,)):
    r = subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True)
    if r.returncode not in ok:
        raise RuntimeError(f'git {a}: {r.stderr}')
    return r.stdout.strip(), r.returncode
anc = lambda a, b: git('merge-base', '--is-ancestor', a, b, ok=(0, 1))[1] == 0

ls = {}
for line in git('ls-remote', 'origin')[0].splitlines():
    sha, ref = line.split('\t'); ls[ref] = sha
heads = {r[len('refs/heads/'):]: s for r, s in ls.items() if r.startswith('refs/heads/')}
tags = {}
for r, s in ls.items():
    if r.startswith('refs/tags/'):
        n = r[len('refs/tags/'):]
        if n.endswith('^{}'):
            tags.setdefault(n[:-3], [None, None])[1] = s
        else:
            tags.setdefault(n, [None, None])[0] = s
tags = {k: (v[0], v[1] or v[0]) for k, v in tags.items()}
G, D = {}, {'remote_heads': heads, 'remote_tags': tags}
def gate(n, c): G[n] = bool(c)

exp_heads = {'main': MAIN, 'develop': DEV, 'rc6-config-hardening': RC6}
if phase in ('branches', 'tags'):
    exp_heads.update(RETIRE)
gate(f'remote branch set and tips exactly as expected ({phase})', heads == exp_heads)
for b, s in exp_heads.items():
    fetched = git('rev-parse', f'refs/remotes/origin/{b}', ok=(0, 128))
    gate(f'fetched origin/{b} == ls-remote', fetched[1] == 0 and fetched[0] == s)
gate('remote HEAD (default) -> main tip', ls.get('HEAD') == MAIN)
orig = {k: tags.get(k) for k in EXPECTED_TAGS}
gate('14 original tags unchanged remotely (object + peeled)', orig == EXPECTED_TAGS)
loc = {}
for line in git('for-each-ref', '--format=%(refname:short) %(objectname) %(*objectname)', 'refs/tags')[0].splitlines():
    p = line.split(); loc[p[0]] = (p[1], p[2] if len(p) > 2 else p[1])
gate('14 original tags unchanged locally', {k: loc.get(k) for k in EXPECTED_TAGS} == EXPECTED_TAGS)
if phase == 'branches':
    gate('remote tag count 14', len(tags) == 14)
else:
    gate('remote tag count 16', len(tags) == 16)
    for t, c in NEWTAGS.items():
        typ = git('cat-file', '-t', tags[t][0])[0] if t in tags else None
        gate(f'{t}: remote annotated tag object == local, peeled -> {c[:7]}', t in tags and typ == 'tag' and tags[t][1] == c and loc.get(t) == tags[t])
        D[f'{t}_message'] = git('tag', '-l', '--format=%(contents)', t)[0]
sa010_commits = git('rev-list', f'{SA009C1}..{SA010}')[0].split()
rc6_anc = set(git('rev-list', RC6)[0].split())
gate('15 SA-010 commits absent from published rc6 ancestry', len(sa010_commits) == 15 and not (rc6_anc & set(sa010_commits)))
gate('SA-010 tip not ancestor of rc6', not anc(SA010, RC6))
gate('rc6 not ancestor of develop', not anc(RC6, DEV))
for b, s in RETIRE.items():
    gate(f'{b} tip {s[:7]} is ancestor of published develop', anc(s, DEV))
gate('main ancestor of develop and of rc6', anc(MAIN, DEV) and anc(MAIN, RC6))
res = dict(phase=phase, gates=G, details=D, all_pass=all(G.values()))
json.dump(res, open(out, 'w'), indent=1)
for k, v in G.items():
    print(('PASS ' if v else 'FAIL ') + k)
print('ALL PASS' if res['all_pass'] else 'SOME GATE FAILED'); sys.exit(0 if res['all_pass'] else 1)
