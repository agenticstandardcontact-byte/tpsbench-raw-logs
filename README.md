# TPS Bench raw logs

This repository holds the **unedited raw output** behind every result published on
[tpsbench.com](https://tpsbench.com): the `llama-bench` output, quality-eval logs
(schema 1.1), the machine's hardware and software details, and a manifest that
fingerprints every file.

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
                                        a later attempt on the same UTC date uses a suffix, e.g. ...-q4-k-m-2
      manifest.json                     what was run, on what, with SHA-256 of every other file
      llama-bench.json                  raw llama-bench output (stdout, -o json), untouched
      llama-bench.stderr.txt            raw stderr (CUDA device detection, warnings, errors)
      system-info.txt                   OS, CPU, RAM, nvidia-smi, nvidia-smi -q, nvcc, build flags
      gpu-state-before.csv              temperature, clocks, power just before the run
      gpu-state-after.csv               the same just after (shows throttling, if any)
      download-error.txt                present when the GGUF download or checksum failed (expected vs actual)
    <gpu>-<model>-<quant>-quality/      a quality-eval run (schema 1.1, run_type quality); same date folder
      manifest.json                     identity, settings, quality block, SHA-256 of every other file
      system-info.txt, gpu-state-*.csv  same hardware snapshots as a speed run
      quality/
        items-<suite>.jsonl             per-item prompts, model output, and scores (see withheld, below)
        scores.json                     suite and headline scores (coding_pass_rate, text_mean, summary_mean, KLD)
        kld.txt                         raw llama-perplexity KL-divergence output (Q4 vs Q8)
        server.log                      llama-server log (no prompts or outputs at default verbosity)
        sandbox.log                     code-execution log (withheld for Llama, with the items files)
NOTICE.md                               third-party dataset licences for quality items and the scorer
schema/
  run-manifest.schema.json              JSON Schema for manifest.json (1.0 speed runs and 1.1 quality runs)
scripts/
  validate.py                           checks schema, SHA-256, and that withheld / Llama item files are absent
  rescore.py                            re-scores public quality runs with eval_score.py --check (CI)
  quality-pipeline/                     snapshot of the site-repo scorer, so CI needs no private checkout
examples/
  cpu-stories15m-q4-0-q4-0/             a real smoke test on a toy model, NOT a result; shows the speed layout
  cpu-fixture-model-q4-k-m-quality/     a fixture quality run, NOT a result; used by the re-score CI job
```

Failed runs are kept, including download and checksum failures: the folder still exists, with
`status: "error"` and a `failure_reason` in the manifest. See [Failed runs](#failed-runs).

## Run manifest

`manifest.json` follows [`schema/run-manifest.schema.json`](schema/run-manifest.schema.json).
Schema **1.0** is a speed (`llama-bench`) run. Schema **1.1** also accepts `run_type: "quality"`
runs, which add a `quality` block and files under `quality/`. Existing 1.0 manifests stay valid.
Main fields:

| Field | Meaning |
| --- | --- |
| `run_id`, `timestamp_utc`, `provider` | identity, start time, where the machine was rented |
| `run_kind` | `benchmark` (publishable), `smoke-test` or `fixture` (tooling checks, never published) |
| `status`, `failure_reason` | `ok`, or `error` with why (e.g. `out_of_memory`) |
| `gpu`, `cpu`, `os` | detected from the machine: GPU name, VRAM, driver, CUDA, compute capability, CPU, kernel |
| `llama_cpp` | repository, 40-character commit, build flags, compiler |
| `model` | Hugging Face repo and revision, file name, quant, size, SHA-256 of the GGUF |
| `run_type` | `speed` (default when absent) or `quality` (schema 1.1) |
| `quality` | quality runs only: mode, sampling, per-suite status, KLD role, scorer block |
| `settings` | speed: prompt length, generation length, GPU layers, repetitions. quality: `n_ctx`, `n_gpu_layers`, `n_parallel` |
| `command` | the exact llama-bench (speed) or llama-server (quality) command line |
| `files` | every raw file in the folder with SHA-256 and size; quality files use a `quality/` path. `withheld: true` means the bytes live only in `tpsbench-withheld` |

To check a run yourself:

```bash
pip install jsonschema   # on Debian 13: sudo apt install python3-jsonschema  (PEP 668)
python3 scripts/validate.py                         # this repo's runs/ and examples/
python3 scripts/validate.py /path/to/a/run-folder   # or a runs/<date>/<run_id>/ tree
# Re-score public quality results (needs the pinned datasets and NLTK punkt_tab):
python3 scripts/quality-pipeline/tools/eval_datasets.py fetch --cache ~/tpsbench-datasets
python3 scripts/rescore.py --cache ~/tpsbench-datasets --nltk-data ~/nltk_data
```

`validate.py` also rejects any file marked `withheld` that is present in the tree, and any
Llama per-item file (`quality/items-*.jsonl`, `quality/sandbox.log`) even if the flag was
forgotten. Withheld files that are correctly absent are not treated as missing: the manifest
still records their SHA-256 and size so a later release can be proven to be the same bytes.
The withhold rule matches `eval.config.json` (`llama-3.1-8b-instruct`, and any slug starting
with `llama`, until it appears in `release_approved_slugs`).

## Benchmark harness

This section is the public description of how every published run is produced, so the
[methodology page](https://tpsbench.com/methodology) can point here. The values below are
taken from `pipeline/bench.config.json` and `pipeline/run_bench.sh` in the TPS Bench site
repository (the implementation lives there; this is the record of what it does).

### Pinned llama.cpp

Every published run uses [llama.cpp](https://github.com/ggml-org/llama.cpp) built from one
fixed revision:

* Release tag: `b12843`
* Commit: `918fe468dbaae80bcdaf975c1b368023f2578ead`

The CUDA build is Release, with `LLAMA_CURL=OFF` and `LLAMA_OPENSSL=OFF`, and is compiled
only for the compute capability of GPU 0 (`GGML_CUDA=ON`, `CMAKE_CUDA_ARCHITECTURES` set
from `nvidia-smi --query-gpu=compute_cap` on device 0).

### Command

The harness runs:

```
llama-bench -m <model>.gguf -p 512 -n 128 -ngl 99 -r 5 -o json
```

Settings come from `bench.config.json` (`n_prompt` 512, `n_gen` 128, `n_gpu_layers` 99,
`repetitions` 5):

* `-m` — the pinned GGUF for that model and quant (the manifest `command` field records
  the file name; the process is invoked with the full path)
* `-p 512` — 512-token prompt (prompt speed, `pp512`)
* `-n 128` — 128-token generation (generation speed, `tg128`)
* `-ngl 99` — all layers on the GPU
* `-r 5` — 5 repetitions after llama-bench's built-in warm-up
* `-o json` — raw JSON on stdout, saved unedited as `llama-bench.json`

All other llama-bench settings are left at the defaults of the pinned build. The process is
wrapped in `timeout 1200` (20 minutes per model, `timeout_seconds_per_model` in the config).
Stderr is saved unedited as `llama-bench.stderr.txt`.

### GPU 0 only

Only GPU 0 is used, even if the machine has several cards. The harness enforces this by
setting `CUDA_VISIBLE_DEVICES=0` on the `llama-bench` process. GPU state snapshots
(`nvidia-smi -i 0`) and the CUDA architecture used for the build also target device 0. If
more than one GPU is visible, the harness logs a warning and still benchmarks device 0 only.

### Models and quantisations

Panel version 1.0 (`bench.config.json`) has eight model/quant configurations: four models, each
at Q4_K_M and Q8_0. The 2 December 2026 RTX 3090 session also ran Qwen3.8-27B at Q4_K_M only, from
the next panel definition (`bench.config.next.json`, 1.1-next), with the same llama.cpp build and
settings. Its Q8_0 file (29.1 GB) does not fit in 24 GB. Files are downloaded from a pinned
Hugging Face revision and checked against the published SHA-256 and file size before the run.

| Model | Slug | Quant | File | Hugging Face repo | Revision | Size (bytes) | SHA-256 |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| Llama 3.1 8B Instruct | `llama-3.1-8b-instruct` | Q4_K_M | `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` | `bartowski/Meta-Llama-3.1-8B-Instruct-GGUF` | `bf5b95e96dac0462e2a09145ec66cae9a3f12067` | 4920739232 | `7b064f5842bf9532c91456deda288a1b672397a54fa729aa665952863033557c` |
| Llama 3.1 8B Instruct | `llama-3.1-8b-instruct` | Q8_0 | `Meta-Llama-3.1-8B-Instruct-Q8_0.gguf` | `bartowski/Meta-Llama-3.1-8B-Instruct-GGUF` | `bf5b95e96dac0462e2a09145ec66cae9a3f12067` | 8540775840 | `9da71c45c90a821809821244d4971e5e5dfad7eb091f0b8ff0546392393b6283` |
| Qwen2.5 7B Instruct | `qwen2.5-7b-instruct` | Q4_K_M | `Qwen2.5-7B-Instruct-Q4_K_M.gguf` | `bartowski/Qwen2.5-7B-Instruct-GGUF` | `8911e8a47f92bac19d6f5c64a2e2095bd2f7d031` | 4683074240 | `65b8fcd92af6b4fefa935c625d1ac27ea29dcb6ee14589c55a8f115ceaaa1423` |
| Qwen2.5 7B Instruct | `qwen2.5-7b-instruct` | Q8_0 | `Qwen2.5-7B-Instruct-Q8_0.gguf` | `bartowski/Qwen2.5-7B-Instruct-GGUF` | `8911e8a47f92bac19d6f5c64a2e2095bd2f7d031` | 8098525888 | `9c6a6e61664446321d9c0dd7ee28a0d03914277609e21bc0e1fce4abe780ce1b` |
| Qwen2.5 14B Instruct | `qwen2.5-14b-instruct` | Q4_K_M | `Qwen2.5-14B-Instruct-Q4_K_M.gguf` | `bartowski/Qwen2.5-14B-Instruct-GGUF` | `05244aa5d871c661c80082a15d3bce44714d068d` | 8988110976 | `e47ad95dad6ff848b431053b375adb5d39321290ea2c638682577dafca87c008` |
| Qwen2.5 14B Instruct | `qwen2.5-14b-instruct` | Q8_0 | `Qwen2.5-14B-Instruct-Q8_0.gguf` | `bartowski/Qwen2.5-14B-Instruct-GGUF` | `05244aa5d871c661c80082a15d3bce44714d068d` | 15701598336 | `23ca481b8226b2492ba8f3eb7af41e0f99d8605c16fb6dec7bc5cf6716b673cf` |
| Mistral 7B Instruct v0.3 | `mistral-7b-instruct-v0.3` | Q4_K_M | `Mistral-7B-Instruct-v0.3-Q4_K_M.gguf` | `bartowski/Mistral-7B-Instruct-v0.3-GGUF` | `61fd4167fff3ab01ee1cfe0da183fa27a944db48` | 4372812000 | `1270d22c0fbb3d092fb725d4d96c457b7b687a5f5a715abe1e818da303e562b6` |
| Mistral 7B Instruct v0.3 | `mistral-7b-instruct-v0.3` | Q8_0 | `Mistral-7B-Instruct-v0.3-Q8_0.gguf` | `bartowski/Mistral-7B-Instruct-v0.3-GGUF` | `61fd4167fff3ab01ee1cfe0da183fa27a944db48` | 7702565088 | `404857e776114baada71a08ebd3bba79d721ec7fca99705e7e7b892ae8bc583f` |
| Qwen3.8-27B (1.1-next only) | `qwen3.8-27b` | Q4_K_M | `Qwen3.8-27B-Q4_K_M.gguf` | `bartowski/Qwen3.8-27B-GGUF` | `87410e7b9a5c21e6ca70c0c9cc5237de909fe621` | 17442399968 | `880a52af8317974f7b4b064a6bc29ff49e188b91aa218e08eea3078b6b1cc673` |

Changing that config changes what is measured. The site repository bumps `config_version`
and updates the methodology page when it does.

### Failed runs

Every failed run is kept. The manifest records `status: "error"` and a `failure_reason`:

* `timeout` (llama-bench exit code 124)
* `out_of_memory`
* `model_load_failed`
* `benchmark_failed`
* `download_failed` (the GGUF could not be downloaded, or its size did not match)
* `checksum_mismatch` (the SHA-256 did not match)
* `eval_timeout` (quality runs: the session or per-config time box was reached)
* `server_failed` (quality runs: llama-server failed to start or serve)

Those last two also write a `download-error.txt` in the run folder with the expected and actual
size and SHA-256.

Raw files that were produced are left unedited. Failures are not dropped, overwritten, or
rewritten to look like successes. If the same GPU, model and quant is run again on the same
UTC date, the new attempt is written to a sibling folder with a numeric suffix (`-2`, `-3`,
…) and the earlier folder is left untouched.

Keeping download and checksum failures, and never overwriting an existing run folder, is
implemented in the site repository's `run_bench.sh` ([tpsbench#52](https://github.com/agenticstandardcontact-byte/tpsbench/pull/52), stacked on #50). Until that change is
merged, an older harness may still drop those cases or overwrite a same-day folder.

## How the numbers get onto the website

The scripts that produce these folders and turn them into the website's results file live
in the TPS Bench site repository under `pipeline/` (`run_bench.sh`, `tools/normalise.py`).
What those scripts do is described in [Benchmark harness](#benchmark-harness) above. The
website's speeds are read directly from `llama-bench.json` in each folder, never typed in
by hand. Quality figures are re-derived from `quality/items-*.jsonl`, `quality/scores.json`
and `quality/kld.txt`; CI in this repository re-runs `eval_score.py --check` on every
public (non-withheld) quality run and fails if any number differs. Only manifests with
`run_kind: "benchmark"` are published; smoke tests and fixtures are not.

## What is not in here

No personal data. Hostnames are omitted and GPU serial numbers/UUIDs are redacted from the system
info. Model files themselves are not stored; they are identified by repo, revision and SHA-256.
Llama 3.1 per-item outputs and the matching `quality/sandbox.log` are not stored here; they are
listed in the manifest as `withheld` and kept only in the private `tpsbench-withheld` repository
until a licence sign-off. Aggregate Llama scores (`quality/scores.json`) are published.

## Third-party content

Quality item files include prompts and answers from HumanEval+, MBPP+, GSM8K, MMLU-Pro and
IFEval. That text stays under each dataset's own licence. The Wikitext-2 corpus used for KLD
is **not** redistributed (only the URL, SHA-256 and the resulting statistics are published).
See [`NOTICE.md`](NOTICE.md) for the pinned revisions, attributions and model-output rules.

## Licence

The data in this repository is licensed under
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
You may share and adapt it, including commercially, as long as you give credit to **TPS Bench
(tpsbench.com)**. The full text is in [`LICENSE`](LICENSE). The scripts in `scripts/` are provided
under the same licence for simplicity, except the vendored IFEval checks
(`scripts/quality-pipeline/tools/ifeval/`), which remain Apache-2.0 (see that folder's LICENSE).
Third-party dataset text inside quality item files stays under the licences in [`NOTICE.md`](NOTICE.md).

Models are the property of their respective authors and are covered by their own licences. We
publish speed measurements and, where the model licence allows, quality-eval item files; Llama
3.1 per-item outputs are withheld as described above.
