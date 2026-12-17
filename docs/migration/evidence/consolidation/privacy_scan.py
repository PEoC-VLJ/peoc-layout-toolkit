"""Credential/privacy scan of every blob introduced by the given commits (incl. zip/tar.gz members).
Usage: python privacy_scan.py <repo> <base> <tip> <out.json>
Reports pattern hits by category; never prints matched secret values in full."""
import io, json, re, subprocess, sys, tarfile, zipfile

repo, base, tip, out = sys.argv[1:5]
def git(*a, binary=False):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")

PATTERNS = {
    "private_key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "github_token": rb"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}",
    "aws_key": rb"\bAKIA[0-9A-Z]{16}\b",
    "openai_anthropic_key": rb"\bsk-(ant-)?[A-Za-z0-9_-]{20,}",
    "slack_token": rb"\bxox[abpors]-[A-Za-z0-9-]{10,}",
    "bearer_auth": rb"(?i)authorization\s*[:=]\s*(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}",
    "password_assignment": rb"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*['\"][^'\"\s]{6,}['\"]",
    "url_with_credentials": rb"https?://[^/\s:@]+:[^/\s@]+@",
    "email_address": rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
}
INFO = {  # informational, expected in historical evidence
    "local_user_path": rb"(?i)C:[\\/]+Users[\\/]+jduro",
    "onedrive_path": rb"(?i)OneDrive - KU Leuven",
}

def scan(name, data, res):
    for cat, pat in {**PATTERNS, **INFO}.items():
        hits = re.findall(pat, data)
        if hits:
            d = res.setdefault(cat, {})
            d[name] = len(hits)
            if cat == "email_address":
                res.setdefault("_email_values", set()).update(
                    m.decode("ascii", "replace").lower() for m in re.findall(pat, data))

def expand(name, data, res):
    scan(name, data, res)
    try:
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for m in z.namelist():
                    expand(f"{name}!{m}", z.read(m), res)
        elif name.endswith((".tar.gz", ".tgz")):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
                for m in t.getmembers():
                    if m.isfile():
                        expand(f"{name}!{m.name}", t.extractfile(m).read(), res)
        elif name.endswith(".gz"):
            import gzip
            expand(name[:-3], gzip.decompress(data), res)
    except Exception as e:  # report, do not hide
        res.setdefault("_archive_errors", {})[name] = repr(e)

res, files = {}, []
for line in git("diff", "--name-status", "--no-renames", base, tip).splitlines():
    st, path = line.split("\t", 1)
    if st == "D":
        continue
    files.append(path)
    expand(path, git("show", f"{tip}:{path}", binary=True), res)
# commit metadata
for c in git("rev-list", f"{base}..{tip}").split():
    expand(f"commit:{c}", git("cat-file", "commit", c, binary=True), res)

emails = sorted(res.pop("_email_values", set()))
summary = {
    "range": f"{base}..{tip}", "files_scanned": len(files),
    "blocking_categories_hit": sorted(k for k in PATTERNS if k in res and k != "email_address"),
    "email_values": emails, "hits": res,
}
json.dump(summary, open(out, "w"), indent=1, sort_keys=True)
print(json.dumps({k: v for k, v in summary.items() if k != "hits"}, indent=1))
print("hit categories:", {k: len(v) for k, v in res.items()})
