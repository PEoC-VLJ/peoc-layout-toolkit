#!/usr/bin/env bash
# Conditional retirement of one remote branch (directive 2026-12-06 §5). Usage: retire.sh <branch> <expected-full-hash>
# Stops (exit 3) on any failed precondition; deletion only via an explicit expected-old-tip lease.
set -uo pipefail
B="$1"; EXP="$2"; DEV=641b1d8bf12fc6340327c9c7a53a0074cfa735b5; R=PEoC-VLJ/peoc-layout-toolkit
cd /c/GitHub/peoc-layout-toolkit
echo "=== $B (expected $EXP) $(date -Iseconds)"
live=$(git ls-remote origin "refs/heads/$B" | cut -f1); devlive=$(git ls-remote origin refs/heads/develop | cut -f1)
echo "live tip: ${live:-absent}; live develop: $devlive"
[ "$live" = "$EXP" ] || { echo "STOP: tip changed or absent"; exit 3; }
[ "$devlive" = "$DEV" ] || { echo "STOP: develop changed"; exit 3; }
git merge-base --is-ancestor "$EXP" "$DEV" || { echo "STOP: not an ancestor of published develop"; exit 3; }
echo "ancestor of published develop: yes"
def=$(gh repo view $R --json defaultBranchRef --jq .defaultBranchRef.name); echo "default branch: $def"
[ "$def" != "$B" ] || { echo "STOP: default branch"; exit 3; }
prot=$(gh api repos/$R/branches/$B --jq .protected); echo "protected: $prot"
[ "$prot" = "false" ] || { echo "STOP: protected"; exit 3; }
prs=$(gh pr list -R $R --state open --json number,headRefName,baseRefName --jq "[.[]|select(.headRefName==\"$B\" or .baseRefName==\"$B\")]|length")
echo "open PRs on branch: $prs"; [ "$prs" = "0" ] || { echo "STOP: open PR"; exit 3; }
echo "\$ git push --no-follow-tags --force-with-lease=refs/heads/$B:$EXP origin :refs/heads/$B"
git push --no-follow-tags "--force-with-lease=refs/heads/$B:$EXP" origin ":refs/heads/$B" 2>&1; rc=$?
echo "push exit=$rc"; [ $rc -eq 0 ] || { echo "STOP: deletion rejected"; exit 3; }
after=$(git ls-remote origin "refs/heads/$B" | wc -l); echo "remote refs named $B after deletion: $after"
[ "$after" = "0" ] || { echo "STOP: still present"; exit 3; }
echo "RETIRED $B (was $EXP)"
