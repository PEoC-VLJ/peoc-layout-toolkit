#!/bin/sh
# Migration: branch ancestry and divergence (read-only). Run from the repository root:
#   sh docs/migration/evidence/branch_ancestry.sh > docs/migration/evidence/branch_ancestry.txt
B="origin/main origin/sa008-release origin/sa009-multiprofile origin/sa009-corrections origin/sa010-physics-ml-optimisation origin/rc6-config-hardening"
echo "# git $(git --version | cut -d' ' -f3); HEAD $(git rev-parse HEAD); local branches:"; git branch -vv
echo; echo "# remote-tracking refs (no fetch performed)"; git branch -r -v --no-abbrev
echo; echo "# tags: name tag-object target-commit"; git tag -l --format='%(refname:short) %(objectname) %(*objectname)%(if:equals=commit)%(objecttype)%(then)(lightweight)%(end)'
echo; echo "# tips"; for b in $B; do echo "$b $(git log -1 --format='%h %ad %s' --date=short $b)"; done
echo; echo "# pairwise: merge-base | ahead/behind (left right) | is-ancestor"
for a in $B; do for b in $B; do [ "$a" \< "$b" ] || continue
  mb=$(git merge-base $a $b)
  anc=""; git merge-base --is-ancestor $a $b && anc="$a is ancestor of $b"; git merge-base --is-ancestor $b $a && anc="$b is ancestor of $a"
  echo "$a | $b : mb $(git log -1 --format='%h %s' $mb) | $(git rev-list --left-right --count $a...$b) | $anc"
done; done
echo; echo "# commits on each branch not on origin/main"
for b in $B; do [ $b = origin/main ] && continue; echo "## main..$b"; git log --oneline origin/main..$b | head -60; echo "(total $(git rev-list --count origin/main..$b))"; done
echo; echo "# origin/main..origin/sa010 vs sa009-corrections: commits on SA-010 not on SA-009-C1"; git log --oneline origin/sa009-corrections..origin/sa010-physics-ml-optimisation
echo; echo "# rc6 vs SA-010"; git log --oneline origin/sa010-physics-ml-optimisation..origin/rc6-config-hardening; echo "--"; git log --oneline origin/rc6-config-hardening..origin/sa010-physics-ml-optimisation | head -40
echo; echo "# main-only commits"; for b in $B; do [ $b = origin/main ] && continue; echo "## $b..main"; git log --oneline $b..origin/main; done
echo; echo "# tags contained in"; for t in $(git tag -l); do echo "$t: $(git branch -r --contains $t --format='%(refname:short)' | tr '\n' ' ')"; done
echo; echo "# files changed rc6 vs merge-base with SA-010"; git diff --stat $(git merge-base origin/rc6-config-hardening origin/sa010-physics-ml-optimisation) origin/rc6-config-hardening | tail -15
echo; echo "# files changed on main since merge-base with SA-010"; git diff --stat $(git merge-base origin/main origin/sa010-physics-ml-optimisation) origin/main
