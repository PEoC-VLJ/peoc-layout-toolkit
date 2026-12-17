"""Verification gates for the repository consolidation (directive 2026-12-06 §4-§6).
Usage: python -I verify_integration.py <repo> <ids-file with PRE/RC6NEW/DEV> <out.json> [--worktree]
Exit 0 only if every gate passes. Read-only with respect to refs and the index."""
import hashlib, json, subprocess, sys

repo, ids_file, out = sys.argv[1:4]
check_wt = "--worktree" in sys.argv
ids = dict(l.strip().split("=", 1) for l in open(ids_file) if "=" in l)
PRE, RC6NEW, DEV = ids["PRE"], ids["RC6NEW"], ids["DEV"]
SA009C1 = "6959fc6376f6eaf4c96e451f914bf19609c022b3"
MAIN = "c749d8bbc287601261e72816aa5c89418b433300"
RC6 = "5752b26118ebc566aaac36473003bcf27b79e378"
PROT = "b36e0dfd2e0cced9c6911b7592c555f6c851d5b5"
SA010 = "ac100a0dfe00ea7f920f2b9502a502a87ae4eaf5"
SA008 = "d30580c1531a37f098a5d42d4f7ca4f49144a63e"
SA009MP = "f3164ede47f2547935ed62b5e4d53d63a2e2b39b"
EXPECTED_TAGS = {  # tag -> (tag object, peeled commit) recorded before integration
    "sa002-implementation": ("b391c2490482dea33a15b732164da991751fb14a", "307e463edc012a04169f38e13ca44ef7c3a89a49"),
    "sa003-implementation": ("3c3a29fdb99ee02a9d08c0898fcc74d13fa5c890", "32822a3c4240e4912bf5cd7567c193378ba3cda5"),
    "sa004-implementation": ("9a1f0cb6ccdbe07887cfa08ab73325d983330a3d", "54afc657bd3a80cca21318270c31e92e7643b8eb"),
    "sa005-implementation": ("2a194ce2f66cf485d6c39849b46481b9f868ea36", "03261e20f7189d9c8848d39f6db5f91da5bfafe9"),
    "sa006-implementation": ("501b7b3585ca459c6a6581dbfa8dda0e6916cffd", "4d60c3b933bd8614da4899d8a682e0a3e8e04db5"),
    "sa007-implementation": ("7571380015aedb1af5a0f2a8c1b34d520dff3e1f", "cfe2f4f0155d4959cca3561b9ca780165a723c80"),
    "sa008-implementation": ("c80b14c6265697dc70cd0ab844650e65dd81722c", "38763aab014640525f8d30b0b958c076ba422d10"),
    "sa009-implementation": ("22a0b06d0a359fa524c9df52ae1f06079c423018", "f3164ede47f2547935ed62b5e4d53d63a2e2b39b"),
    "v0.4.0.dev6-baseline": ("89132ce563ed50e13b6e64a0be961784d290062a", "8ecc5513ff4ab9e6e95f79bd6291349e4bbed088"),
    "v0.5.0rc1": ("e25b6a84b99e74cf1a33367e083497ff53714950", "1f740938d730a2ac8aa43ab672cd6edb5365cd8b"),
    "v0.5.0rc2": ("63bce92b8a96cd392bf17201b821f0fb87035493", "5020fa5920c1c0c3678dae4e8b05b7a67f104e1a"),
    "v0.5.0rc3": ("a4d379fc62c5803bd9ac19cb07d4e98e9c7e3acb", "172f889cb6ade612309bf64e6a63dac1354c31ff"),
    "v0.5.0rc4": ("13dd87fface35780a32ef7cc1361236120cbda3e", "13dd87fface35780a32ef7cc1361236120cbda3e"),
    "v0.5.0rc5": ("b8f73fc6b96ac5b645583f12ad52c844fea9e546", "b8f73fc6b96ac5b645583f12ad52c844fea9e546"),
}
PROTECTION_PATHS = {".gitattributes", "tests/test_source_layout.py",
                    "docs/migration/evidence/gitattributes_verify.sh",
                    "docs/migration/evidence/gitattributes_verify.txt"}
SA010_MARKERS = ("docs/SA-010/", "tools/sa010/", "tests/test_sa010", "klayout_power_switch_extractor/optimisation/sa010",
                 "klayout_power_switch_extractor/optimisation/gp_service", "klayout_power_switch_extractor/optimisation/physics_reference")

