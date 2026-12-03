# Quality scorer snapshot

This tree is a copy of the quality-eval scorer from the TPS Bench site repository,
commit `1d313f542de0922fc6ad3f3c289de227e62259aa` (pull request tpsbench#76), so this
**public** repository can re-score published quality results without checking out a
private repo or using any GitHub secret.

It is `pipeline/eval.config.json`, `pipeline/evals/subsets/` and the scorer tools
(`eval_score.py`, `eval_datasets.py`, `quality_scores.py`, `make_manifest.py`,
`sandbox/`, `ifeval/`). The prompt pack is not copied: gold answers and tests are
read from the pinned dataset files, which `eval_datasets.py fetch` downloads from
Hugging Face and checks against the SHA-256 values in `eval.config.json`.

After tpsbench#76 is merged, keep this snapshot in sync with the site repository's
`pipeline/` tree (same files, same commit recorded here). Do not run the scorer on
a billed GPU pod. Third-party licences are in the repository-root `NOTICE.md` and
in `tools/ifeval/LICENSE`.

    python3 scripts/quality-pipeline/tools/eval_datasets.py fetch --cache DIR
    python3 scripts/rescore.py --cache DIR --nltk-data DIR

`scripts/quality-pipeline/SNAPSHOT.json` records that commit and the SHA-256 of every snapshotted file (schema plus this tree). `scripts/check_snapshot.py` (run in CI) checks that the tree still matches the commit it names.
