#!/bin/sh
# Verify the .gitattributes policy with fresh clones under core.autocrlf=true (all outside the repository; read-only for it).
#   sh docs/migration/evidence/gitattributes_verify.sh > docs/migration/evidence/gitattributes_verify.txt
# A = control: clone of the accepted baseline 76593fa with core.autocrlf=true (no .gitattributes).
# B = staging repo: clone of 76593fa + the proposed .gitattributes and test change committed THERE (throwaway).
# C = fresh clone of B with core.autocrlf=true.
# Every tracked file of 76593fa is compared by SHA-256 with its blob bytes in 76593fa.
set -e
REPO=$(pwd)
W=/c/Users/jduro/peoc_work/migration/gitattr_check_$(date +%s)
mkdir -p $W
BASE=76593fa8a4ee8e465bb005c4b1b63cbefb48facd
# expected bytes: SHA-256 of every blob at the baseline
git -C "$REPO" ls-tree -r $BASE | awk '$2=="blob"{print $3" "$4}' > $W/blobs.txt
while read -r oid path; do printf '%s  %s\n' "$(git -C "$REPO" cat-file blob $oid | sha256sum | cut -d' ' -f1)" "$path"; done < $W/blobs.txt > $W/expected.sha
echo "baseline files: $(wc -l < $W/expected.sha)"
compare() { # $1 = checkout dir
  (cd "$1" && sha256sum -c --quiet "$W/expected.sha" 2>/dev/null | grep -c 'FAILED' || true)
}
git -c core.autocrlf=true clone -q --no-checkout "$REPO" $W/A
git -C $W/A -c core.autocrlf=true checkout -q $BASE
echo "A (control, autocrlf=true, no .gitattributes): files differing from baseline = $(compare $W/A)"
git clone -q --no-checkout "$REPO" $W/B
git -C $W/B config core.autocrlf false
git -C $W/B checkout -q -b gitattr-check $BASE
cp "$REPO/.gitattributes" $W/B/.gitattributes
cp "$REPO/tests/test_source_layout.py" $W/B/tests/test_source_layout.py
git -C $W/B add -- .gitattributes tests/test_source_layout.py
git -C $W/B -c user.name=check -c user.email=check@invalid commit -q -m "throwaway: proposed .gitattributes"
echo "B commit: $(git -C $W/B rev-parse HEAD); changed paths vs baseline: $(git -C $W/B diff --name-only $BASE HEAD | tr '\n' ' ')"
git -c core.autocrlf=true clone -q -b gitattr-check $W/B $W/C
echo "C (fresh clone, autocrlf=true, with .gitattributes): files differing from baseline = $(compare $W/C)"
echo "C git status (autocrlf=true): $(git -C $W/C -c core.autocrlf=true status --porcelain | wc -l) entries"
echo "C renormalize dry check: $(git -C $W/C -c core.autocrlf=true add --renormalize --dry-run . | wc -l) files would change"
echo "C core.autocrlf seen by git: $(git -C $W/C config core.autocrlf)"
echo "workdir: $W (throwaway; delete after review)"