def git(*a, ok=(0,)):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True)
    if r.returncode not in ok:
        raise RuntimeError(f"git {a}: {r.stderr.decode()}")
    return r.stdout.decode("utf-8", "replace"), r.returncode

def tree(c):
    out, _ = git("ls-tree", "-r", "-z", "--full-tree", c)
    d = {}
    for ent in out.split("\0"):
        if ent:
            meta, path = ent.split("\t", 1)
            mode, typ, sha = meta.split()
            d[path] = (mode, sha)
    return d

def anc(a, b):
    return git("merge-base", "--is-ancestor", a, b, ok=(0, 1))[1] == 0

def changed(a, b):
    ta, tb = tree(a), tree(b)
    return {p for p in ta.keys() | tb.keys() if ta.get(p) != tb.get(p)}

G, R = {}, {}
def gate(name, cond, detail=None):
    G[name] = bool(cond)
    if detail is not None:
        R[name] = detail

T = {k: tree(v) for k, v in dict(sa009c1=SA009C1, main=MAIN, rc6=RC6, prot=PROT, sa010=SA010,
                                   pre=PRE, rc6new=RC6NEW, dev=DEV).items()}

# 4.1 pre-SA-010 baseline
pre_changes = sorted(changed(SA009C1, PRE))
gate("4.1 PRE changes vs 6959fc6 = README + protection files", set(pre_changes) == PROTECTION_PATHS | {"README.md"}, pre_changes)
gate("4.1 PRE parents: merge(6959fc6,main) then cherry-pick", git("rev-parse", f"{PRE}^2", ok=(0, 128))[1] != 0 and
     git("rev-parse", f"{PRE}^1^2")[0].strip() == MAIN and git("rev-parse", f"{PRE}^1^1")[0].strip() == SA009C1)
msg = git("log", "-1", "--format=%B", PRE)[0]
gate("4.1 cherry-pick -x trailer names b36e0df", f"(cherry picked from commit {PROT})" in msg)
pid = lambda c: subprocess.run(f'git -C "{repo}" show {c} | git patch-id --stable', shell=True, capture_output=True, text=True).stdout.split()[0]
gate("4.1 cherry-pick patch equals original (patch-id)", pid(PRE) == pid(PROT), {"PRE": pid(PRE), "b36e0df": pid(PROT)})
for p in PROTECTION_PATHS:
    gate(f"4.1 {p} at PRE == b36e0df", T["pre"].get(p) == T["prot"].get(p))
gate("README PRE == main", T["pre"]["README.md"] == T["main"]["README.md"])
hist = {p for p in T["sa009c1"] if p not in PROTECTION_PATHS | {"README.md"}}
gate("4.1 every other 6959fc6 blob unchanged at PRE", all(T["pre"].get(p) == T["sa009c1"][p] for p in hist), len(hist))

# 4.2 rc6
gate("4.2 rc6 merge parents = (5752b26, PRE)", git("rev-parse", f"{RC6NEW}^1")[0].strip() == RC6 and git("rev-parse", f"{RC6NEW}^2")[0].strip() == PRE)
for n, c in dict(sa009c1=SA009C1, rc6=RC6, main=MAIN, pre=PRE).items():
    gate(f"4.2 {n} is ancestor of rc6", anc(c, RC6NEW))
sa010_commits = git("rev-list", "--reverse", f"{SA009C1}..{SA010}")[0].split()
R["sa010_branch_commits_since_6959fc6"] = sa010_commits
R["first_sa010_commit"] = sa010_commits[0] + " " + git("log", "-1", "--format=%s", sa010_commits[0])[0].strip()
rc6_anc = set(git("rev-list", RC6NEW)[0].split())
gate("4.2 no SA-010 branch commit is an ancestor of rc6", not (rc6_anc & set(sa010_commits)),
     sorted(rc6_anc & set(sa010_commits)))
rc6_own = changed(SA009C1, RC6)
gate("4.2 rc6 own changes disjoint from PRE changes", not (rc6_own & set(pre_changes)), sorted(rc6_own))
expected = {}
for p in T["rc6"].keys() | T["pre"].keys():
    src = T["pre"] if p in set(pre_changes) else T["rc6"]
    if p in src:
        expected[p] = src[p]
gate("4.2 rc6 tree == union(rc6 hardening, README, protection)", expected == T["rc6new"],
     sorted(p for p in expected.keys() | T["rc6new"].keys() if expected.get(p) != T["rc6new"].get(p)))
