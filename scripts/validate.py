#!/usr/bin/env python3
"""Validate run folders against schema/run-manifest.schema.json.

    pip install jsonschema
    python3 scripts/validate.py                  # this repo's runs/ and examples/
    python3 scripts/validate.py path/to/run_dir  # one or more run folders (must contain manifest.json)
    python3 scripts/validate.py path/to/runs     # a runs/<date>/<run_id>/ tree

Checks: the manifest matches the schema, run_id equals the folder name, every listed
file exists with the recorded SHA-256 and size (except files marked withheld, which
must be absent), and no unlisted files are present. Quality runs list files under
quality/ with a relative path (schema 1.1). A file marked withheld, or a Llama
per-item file (quality/items-*.jsonl, quality/sandbox.log), must never be in this
public tree. When run with no arguments, folders under this repository's runs/ must
have run_kind "benchmark", and the repository must not contain a private tarball or
a private/ directory. Explicit paths are checked for schema and SHA-256 only
(so a local smoke-test under an output runs/ directory is allowed). Exits non-zero
on any problem.

On Debian 13, `pip install jsonschema` is blocked by PEP 668; use
`sudo apt install python3-jsonschema` or a virtualenv.
"""
import hashlib, json, os, re, sys

try:
    import jsonschema
except ImportError:
    sys.exit("pip install jsonschema")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
validator = jsonschema.Draft202012Validator(json.load(open(os.path.join(ROOT, "schema", "run-manifest.schema.json"))))

# Matches tpsbench#76 pipeline/eval.config.json per_item_publication (and the
# vendored copy under scripts/quality-pipeline/, which is preferred if present).
_DEFAULT_WITHHOLD = {
    "withhold_model_slugs": ["llama-3.1-8b-instruct"],
    "withhold_slug_prefixes": ["llama"],
    "release_approved_slugs": [],
}
PER_ITEM_RE = re.compile(r"^quality/(items-.*\.jsonl|sandbox\.log)$")
PRIVATE_TARBALL_RE = re.compile(r"^tpsbench-private-.*\.tar\.gz$")


def load_withhold_rule():
    rule = dict(_DEFAULT_WITHHOLD)
    cfg = os.path.join(ROOT, "scripts", "quality-pipeline", "eval.config.json")
    if os.path.isfile(cfg):
        pub = json.load(open(cfg, encoding="utf-8")).get("per_item_publication") or {}
        for k in _DEFAULT_WITHHOLD:
            if k in pub:
                rule[k] = pub[k]
    return rule


WITHHOLD = load_withhold_rule()


def model_items_must_be_withheld(manifest, rule=None):
    """True for Llama-family slugs that are not on the release-approved list (design §7.6)."""
    rule = rule or WITHHOLD
    slug = (manifest.get("model") or {}).get("slug") or ""
    if slug in (rule.get("release_approved_slugs") or []):
        return False
    if slug in (rule.get("withhold_model_slugs") or []):
        return True
    return any(slug.startswith(p) for p in (rule.get("withhold_slug_prefixes") or []) if p)


def is_per_item_name(rel):
    return bool(PER_ITEM_RE.match(rel.replace("\\", "/")))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_on_disk_files(run_dir):
    """Yield (relative posix path, full path) for every file except manifest.json."""
    for dirpath, _dirnames, filenames in os.walk(run_dir):
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, run_dir).replace(os.sep, "/")
            if rel != "manifest.json":
                yield rel, full


def check_run(run_dir, expect_layout):
    problems = []
    mpath = os.path.join(run_dir, "manifest.json")
    if not os.path.isfile(mpath):
        return [f"{run_dir}: missing manifest.json"]
    try:
        m = json.load(open(mpath, encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{run_dir}: invalid JSON in manifest.json: {e}"]
    for e in validator.iter_errors(m):
        problems.append(f"{run_dir}: schema: {'/'.join(map(str, e.path))}: {e.message}")
    if problems:
        return problems
    if m["run_id"] != os.path.basename(run_dir):
        problems.append(f"{run_dir}: run_id '{m['run_id']}' does not match folder name")
    listed = {f["name"] for f in m["files"]}
    on_disk = dict(iter_on_disk_files(run_dir))
    withhold_model = model_items_must_be_withheld(m)
    for f in m["files"]:
        name = f["name"]
        withheld = bool(f.get("withheld"))
        present = name in on_disk
        if withheld and present:
            problems.append(f"{run_dir}: withheld file present in the public tree: {name}")
            continue
        if withheld and not present:
            continue  # hash and size are recorded so a later release can be proven; no file to check
        if not present:
            problems.append(f"{run_dir}: listed file missing: {name}")
        elif os.path.getsize(on_disk[name]) != f["bytes"] or sha256_file(on_disk[name]) != f["sha256"]:
            problems.append(f"{run_dir}: {name} does not match its recorded SHA-256/size")
    extra = sorted(name for name in on_disk if name not in listed)
    if extra:
        problems.append(f"{run_dir}: unlisted files: {extra}")
    for name in on_disk:
        if is_per_item_name(name) and withhold_model:
            problems.append(f"{run_dir}: Llama per-item file present in the public tree: {name}")
    # A private copy must never be checked in next to a public run.
    if os.path.isdir(os.path.join(run_dir, "private")):
        problems.append(f"{run_dir}: private/ directory must not be in the public tree")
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


def check_repo_root(root):
    """Refuse private artefacts at the repository root (public tree only)."""
    problems = []
    if os.path.isdir(os.path.join(root, "private")):
        problems.append(f"{root}: private/ directory must not be in the public tree")
    if os.path.isdir(root):
        for name in os.listdir(root):
            if PRIVATE_TARBALL_RE.match(name):
                problems.append(f"{root}: private tarball must not be in the public tree: {name}")
    return problems


def collect(paths):
    problems, n = [], 0
    if not paths:
        problems += check_repo_root(ROOT)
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
