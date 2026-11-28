# TPS Bench raw logs

This repository holds the **unedited raw output** behind every result published on
[tpsbench.com](https://tpsbench.com): the `llama-bench` output, the machine's hardware and
software details, and a manifest that fingerprints every file.

If a number on the TPS Bench website cannot be traced to a folder in this repository, treat it as
an error and [tell us](mailto:privacy@tpsbench.com). Nothing is published on the site before its raw
log is here.

## What a result means

TPS Bench measures two things for each GPU, model and quantisation (compression level), both in
tokens per second (a token is roughly three-quarters of a word):

* **Prompt speed**: how fast the GPU reads a 512-token prompt (`pp512`, prompt processing)
* **Generation speed**: how fast it writes a 128-token reply (`tg128`, text generation)

Each is repeated 5 times, and we record the average and how much it varied between repeat runs
(standard deviation). Tool: [llama.cpp](https://github.com/ggml-org/llama.cpp) `llama-bench`,
built from one pinned commit. The full method is on the
[methodology page](https://tpsbench.com/methodology).

## Layout

```
runs/
  <YYYY-MM-DD>/                         date the run started (UTC)
    <gpu>-<model>-<quant>/              the run id, e.g. rtx-4090-llama-3.1-8b-instruct-q4-k-m
      manifest.json                     what was run, on what, with SHA-256 of every other file
      llama-bench.json                  raw llama-bench output (stdout, -o json), untouched
      llama-bench.stderr.txt            raw stderr (CUDA device detection, warnings, errors)
      system-info.txt                   OS, CPU, RAM, nvidia-smi, nvidia-smi -q, nvcc, build flags
      gpu-state-before.csv              temperature, clocks, power just before the run
      gpu-state-after.csv               the same just after (shows throttling, if any)
schema/
  run-manifest.schema.json              JSON Schema for manifest.json
scripts/
  validate.py                           checks schema + SHA-256 of every run (also run in CI)
examples/
  cpu-stories15m-q4-0-q4-0/             a real smoke test on a toy model, NOT a result; shows the layout
```

Failed runs are kept: if a model did not fit in the card's memory the folder still exists, with
`status: "error"` and a `failure_reason` in the manifest.

## Run manifest

`manifest.json` follows [`schema/run-manifest.schema.json`](schema/run-manifest.schema.json).
Main fields:

| Field | Meaning |
| --- | --- |
| `run_id`, `timestamp_utc`, `provider` | identity, start time, where the machine was rented |
| `run_kind` | `benchmark` (publishable), `smoke-test` or `fixture` (tooling checks, never published) |
| `status`, `failure_reason` | `ok`, or `error` with why (e.g. `out_of_memory`) |
| `gpu`, `cpu`, `os` | detected from the machine: GPU name, VRAM, driver, CUDA, compute capability, CPU, kernel |
| `llama_cpp` | repository, 40-character commit, build flags, compiler |
| `model` | Hugging Face repo and revision, file name, quant, size, SHA-256 of the GGUF |
| `settings` | prompt length, generation length, GPU layers, repetitions |
| `command` | the exact llama-bench command line |
| `files` | every raw file in the folder with SHA-256 and size |

To check a run yourself:

```bash
pip install jsonschema
python3 scripts/validate.py
```

## How the numbers get onto the website

The harness that produces these folders, and the script that turns them into the website's
results file, are in the TPS Bench site repository under `pipeline/`. The website's speeds are
read directly from `llama-bench.json` in each folder, never typed in by hand.

## What is not in here

No personal data. Hostnames are omitted and GPU serial numbers/UUIDs are redacted from the system
info. Model files themselves are not stored; they are identified by repo, revision and SHA-256.

## Licence

The data in this repository is licensed under
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
You may share and adapt it, including commercially, as long as you give credit to **TPS Bench
(tpsbench.com)**. The full text is in [`LICENSE`](LICENSE). The scripts in `scripts/` are provided
under the same licence for simplicity.

Models are the property of their respective authors and are covered by their own licences; we only
publish speed measurements.