new_in_rc6 = sorted(set(T["rc6new"]) - set(T["sa009c1"]) - set(T["rc6"]))
gate("4.2 only protection files are new on rc6", set(new_in_rc6) <= PROTECTION_PATHS, new_in_rc6)
gate("4.2 no SA-010 path on rc6", not [p for p in T["rc6new"] if p.startswith(SA010_MARKERS)],
     [p for p in T["rc6new"] if p.startswith(SA010_MARKERS)])
gate("4.2 SA-010 merge-base check: ac100a0 not ancestor of rc6", not anc(SA010, RC6NEW))

# 4.3 develop
gate("4.3 develop merge parents = (PRE, ac100a0)", git("rev-parse", f"{DEV}^1")[0].strip() == PRE and git("rev-parse", f"{DEV}^2")[0].strip() == SA010)
dev_vs_sa010 = sorted(changed(SA010, DEV))
gate("4.3 develop tree == ac100a0 tree except README.md (main's)", dev_vs_sa010 == ["README.md"], dev_vs_sa010)
gate("README develop == main", T["dev"]["README.md"] == T["main"]["README.md"])
for p in PROTECTION_PATHS:
    gate(f"4.3 {p} develop == b36e0df", T["dev"].get(p) == T["prot"].get(p))
pilot = [p for p in T["sa010"] if p.startswith("docs/SA-010/")]
gate("4.3 all docs/SA-010 blobs (pilot, zips, records) == ac100a0", all(T["dev"].get(p) == T["sa010"][p] for p in pilot), len(pilot))
rc6_only = sorted(rc6_own)
gate("4.3 rc6 hardening changes NOT in develop", all(T["dev"].get(p) == T["sa009c1"].get(p) for p in rc6_only), rc6_only)
for n, c in dict(sa008_release=SA008, sa009_multiprofile=SA009MP, sa009_corrections=SA009C1, sa010_tip=SA010,
                 main=MAIN, b36e0df_original=PROT, pre=PRE).items():
    gate(f"6 {n} is ancestor of develop", anc(c, DEV))
gate("6 rc6 (5752b26) NOT ancestor of develop", not anc(RC6, DEV))
gate("6 rc6 integrated NOT ancestor of develop", not anc(RC6NEW, DEV))

# refs, tags
refs = git("for-each-ref", "--format=%(refname) %(objectname) %(*objectname)", "refs/tags", "refs/heads/main")[0].splitlines()
tagmap = {l.split()[0][len("refs/tags/"):]: tuple(l.split()[1:]) for l in refs if l.startswith("refs/tags/")}
tagmap = {k: (v[0], v[1] if len(v) > 1 else v[0]) for k, v in tagmap.items()}
gate("6 all 14 tags: object id and peeled target unchanged", tagmap == EXPECTED_TAGS,
     {k: tagmap.get(k) for k in set(tagmap) ^ set(EXPECTED_TAGS) | {k for k in EXPECTED_TAGS if tagmap.get(k) != EXPECTED_TAGS[k]}})
for t, (_, c) in EXPECTED_TAGS.items():
    gate(f"6 tag {t} reachable from develop", anc(c, DEV))
main_ref = "refs/heads/main" if git("show-ref", "--verify", "refs/heads/main", ok=(0, 1, 128))[1] == 0 else "refs/remotes/origin/main"
gate(f"main ref unchanged ({main_ref})", git("rev-parse", main_ref)[0].strip() == MAIN)

if check_wt:  # working tree of the checked-out branch: every tracked file's bytes == its blob
    head = git("rev-parse", "HEAD")[0].strip()
    th = tree(head)
    bad = []
    import os
    for p, (mode, sha) in th.items():
        if mode == "160000":
            continue
        fp = os.path.join(repo, p)
        data = open(fp, "rb").read() if mode != "120000" else os.readlink(fp).encode()
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != sha:
            bad.append(p)
    gate("worktree: tracked bytes == HEAD blobs", not bad, {"head": head, "files": len(th), "mismatch": bad[:20]})

res = {"ids": ids, "gates": G, "details": R, "all_pass": all(G.values())}
json.dump(res, open(out, "w"), indent=1)
for k, v in G.items():
    print(("PASS " if v else "FAIL ") + k)
print("ALL PASS" if res["all_pass"] else "SOME GATE FAILED")
sys.exit(0 if res["all_pass"] else 1)
