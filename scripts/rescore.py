#!/usr/bin/env python3
"""Re-score published quality runs with eval_score.py --check (TB-33 / design §10).

Walks this repository's runs/ and examples/ (or paths given on the command line).
For each quality run whose per-item files are public, re-scores in memory and
fails if any number differs from quality/scores.json. Runs whose items are
withheld (Llama, design §7.6) are skipped: those are re-scored only in the
private tpsbench-withheld repository, never from public files.

The scorer is the snapshot under scripts/quality-pipeline/ (tpsbench@1d313f542de0922fc6ad3f3c289de227e62259aa).
No repo secrets are used: datasets are fetched from public Hugging Face URLs.

    python3 scripts/rescore.py --cache DIR --nltk-data DIR
    python3 scripts/rescore.py --cache DIR --nltk-data DIR path/to/run-or-tree
"""
import argparse, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.join(ROOT, "scripts", "quality-pipeline")
EVAL_SCORE = os.path.join(PIPE, "tools", "eval_score.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import validate as val  # noqa: E402


def quality_runs(paths):
    """Yield run directories with a quality manifest."""
    if not paths:
        paths = [os.path.join(ROOT, "runs"), os.path.join(ROOT, "examples")]
    found = []
    for raw in paths:
        path = os.path.abspath(raw)
        if val.is_run_dir(path):
            found.append(path)
            continue
        if not os.path.isdir(path):
            sys.exit(f"rescore: not a directory: {raw}")
        dated = [os.path.join(path, d) for d in sorted(os.listdir(path))
                 if os.path.isdir(os.path.join(path, d)) and not val.is_run_dir(os.path.join(path, d))]
        if dated and any(
            val.is_run_dir(os.path.join(dpath, name))
            for dpath in dated
            for name in os.listdir(dpath)
        ):
            found.extend(run_dir for run_dir, _ in val.walk_runs_tree(path))
        else:
            for name in sorted(os.listdir(path)):
                p = os.path.join(path, name)
                if val.is_run_dir(p):
                    found.append(p)
    for run_dir in found:
        m = json.load(open(os.path.join(run_dir, "manifest.json"), encoding="utf-8"))
        if m.get("run_type") == "quality":
            yield run_dir, m


def is_withheld_run(manifest):
    if any(f.get("withheld") for f in manifest.get("files", [])):
        return True
    return val.model_items_must_be_withheld(manifest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True, help="dataset cache (eval_datasets.py fetch)")
    ap.add_argument("--nltk-data", required=True, help="folder holding tokenizers/punkt_tab")
    ap.add_argument("--sandbox", default="bwrap", choices=["auto", "docker", "bwrap"])
    ap.add_argument("paths", nargs="*", help="run folder or runs/ tree (default: this repo's runs/ and examples/)")
    a = ap.parse_args()
    if not os.path.isfile(EVAL_SCORE):
        sys.exit(f"rescore: missing {EVAL_SCORE}")

    runs = list(quality_runs(a.paths))
    if not runs:
        print("rescore: no quality run folders found; nothing to re-score (OK)")
        return
    failed, skipped, checked = [], 0, 0
    for run_dir, m in runs:
        run_id = m.get("run_id", os.path.basename(run_dir))
        if is_withheld_run(m):
            print(f"SKIP {run_id}: per-item files withheld (re-score only in tpsbench-withheld)")
            skipped += 1
            continue
        cmd = [sys.executable, EVAL_SCORE, "--run-dir", run_dir, "--cache", a.cache,
               "--nltk-data", a.nltk_data, "--sandbox", a.sandbox, "--check"]
        print(f"CHECK {run_id}")
        r = subprocess.run(cmd)
        if r.returncode != 0:
            failed.append(run_id)
        else:
            checked += 1
    print(f"rescore: checked {checked}, skipped withheld {skipped}, failed {len(failed)}")
    if failed:
        sys.exit("eval_score --check failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
