"""Read-only, offline pre-publication checks for local Git refs. No raw matches by default."""
import argparse
from collections import Counter
import os
import re
import subprocess
import sys

RULES = {
    "home path": rb"/(?:home|Users)/[a-z0-9_.-]+/",
    "personal mount": rb"/(?:mnt|media|run/media)/[^/\s]+/",
    "email": rb"[\w.+-]+@(?!users\.noreply\.github\.com\b|example\.invalid\b)[\w.-]+\.[a-z]{2,}",
    "credential marker": rb"(?:gh[pousr]_[a-z0-9]{24,}|github_pat_[a-z0-9_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
    "URL credentials": rb"https?://[^/\s:@]+:[^/\s@]+@",
    "possible Steam ID": rb"(?<!\d)7656119\d{10}(?!\d)",
    "local network": rb"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
}
LIMIT = 8 * 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args],
                                   env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identities", action="store_true", help="show author, committer and tagger identities locally")
    args = parser.parse_args()
    findings = 0
    identities = set()
    counts = Counter()
    if git("rev-parse", "--is-shallow-repository").strip() == b"true":
        print("Incomplete history. Use a full clone.")
        findings += 1
    patterns = {label: re.compile(rule, re.I) for label, rule in RULES.items()}
    for user in (os.environ.get("USER"), os.path.basename(os.path.expanduser("~"))):
        if user and user.lower() not in {"root", "user", "runner", "agent", "test"}:
            patterns["local username"] = re.compile(rb"(?<![\w])" + re.escape(os.fsencode(user)) + rb"(?![\w])", re.I)
    refs = git("for-each-ref", "--format=%(refname)").splitlines()
    if not refs:
        sys.exit("No local refs to review")
    objects = git("rev-list", "--objects", "--all", "--no-object-names").splitlines()
    for i, ref in enumerate(refs):
        if any(p.search(ref) for p in patterns.values()):
            print("Review ref number", i + 1)
            findings += 1
    for oid in dict.fromkeys(objects):
        kind = git("cat-file", "-t", oid).decode().strip()
        counts[kind] += 1
        if int(git("cat-file", "-s", oid)) > LIMIT:
            print("Manual review required for large object", oid.decode()[:12])
            findings += 1
            continue
        data = git("cat-file", "-p", oid)
        if kind in ("commit", "tag"):
            identities.update(re.findall(rb"^(?:author|committer|tagger) (.*?<[^>]*>)", data.split(b"\n\n")[0], re.M))
        hits = [k for k, pat in patterns.items() if pat.search(data)]
        if b"\0" in data:
            hits.append("binary, review manually")
        if hits:
            findings += 1
            print(kind, oid.decode()[:12], ", ".join(hits))
    print(len(refs), "local refs.", dict(counts))
    print(len(identities), "distinct identities. Review names privately with --identities.")
    if args.identities:
        for identity in sorted(identities):
            print(ascii(identity.decode(errors="replace")))
    print(findings, "items need review. Heuristic only. Excludes remote-only data, Actions logs and artifacts.")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
