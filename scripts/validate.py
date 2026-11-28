#!/usr/bin/env python3
"""Validate every run folder under runs/ and examples/.

    pip install jsonschema
    python3 scripts/validate.py

Checks: manifest validates against schema/run-manifest.schema.json, run_id equals the
folder name, every listed file exists with the recorded SHA-256 and size, and no
unlisted files are present. Exits non-zero on any problem.
"""
import hashlib, json, os, sys

try:
    import jsonschema
except ImportError:
    sys.exit("pip install jsonschema")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
validator = jsonschema.Draft202012Validator(json.load(open(os.path.join(ROOT, "schema", "run-manifest.schema.json"))))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_run(run_dir, expect_layout):
    problems = []
    mpath = os.path.join(run_dir, "manifest.json")
    if not os.path.isfile(mpath):
        return [f"{run_dir}: missing manifest.json"]
    m = json.load(open(mpath))
    for e in validator.iter_errors(m):
        problems.append(f"{run_dir}: schema: {'/'.join(map(str, e.path))}: {e.message}")
    if problems:
        return problems
    if m["run_id"] != os.path.basename(run_dir):
        problems.append(f"{run_dir}: run_id '{m['run_id']}' does not match folder name")
    listed = {f["name"] for f in m["files"]}
    for f in m["files"]:
        p = os.path.join(run_dir, f["name"])
        if not os.path.isfile(p):
            problems.append(f"{run_dir}: listed file missing: {f['name']}")
        elif os.path.getsize(p) != f["bytes"] or sha256_file(p) != f["sha256"]:
            problems.append(f"{run_dir}: {f['name']} does not match its recorded SHA-256/size")
    extra = set(os.listdir(run_dir)) - listed - {"manifest.json"}
    if extra:
        problems.append(f"{run_dir}: unlisted files: {sorted(extra)}")
    if expect_layout and m["run_kind"] != "benchmark":
        problems.append(f"{run_dir}: only run_kind 'benchmark' belongs under runs/ (found '{m['run_kind']}')")
    return problems


def main():
    problems, n = [], 0
    runs = os.path.join(ROOT, "runs")
    for date in sorted(os.listdir(runs)):
        dpath = os.path.join(runs, date)
        if not os.path.isdir(dpath):
            continue
        for name in sorted(os.listdir(dpath)):
            problems += check_run(os.path.join(dpath, name), True)
            n += 1
    ex = os.path.join(ROOT, "examples")
    for name in sorted(os.listdir(ex)) if os.path.isdir(ex) else []:
        if not os.path.isdir(os.path.join(ex, name)):
            continue
        problems += check_run(os.path.join(ex, name), False)
        n += 1
    for p in problems:
        print("FAIL", p)
    print(f"checked {n} run folder(s): {'FAILED' if problems else 'OK'}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
