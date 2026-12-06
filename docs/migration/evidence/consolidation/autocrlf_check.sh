#!/usr/bin/env bash
# Temporary checkouts with core.autocrlf=true of develop and rc6-config-hardening: every tracked file's bytes must equal
# its Git blob, `git status` clean, and `git add --renormalize .` must stage nothing (temp clone only, discarded after).
set -uo pipefail
SRC=C:/GitHub/peoc-layout-toolkit; W=/c/Users/jduro/peoc_work/consolidation
for BR in develop rc6-config-hardening; do
  D=$W/autocrlf_true_$BR; rm -rf "$D"
  git -c core.autocrlf=true clone -q -c core.autocrlf=true --branch $BR "$SRC" "$D"
  cd "$D"
  echo "== $BR HEAD=$(git rev-parse HEAD) core.autocrlf=$(git config core.autocrlf) files=$(git ls-files | wc -l)"
  n=0; bad=0
  while IFS= read -r -d '' ent; do
    meta=${ent%%$'\t'*}; path=${ent#*$'\t'}; set -- $meta; mode=$1; sha=$3
    [ "$mode" = 160000 ] && continue
    if [ "$mode" = 120000 ]; then continue; fi
    got=$(git hash-object --no-filters -- "$path"); n=$((n+1))
    [ "$got" = "$sha" ] || { bad=$((bad+1)); echo "MISMATCH $path"; }
  done < <(git ls-tree -r -z HEAD)
  echo "compared=$n mismatches=$bad"
  echo "status_porcelain_lines=$(git status --porcelain=v1 | wc -l)"
  git add --renormalize . ; echo "renormalize_staged_changes=$(git diff --cached --name-only | wc -l)"
  cd "$W"; rm -rf "$D"
done
