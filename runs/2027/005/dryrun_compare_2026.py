#!/usr/bin/env python3
"""Dry run: what does chisel_2026 have that chisel_2027 lacks?

READ-ONLY. Writes nothing to either repo. Prints a report to stdout.

Run on rigler.org after pulling both repos (d.pull if Daisy is loaded):

    python3 runs/2027/005/dryrun_compare_2026.py /path/to/chisel_2026 /path/to/chisel_2027

Optional: add --json to print the report as JSON instead of text.

Files are sorted into groups so the huge ledger custody trees do not drown
out the code and workflow differences that matter for bootstrapping 2027:

  workflows  .github/workflows/*
  code       scripts and app files (.py .cjs .js .html .css .json at root or in code dirs)
  docs       *.md and docs/
  custody    ledger data under coin dirs (bitcoin, bsv, mvc, ...) and evm/
  data       data/, data-bundled/, blocks/
  other      everything else

Only counts are shown for custody and data; code, workflows and docs are
listed by name. Files present in both repos with different content are
reported as "differs" (by SHA-256), never modified.
"""
import hashlib
import json
import os
import sys

SKIP_DIRS = {".git", "node_modules", "__pycache__"}
CUSTODY_DIRS = {
    "bitcoin", "litecoin", "ravencoin", "bsv", "mvc", "xec", "ecash",
    "digibyte", "dogecoin", "bch", "evm",
}
DATA_DIRS = {"data", "data-bundled", "blocks"}
CODE_EXT = {".py", ".cjs", ".js", ".mjs", ".html", ".css", ".json", ".sh", ".webmanifest"}


def classify(rel):
    parts = rel.split("/")
    if parts[0] == ".github":
        return "workflows"
    if parts[0] in CUSTODY_DIRS:
        return "custody"
    if parts[0] in DATA_DIRS:
        return "data"
    if parts[0] == "docs" or rel.lower().endswith(".md"):
        return "docs"
    if os.path.splitext(rel)[1] in CODE_EXT:
        return "code"
    return "other"


def walk(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            out[rel] = full
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    as_json = "--json" in argv
    if len(args) != 2:
        print(__doc__)
        return 2
    src_root, dst_root = args
    for p in (src_root, dst_root):
        if not os.path.isdir(p):
            print("not a directory: " + p, file=sys.stderr)
            return 2

    src, dst = walk(src_root), walk(dst_root)
    groups = {}
    for rel in sorted(src):
        g = classify(rel)
        bucket = groups.setdefault(g, {"missing": [], "differs": [], "same": 0})
        if rel not in dst:
            bucket["missing"].append(rel)
        elif g in ("custody", "data"):
            # Too large to hash exhaustively; compare sizes only.
            if os.path.getsize(src[rel]) != os.path.getsize(dst[rel]):
                bucket["differs"].append(rel)
            else:
                bucket["same"] += 1
        elif sha256(src[rel]) != sha256(dst[rel]):
            bucket["differs"].append(rel)
        else:
            bucket["same"] += 1
    only_in_dst = sorted(r for r in dst if r not in src)

    report = {
        "source": src_root,
        "target": dst_root,
        "groups": groups,
        "only_in_target_count": len(only_in_dst),
        "only_in_target": only_in_dst[:200],
    }
    if as_json:
        print(json.dumps(report, indent=2))
        return 0

    print("DRY RUN - nothing was written.")
    print("source (has):    " + src_root)
    print("target (lacks?): " + dst_root)
    for g in ("workflows", "code", "docs", "other", "data", "custody"):
        b = groups.get(g)
        if not b:
            continue
        print("\n== %s: %d missing, %d differ, %d identical"
              % (g, len(b["missing"]), len(b["differs"]), b["same"]))
        if g in ("custody", "data"):
            tops = {}
            for rel in b["missing"]:
                tops[rel.split("/")[0]] = tops.get(rel.split("/")[0], 0) + 1
            for top, n in sorted(tops.items()):
                print("   missing under %s/: %d files" % (top, n))
            continue
        for rel in b["missing"]:
            print("   missing  " + rel)
        for rel in b["differs"]:
            print("   differs  " + rel)
    print("\n== only in target: %d files" % len(only_in_dst))
    for rel in only_in_dst[:50]:
        print("   " + rel)
    if len(only_in_dst) > 50:
        print("   ... (%d more; use --json for the list)" % (len(only_in_dst) - 50))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
