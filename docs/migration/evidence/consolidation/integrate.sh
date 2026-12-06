#!/usr/bin/env bash
# Repository consolidation (directive 2026-12-06 §4.1-4.3). Same script for the trial clone and the operational clone.
# Usage: integrate.sh <repo-dir> <mode: trial|operational>
# Uses only verified full commit ids; never pushes, tags, deletes, rebases or forces.
set -euo pipefail
REPO="$1"; MODE="$2"
SA009C1=6959fc6376f6eaf4c96e451f914bf19609c022b3
MAIN=c749d8bbc287601261e72816aa5c89418b433300
RC6=5752b26118ebc566aaac36473003bcf27b79e378
PROT=b36e0dfd2e0cced9c6911b7592c555f6c851d5b5
SA010=ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5
TRAILER="Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
cd "$REPO"
echo "repo=$(pwd -W) mode=$MODE autocrlf=$(git config core.autocrlf) git=$(git --version)"
for c in $SA009C1 $MAIN $RC6 $PROT $SA010; do git cat-file -e "$c^{commit}"; done
git diff --quiet && git diff --cached --quiet || { echo "DIRTY TRACKED FILES - stop"; exit 2; }
if git show-ref --verify --quiet refs/heads/develop; then echo "develop exists - stop"; exit 2; fi

echo "## 4.1 develop baseline"
git switch --no-track -c develop $SA009C1
git merge --no-ff --no-edit -m "Merge academic main (c749d8b) into develop

Repository consolidation directive 2026-12-06, section 4.1 step 2: develop starts at
SA-009-C1 (6959fc6) and receives the academic README of main. main itself is unchanged.

$TRAILER" $MAIN
git cherry-pick -x $PROT
PRE=$(git rev-parse HEAD); echo "PRE_SA010_BASELINE=$PRE"

echo "## 4.2 rc6"
if [ "$MODE" = operational ]; then
  git switch -c rc6-config-hardening --track origin/rc6-config-hardening
else
  git switch -c rc6-config-hardening $RC6
fi
test "$(git rev-parse HEAD)" = $RC6
git merge --no-ff --no-edit -m "Merge pre-SA-010 integration baseline into rc6-config-hardening

Repository consolidation directive 2026-12-06, section 4.2: rc6 receives SA-009-C1, the academic
README of main and the byte-integrity protection (cherry-pick of b36e0df), without SA-010.

$TRAILER" $PRE
RC6NEW=$(git rev-parse HEAD); echo "RC6_INTEGRATED=$RC6NEW"

echo "## 4.3 SA-010 into develop"
git switch develop
git merge --no-ff --no-edit -m "Merge accepted SA-010 pilot closeout (ac100a0) into develop

Repository consolidation directive 2026-12-06, section 4.3: the complete SA-010 branch
(bounded one-seed pilot, closeout and migration records) joins develop. Method C stays
experimental. rc6 changes are not merged.

$TRAILER" $SA010
DEV=$(git rev-parse HEAD); echo "DEVELOP_INTEGRATED=$DEV"
git status --porcelain=v1 --untracked-files=no
printf 'PRE=%s\nRC6NEW=%s\nDEV=%s\n' $PRE $RC6NEW $DEV > "${OUT_IDS:-/dev/null}"
