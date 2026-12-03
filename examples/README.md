# Example run folder

`cpu-stories15m-q4-0-q4-0/` is a **real but unpublished smoke test**: the harness was run on a
CPU-only virtual machine with a 19 MB toy model (`stories15M`) to prove the tooling works end to
end. Its manifest has `run_kind: "smoke-test"`, so it is **not a benchmark result** and is
ignored by the TPS Bench website. It is here only to show what a run folder looks like.
Real results live under `runs/`.

`cpu-fixture-model-q4-k-m-quality/` is a **fixture**, not a benchmark result. Its manifest has
`run_kind: "fixture"` and `run_type: "quality"`. It holds one item from each quality suite, with
known outputs, so CI can run `eval_score.py --check` and prove that published scores re-derive
from the per-item files. It is not a measurement of any real model.
