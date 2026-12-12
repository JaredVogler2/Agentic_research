#!/usr/bin/env python3
"""Static context cost audit for a Kiro config (repo or ~/.kiro). Stdlib only.

Counts characters of always-included steering, skill descriptions and agent
file:// resources, and compares them with the documented Kiro limits.
Token figures are a rough chars/4 ESTIMATE, not a tokenizer count and not billing.
"""
import argparse
import glob
import json
import os
import re
import sys

# Documented limits (see docs/research/kiro-verification-log.md)
ALWAYS_FILE_LIMIT = 40000
ALWAYS_TOTAL_LIMIT = 100000
AGENT_RESOURCE_FILES = 32
AGENT_RESOURCE_TOTAL = 100000
AGENT_RESOURCE_PER_FILE = 50000


def est_tokens(chars):
    return chars // 4


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def front_matter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep:
            fm[k.strip()] = v.strip().strip("'\"")
    return fm, text[m.end():]


def find_kiro_dir(path):
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isdir(os.path.join(path, ".kiro")):
        return os.path.join(path, ".kiro"), path
    return path, os.path.dirname(path)


def audit_steering(kdir):
    rows = []
    for f in sorted(glob.glob(os.path.join(kdir, "steering", "**", "*.md"), recursive=True)):
        fm, _ = front_matter(read(f))
        mode = fm.get("inclusion", "")
        rows.append((f, mode or "(none, treated as always)", len(read(f)),
                     mode in ("", "always")))
    return rows


def audit_skills(kdir):
    rows = []
    for f in sorted(glob.glob(os.path.join(kdir, "skills", "*", "SKILL.md"))):
        fm, _ = front_matter(read(f))
        desc = fm.get("name", "") + fm.get("description", "")
        rows.append((f, len(desc), len(read(f))))
    return rows


def audit_agents(kdir, root):
    rows = []
    for f in sorted(glob.glob(os.path.join(kdir, "agents", "*.json"))):
        try:
            cfg = json.loads(read(f))
        except ValueError:
            rows.append((f, None, None, ["invalid JSON"]))
            continue
        files, notes = set(), []
        for r in cfg.get("resources", []):
            if not isinstance(r, str):
                notes.append("non-string resource skipped (e.g. knowledgeBase)")
                continue
            if r.startswith("file://"):
                pat = os.path.expanduser(r[len("file://"):])
                if not os.path.isabs(pat):
                    pat = os.path.join(root, pat)
                files.update(p for p in glob.glob(pat, recursive=True) if os.path.isfile(p))
            elif r.startswith("skill://"):
                notes.append("skill:// loads only name and description up front")
        sizes = {p: len(read(p)) for p in files}
        rows.append((f, len(sizes), sum(sizes.values()), notes, sizes))
    return rows


def rel(p, base):
    return os.path.relpath(p, base)


def table(headers, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)] if rows else [len(h) for h in headers]
    fmt = "  ".join("{:<%d}" % w for w in widths)
    out = [fmt.format(*headers), fmt.format(*["-" * w for w in widths])]
    out += [fmt.format(*[str(c) for c in r]) for r in rows]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--path", default=".", help="repo root (containing .kiro) or a kiro dir such as ~/.kiro")
    args = ap.parse_args(argv)
    kdir, root = find_kiro_dir(args.path)
    print("Kiro dir: %s" % kdir)
    print("Token figures are ESTIMATES (chars/4), not measured and not billing.\n")
    warn = []

    st = audit_steering(kdir)
    print("Steering (always-included files count toward every request)")
    print(table(["file", "inclusion", "chars", "est_tokens", "always"],
                [(rel(f, kdir), m, c, est_tokens(c), "yes" if a else "no") for f, m, c, a in st]))
    always_total = sum(c for _, _, c, a in st if a)
    print("always total: %d chars (est %d tokens), limit %d" % (always_total, est_tokens(always_total), ALWAYS_TOTAL_LIMIT))
    for f, _, c, a in st:
        if a and c > ALWAYS_FILE_LIMIT:
            warn.append("%s is %d chars, over the %d per-file warning" % (rel(f, kdir), c, ALWAYS_FILE_LIMIT))
    if always_total > ALWAYS_TOTAL_LIMIT:
        warn.append("always steering total %d exceeds %d" % (always_total, ALWAYS_TOTAL_LIMIT))

    sk = audit_skills(kdir)
    print("\nSkills (only name and description are loaded up front; body loads on use)")
    print(table(["skill", "desc_chars", "est_tokens", "body_chars"],
                [(os.path.basename(os.path.dirname(f)), d, est_tokens(d), b) for f, d, b in sk]))
    print("skill descriptions total: %d chars (est %d tokens)" % (sum(d for _, d, _ in sk), est_tokens(sum(d for _, d, _ in sk))))

    ag = audit_agents(kdir, root)
    print("\nAgent file:// resources (limits: %d files, %d chars total, %d per file)" % (
        AGENT_RESOURCE_FILES, AGENT_RESOURCE_TOTAL, AGENT_RESOURCE_PER_FILE))
    rows = []
    for a in ag:
        name = os.path.basename(a[0])
        if a[1] is None:
            rows.append((name, "-", "-", "-", "; ".join(a[3])))
            continue
        status = "ok"
        if a[1] > AGENT_RESOURCE_FILES or a[2] > AGENT_RESOURCE_TOTAL:
            status = "OVER LIMIT"
            warn.append("%s resources exceed documented limits" % name)
        big = [p for p, n in a[4].items() if n > AGENT_RESOURCE_PER_FILE]
        if big:
            status = "OVER LIMIT"
            warn.append("%s has file over %d chars: %s" % (name, AGENT_RESOURCE_PER_FILE, ", ".join(rel(p, root) for p in big)))
        rows.append((name, a[1], a[2], est_tokens(a[2]), status))
    print(table(["agent", "files", "chars", "est_tokens", "status"], rows))
    print("\nWarnings:" if warn else "\nNo documented limit exceeded.")
    for w in warn:
        print("  - " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
