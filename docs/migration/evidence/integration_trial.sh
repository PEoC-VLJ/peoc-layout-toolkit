#!/bin/sh
# Trial of the branch-integration plan in a THROWAWAY clone outside the repository (no ref of the real repository changes).
#   sh docs/migration/evidence/integration_trial.sh > docs/migration/evidence/integration_trial.txt
# Sequence: develop = SA-009-C1 (6959fc6) -> merge main (README) -> merge byte-integrity commit -> merge rc6
#           -> merge SA-010; and release candidate line = develop before SA-010. Conflicts are listed, not resolved.
REPO=$(pwd)
W=/c/Users/jduro/peoc_work/migration/integration_trial_$(date +%s)
git clone -q --no-checkout "$REPO" $W && cd $W || exit 1
git config core.autocrlf false; git config user.name trial; git config user.email trial@invalid
git fetch -q "$REPO" 'refs/remotes/origin/*:refs/remotes/src/*' 'refs/tags/*:refs/tags/*'
STAGE=$(ls -d /c/Users/jduro/peoc_work/migration/gitattr_check_* 2>/dev/null | tail -1)
[ -n "$STAGE" ] && git fetch -q "$STAGE/B" gitattr-check:refs/heads/gitattr-src
m() { # merge $1 into current branch, report
  if git merge -q --no-ff --no-edit "$1" >/dev/null 2>&1; then echo "  merge $1: CLEAN -> $(git rev-parse --short HEAD)"
  else echo "  merge $1: CONFLICT in: $(git diff --name-only --diff-filter=U | tr '\n' ' ')"; git merge --abort; fi
}
echo "# step 1: develop at origin/sa009-corrections"
git checkout -q -b develop src/sa009-corrections; echo "  develop = $(git rev-parse --short HEAD)"
echo "# step 2: merge academic main (README)"; m src/main
echo "  README.md == main's README: $(git diff --quiet src/main HEAD -- README.md && echo yes || echo NO)"
echo "# step 3: byte-integrity commit rebuilt on develop (cherry-pick of the throwaway staging commit; touches .gitattributes + tests/test_source_layout.py)"
echo "  test_source_layout.py identical at 6959fc6 and 76593fa: $(git diff --quiet src/sa009-corrections src/sa010-physics-ml-optimisation -- tests/test_source_layout.py && echo yes || echo NO)"
if [ -n "$STAGE" ]; then git cherry-pick gitattr-src >/dev/null 2>&1 && echo "  cherry-pick: CLEAN -> $(git rev-parse --short HEAD)" || { echo "  cherry-pick: CONFLICT"; git cherry-pick --abort; }; fi
echo "# step 4: release line = develop + rc6 (no SA-010)"
BASE_DEV=$(git rev-parse HEAD); echo "  develop base for the two lines = $(git rev-parse --short HEAD)"
git checkout -q -b release-trial develop; m src/rc6-config-hardening
echo "  release-trial contains SA-010 tip 76593fa: $(git merge-base --is-ancestor src/sa010-physics-ml-optimisation HEAD && echo YES || echo no); SA-010-only files in release-trial: $(git diff --name-only src/sa009-corrections HEAD | grep -c -i sa010 || true)"
echo "  main fast-forwardable to release-trial: $(git merge-base --is-ancestor src/main HEAD && echo yes || echo no)"
echo "# step 5: develop + rc6 + SA-010 (after closeout)"
git checkout -q develop; m src/rc6-config-hardening; m src/sa010-physics-ml-optimisation
echo "# alternative order: SA-010 first, then rc6"
git checkout -q -b alt $BASE_DEV; m src/sa010-physics-ml-optimisation; m src/rc6-config-hardening
echo "# tags reachable from final develop"
git checkout -q develop
for t in $(git tag -l); do printf '  %s %s\n' "$t" "$(git merge-base --is-ancestor $t develop && echo reachable || echo NOT-REACHABLE)"; done
echo "# tags unchanged (object ids equal to the real repository)"
for t in $(git tag -l); do [ "$(git rev-parse $t)" = "$(git -C "$REPO" rev-parse $t)" ] || echo "  CHANGED $t"; done; echo "  checked $(git tag -l | wc -l) tags"
echo "# branches fully contained in final develop"
for b in $(git branch -r --format='%(refname:short)' | grep '^src/' | grep -v HEAD); do printf '  %s %s\n' "$b" "$(git merge-base --is-ancestor $b develop && echo contained || echo NOT-contained)"; done
echo "  alt and develop trees identical: $(git diff --quiet alt develop && echo yes || echo NO)"
echo "# final develop tree vs SA-010 tip (files that differ)"; git diff --stat src/sa010-physics-ml-optimisation develop | tail -12
echo "workdir: $W (throwaway; delete after review)"
