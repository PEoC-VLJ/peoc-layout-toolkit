"""rc6 scope preservation and SA-010 exclusion check (SA decision rc6_GUI_implementation_assessment, s.5).

    python tools/rc6/check_scope_rc6.py <tested commit>
"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = '0b4017f'
TESTED = sys.argv[1]


def git(*a):
    r = subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip(), r.returncode


out = dict(baseline=git('rev-parse', BASE)[0], tested_commit=git('rev-parse', TESTED)[0], head=git('rev-parse', 'HEAD')[0])
changed = git('diff', '--name-only', BASE, 'HEAD')[0].splitlines()
out['changed_files'] = changed
out['changed_outside_docs_tests_tools'] = [f for f in changed if not f.startswith(('docs/', 'tests/test_rc6', 'tools/rc6/'))]
protected = ['src', 'IHP-Open-PDK-main', 'third_party', 'runtime', 'Examples', 'resources',
             'klayout_power_switch_extractor/core', 'klayout_power_switch_extractor/geometry',
             'klayout_power_switch_extractor/resistance', 'klayout_power_switch_extractor/profiles',
             'klayout_power_switch_extractor/optimisation', 'klayout_power_switch_extractor/reporting',
             'klayout_power_switch_extractor/ui/extraction_job.py', 'klayout_power_switch_extractor/deployment.py']
out['protected_paths'] = protected
out['protected_paths_changed'] = git('diff', '--name-only', BASE, 'HEAD', '--', *protected)[0].splitlines()
hist = git('diff', '--name-only', '--diff-filter=MDR', BASE, 'HEAD', '--', 'docs/SA-*', 'docs/directives/SA-*')[0].splitlines()
out['historical_records_added_as_copies'] = git('diff', '--name-only', '--diff-filter=A', BASE, 'HEAD', '--', 'docs/SA-*', 'docs/directives/SA-*')[0].splitlines()
out['historical_evidence_changed'] = hist
out['gds_changed'] = [f for f in changed if f.lower().endswith(('.gds', '.oas', '.gds.gz'))]
sa = git('log', '--format=%H', 'origin/develop', '^origin/main', '-i', '--grep=SA-010')[0].splitlines()
sa += [git('rev-parse', c)[0] for c in ('4f5a0a4', 'ac100a0')]
sa = sorted(set(sa))
out['sa010_commits_checked'] = len(sa)
out['sa010_commits_in_head'] = [c for c in sa if git('merge-base', '--is-ancestor', c, 'HEAD')[1] == 0]
out['develop_tip'] = git('rev-parse', 'origin/develop')[0]
out['develop_tip_in_head'] = git('merge-base', '--is-ancestor', 'origin/develop', 'HEAD')[1] == 0
out['develop_commits_not_in_head'] = len(git('rev-list', 'origin/develop', '^HEAD')[0].splitlines())
tree = git('ls-tree', '-r', '--name-only', 'HEAD')[0].splitlines()
out['sa010_paths_in_tree'] = [f for f in tree if 'sa010' in f.lower() or 'sa-010' in f.lower()]
out['sa010_refs_in_code_tests'] = git('grep', '-il', '-e', 'SA-010', '-e', 'sa010', '-e', 'method_c', 'HEAD', '--',
                                       'klayout_power_switch_extractor', 'src', 'tests', 'Testing', 'tools', ':!tools/rc6/run_release_regression_rc6.py')[0].splitlines()
out['sa010_ref_excluded'] = 'tools/rc6/run_release_regression_rc6.py: docstring states no SA-010 content'
out['main_tip'] = git('rev-parse', 'origin/main')[0]
out['PASS'] = (not out['protected_paths_changed'] and not out['historical_evidence_changed'] and not out['gds_changed']
               and not out['sa010_commits_in_head'] and not out['develop_tip_in_head'] and not out['sa010_paths_in_tree']
               and not out['sa010_refs_in_code_tests']
               and all(f.startswith('klayout_power_switch_extractor/ui/') for f in out['changed_outside_docs_tests_tools']))
dst = ROOT / 'docs/rc6_hardening/release_regression/scope_sa010.json'
dst.write_text(json.dumps(out, indent=1), encoding='utf8')
print(json.dumps({k: v for k, v in out.items() if k not in ('changed_files', 'protected_paths')}, indent=1))
