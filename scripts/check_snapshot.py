#!/usr/bin/env python3
"""Check that the vendored quality-pipeline and schema match SNAPSHOT.json.

SNAPSHOT.json names a tpsbench commit and the SHA-256 of every snapshotted file.
This script (used in CI) verifies the working tree still matches, so the snapshot
cannot drift from the commit it names. It also checks that README.md records the
same commit. Optional: --against /path/to/tpsbench compares file bytes to that
checkout of the named commit (for local use; CI has no tpsbench checkout).

    python3 scripts/check_snapshot.py
    python3 scripts/check_snapshot.py --against /path/to/tpsbench
"""
import argparse, hashlib, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP = os.path.join(ROOT, "scripts", "quality-pipeline", "SNAPSHOT.json")
README = os.path.join(ROOT, "scripts", "quality-pipeline", "README.md")
# Paths in the tpsbench repo that correspond to snapshotted files here.
TPS_MAP = {
    "schema/run-manifest.schema.json": "pipeline/schema/run-manifest.schema.json",
}


def tps_path(rel):
    if rel in TPS_MAP:
        return TPS_MAP[rel]
    prefix = "scripts/quality-pipeline/"
    if rel.startswith(prefix):
        rest = rel[len(prefix):]
        if rest.startswith("evals/") or rest == "eval.config.json":
            return "pipeline/" + rest
        if rest.startswith("tools/"):
            return "pipeline/" + rest
    return None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--against", help="local tpsbench checkout to compare against the named commit")
    a = ap.parse_args()
    snap = json.load(open(SNAP, encoding="utf-8"))
    commit = snap["tpsbench_commit"]
    problems = []
    readme = open(README, encoding="utf-8").read()
    if commit not in readme:
        problems.append(f"README.md does not name snapshot commit {commit}")
    for rel, expected in snap["files"].items():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            problems.append(f"missing snapshotted file: {rel}")
            continue
        got = sha256_file(path)
        if got != expected:
            problems.append(f"{rel} does not match SNAPSHOT.json (working tree drifted from {commit})")
    if a.against:
        for rel in snap["files"]:
            src = tps_path(rel)
            if not src:
                problems.append(f"no tpsbench mapping for {rel}")
                continue
            other = os.path.join(a.against, src)
            here = os.path.join(ROOT, rel)
            if not os.path.isfile(other):
                problems.append(f"tpsbench is missing {src}")
                continue
            if open(here, "rb").read() != open(other, "rb").read():
                problems.append(f"{rel} differs from tpsbench {src} (commit should be {commit})")
    for p in problems:
        print("FAIL", p)
    if problems:
        print(f"snapshot check FAILED ({len(problems)} problem(s))")
        return 1
    print(f"snapshot matches commit {commit} ({len(snap['files'])} file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
