#!/usr/bin/env python3
"""Validate run folders against schema/run-manifest.schema.json.

    pip install jsonschema
    python3 scripts/validate.py                  # this repo's runs/ and examples/
    python3 scripts/validate.py path/to/run_dir  # one or more run folders (must contain manifest.json)
    python3 scripts/validate.py path/to/runs     # a runs/<date>/<run_id>/ tree

Checks: the manifest matches the schema, run_id equals the folder name, every listed
file exists with the recorded SHA-256 and size, and no unlisted files are present.
When run with no arguments, folders under this repository's runs/ must have
run_kind "benchmark". Explicit paths are checked for schema and SHA-256 only
(so a local smoke-test under an output runs/ directory is allowed). Exits non-zero
on any problem.

On Debian 13, `pip install jsonschema` is blocked by PEP 668; use
`sudo apt install python3-jsonschema` or a virtualenv.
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


def sha256_file_as_lf(path):
    """SHA-256 of the file with CRLF collapsed to LF, i.e. what a non-converting checkout holds."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk.replace(b"\r\n", b"\n"))
    return h.hexdigest()


def check_run(run_dir, expect_layout):
    problems = []
    mpath = os.path.join(run_dir, "manifest.json")
    if not os.path.isfile(mpath):
        return [f"{run_dir}: missing manifest.json"]
    try:
        m = json.load(open(mpath))
    except json.JSONDecodeError as e:
        return [f"{run_dir}: invalid JSON in manifest.json: {e}"]
    for e in validator.iter_errors(m):
        problems.append(f"{run_dir}: schema: {'/'.join(map(str, e.path))}: {e.message}")
    if problems:
        return problems
    if m["run_id"] != os.path.basename(run_dir):
        problems.append(f"{run_dir}: run_id '{m['run_id']}' does not match folder name")
    parts = m["model"].get("files")
    if parts:
        total = sum(p["size_bytes"] for p in parts)
        if total != m["model"]["size_bytes"]:
            problems.append(f"{run_dir}: model.files add up to {total} bytes but model.size_bytes is {m['model']['size_bytes']}")
        if len({p["filename"] for p in parts}) != len(parts):
            problems.append(f"{run_dir}: model.files lists a part twice")
        if parts[0]["filename"] != m["model"]["filename"] or parts[0]["sha256"] != m["model"]["sha256"]:
            problems.append(f"{run_dir}: model.filename/sha256 must name part 1 (files[0] is {parts[0]['filename']})")
    listed = {f["name"] for f in m["files"]}
    for f in m["files"]:
        p = os.path.join(run_dir, f["name"])
        if not os.path.isfile(p):
            problems.append(f"{run_dir}: listed file missing: {f['name']}")
        elif os.path.getsize(p) != f["bytes"] or sha256_file(p) != f["sha256"]:
            msg = f"{run_dir}: {f['name']} does not match its recorded SHA-256/size"
            if sha256_file_as_lf(p) == f["sha256"]:
                msg += (" (the working tree has CRLF line endings: this is a converting checkout, "
                        "not edited data; re-clone, as the README notes)")
            problems.append(msg)
    extra = set(os.listdir(run_dir)) - listed - {"manifest.json"}
    if extra:
        problems.append(f"{run_dir}: unlisted files: {sorted(extra)}")
    if expect_layout and m["run_kind"] != "benchmark":
        problems.append(f"{run_dir}: only run_kind 'benchmark' belongs under runs/ (found '{m['run_kind']}')")
    return problems


def is_run_dir(path):
    return os.path.isdir(path) and os.path.isfile(os.path.join(path, "manifest.json"))


def walk_runs_tree(root):
    """Yield (run_dir, expect_layout) for a runs/<date>/<run_id>/ tree."""
    for date in sorted(os.listdir(root)):
        dpath = os.path.join(root, date)
        if not os.path.isdir(dpath):
            continue
        for name in sorted(os.listdir(dpath)):
            if name == "README.md" and os.path.isfile(os.path.join(dpath, name)):
                continue  # a per-date note (e.g. a run that could not write its folder), not a run
            yield os.path.join(dpath, name), True


def collect(paths):
    problems, n = [], 0
    if not paths:
        runs = os.path.join(ROOT, "runs")
        if os.path.isdir(runs):
            for run_dir, layout in walk_runs_tree(runs):
                problems += check_run(run_dir, layout)
                n += 1
        ex = os.path.join(ROOT, "examples")
        for name in sorted(os.listdir(ex)) if os.path.isdir(ex) else []:
            p = os.path.join(ex, name)
            if not os.path.isdir(p):
                continue
            problems += check_run(p, False)
            n += 1
        return problems, n

    for raw in paths:
        path = os.path.abspath(raw)
        if is_run_dir(path):
            problems += check_run(path, False)
            n += 1
            continue
        if not os.path.isdir(path):
            problems.append(f"{raw}: not a directory")
            n += 1
            continue
        # A runs/<date>/<run_id> tree, or a directory of run folders (e.g. examples/).
        dated = [os.path.join(path, d) for d in sorted(os.listdir(path))
                 if os.path.isdir(os.path.join(path, d)) and not is_run_dir(os.path.join(path, d))]
        if dated and any(
            is_run_dir(os.path.join(dpath, name))
            for dpath in dated
            for name in os.listdir(dpath)
        ):
            for run_dir, _layout in walk_runs_tree(path):
                problems += check_run(run_dir, False)
                n += 1
        else:
            found = False
            for name in sorted(os.listdir(path)):
                p = os.path.join(path, name)
                if is_run_dir(p):
                    problems += check_run(p, False)
                    n += 1
                    found = True
            if not found:
                if os.path.basename(os.path.normpath(path)) == "runs":
                    print(f"{raw}: no run folders found (empty runs tree); OK")
                else:
                    problems.append(f"{raw}: no run folders found (need a directory containing manifest.json)")
                    n += 1
    return problems, n


def main():
    args = [a for a in sys.argv[1:] if a not in ("-h", "--help")]
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print(__doc__.strip())
        sys.exit(0)
    problems, n = collect(args)
    for p in problems:
        print("FAIL", p)
    print(f"checked {n} run folder(s): {'FAILED' if problems else 'OK'}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
