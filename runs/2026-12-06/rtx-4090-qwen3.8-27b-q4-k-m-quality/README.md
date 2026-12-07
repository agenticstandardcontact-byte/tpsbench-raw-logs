# rtx-4090-qwen3.8-27b-q4-k-m-quality

One quality-evaluation run: **Qwen3.8-27B Q4_K_M** on an **NVIDIA GeForce RTX 4090**
(Runpod), started `2026-12-06T11:12:45Z`, full mode, eval.config 1.0. This is the run behind
<https://tpsbench.com/results/rtx-4090-qwen3-8-27b-q4-k-m/>.

**This folder is published in reduced form.** The per-item model answers are withheld, so
**the scores here are corroborated, not recomputable**. The files let you check what was
recorded and that it has not changed since publication. They do not let you re-derive the
scores yourself: recomputation needs the per-item answers listed as withheld below.

The `manifest.json` here is a re-cut of the run's original manifest: same fields, same
values, with only the published files listed. The original manifest (8,668 bytes, SHA-256
`4476a2e43b4a5bfb26161108d6b537d29a01855a53358683e215c76251e7c1e9`) is recorded on
<https://github.com/agenticstandardcontact-byte/tpsbench/issues/15>. That original hash
does not describe this folder; `manifest.json` in this folder does.

The published copy is flat: `scores.json` and `kld.txt` sit at the folder root, because
`validate.py` checks the run folder one level deep. In the original run folder they were
`quality/scores.json` and `quality/kld.txt`; the withheld table below uses those original
paths.

## Published files

| File | Bytes | SHA-256 | Role |
| --- | ---: | --- | --- |
| `gpu-state-before.csv` | 390 | `4bca828dbdd7a0b15619e4304f2b4a4712c5b0641d89719b3772d372573efc3b` | GPU state before the run |
| `gpu-state-after.csv` | 394 | `4d41b7a0413c1407a8cdb70ed9a9a1d516cf516444a988cd669c3d4b12840dc6` | GPU state after the run |
| `system-info.txt` | 21,153 | `f203d9e6f16cd5372b18fcca423df03c8df26030f592b5c2e9f7d1572c413fa6` | CPU, RAM, OS, driver, toolchain |
| `scores.json` | 2,646 | `f4f1cdf824b7525954a6b8a9d830ddd80074600a8120f1f2149e5714d4f1cce6` | per-suite scores and counts |
| `kld.txt` | 109 | `5d26a7c8d23e7a692fa3a3e92467aeb8d8fb8130a8a1e87ee09c21140499daca` | KLD status for this session |

`manifest.json` describes this folder; it cannot record its own hash, so it is the one file
not listed inside itself. `README.md` (this file) is listed in it, so `validate.py` accepts it.

## Withheld files

These are part of the run folder but not published. Their sizes and SHA-256 are given so
the withheld set is identifiable and its omission is auditable.

| File | Bytes | SHA-256 | Why withheld |
| --- | ---: | --- | --- |
| `quality/items-gsm8k.jsonl` | 200,399 | `b99a9f5931dd5e28c8c0ff018c3a965e14eeef0ecbd8d2db158e264d9d736662` | per-item model answers and prompts: publishing them would publish the model's outputs item by item, which the 7 December authorisation (condition 3) forbids |
| `quality/items-humanevalplus.jsonl` | 394,779 | `0622b6364ccd21332eae5f237edfbfa992728d1917ce2069bdfec53d0804b20f` | per-item model answers and prompts, same reason |
| `quality/items-ifeval.jsonl` | 212,014 | `f76fe68d8a9e489b7a617ebb5155b82c0cb7f0d0313a0b823886d87ea653ae03` | per-item model answers and prompts, same reason |
| `quality/items-mbppplus.jsonl` | 117,239 | `d3c00f19b282c53a02f8af2222deac5fc82b900451195995fca480df0e914568` | per-item model answers and prompts, same reason |
| `quality/items-mmlu-pro.jsonl` | 582,099 | `2ad0ebff1b12065c1385427a2ef7f2246fff24b4b76240fd240f4ce83c47b8d8` | per-item model answers and prompts, same reason |
| `quality/server.log` | 769,413 | `e6cc7a4c49fc6fc11776e77b1b9b8069b75f5420da4f6a2df2726073d14a5d3f` | llama-server stdout: request timing and token counts for every item, not needed to check a score, so withheld by default |
| `quality/sandbox.log` | 16,020 | `908db7a129206ba855fd9f8ca6f084f9e5b1e315a35000b142ce19ce381cbf2a` | per-item pass/fail lines from the scoring sandbox (one line per item: id, pass flag, test counts); per-item outcomes, withheld by default |

## What the scores say

| Suite | Result | Items that hit the token cap |
| --- | --- | --- |
| GSM8K | 78/100 (0.780) | 24 of 100 at 512 tokens (2 still correct) |
| HumanEval+ | 140/164 (0.854) | 7 of 164 at 512 tokens (none passed) |
| MBPP+ | 72/100 (0.720) | 1 of 100 at 512 tokens (did not pass) |
| IFEval | 74/100 (0.740) | 10 of 100 at 1024 tokens (3 still passed) |
| MMLU-Pro | 94/140 (0.671) | 39 of 140 at 1024 tokens (none correct) |

Coding pass rate 0.803 (95% CI 0.751-0.847) against a base pass rate of 0.886; text mean
0.730; summary mean 0.766; no overall headline score is published. Every capped item was
scored on output that stopped at the cap, so each figure is a lower bound under this cap.
MMLU-Pro 0.671 is a floor rather than a clean measure.

KLD was **not measured** in this session: no Q8_0 reference quant ran, so there were no
base logits to compare against. `kld.txt` says exactly that, and the stored scores record
`kld_status: skipped` with the reason `no Q8_0 base logits in this session: the KLD
reference quant was not run`. `manifest.json` in this folder records the same skipped
status and the same reason. The scores are unaffected.

## Checking it

```bash
git clone https://github.com/agenticstandardcontact-byte/tpsbench-raw-logs
cd tpsbench-raw-logs
pip install jsonschema
python scripts/validate.py runs/2026-12-06/rtx-4090-qwen3.8-27b-q4-k-m-quality
```

`validate.py` checks the manifest against `schema/run-manifest.schema.json`, verifies every
listed file's SHA-256 and size, and rejects files that are not listed.
