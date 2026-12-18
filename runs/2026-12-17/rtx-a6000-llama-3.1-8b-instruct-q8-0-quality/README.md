# rtx-a6000-llama-3.1-8b-instruct-q8-0-quality

One quality-evaluation run: **Llama 3.1 8B Instruct Q8_0** on an **NVIDIA RTX A6000**
(Runpod), 2026-12-17, full mode, eval.config 1.0. The run behind
<https://tpsbench.com/results/a6000-llama-3-1-8b-instruct-q8-0/>. Its KLD role in the quantisation comparison is
`reference`.

**This folder is published in reduced form.** The per-item model answers are withheld, so
**the scores here are corroborated, not recomputable**. The files let you check what was
recorded and that it has not changed since publication. They do not let you re-derive the
scores yourself: recomputation needs the per-item answers listed as withheld below.

The `manifest.json` here is a re-cut of the run's original manifest: same fields, same
values, with only the published files listed. The original manifest (9,723 bytes,
SHA-256 `c1794cc067219db8dce6ddda7585563b9b4bb49b6d739b674a254479804e0df0`) is recorded on
<https://github.com/agenticstandardcontact-byte/tpsbench-raw-logs/pull/21>. That original
hash does not describe this folder; `manifest.json` in this folder does.

The published copy is flat: `scores.json`, `kld.txt` and `server.log` sit at the folder
root, because `validate.py` checks the run folder one level deep. In the original run
folder they were `quality/scores.json`, `quality/kld.txt` and `quality/server.log`; the
withheld table below uses those original paths.

## Published files

| File | Bytes | SHA-256 | Role |
| --- | ---: | --- | --- |
| `gpu-state-after.csv` | 390 | `ce54844c6c8e81c96b3efac5d5e49ef866dad4f32d053f5f4d7d781506a759e7` | GPU state after the run |
| `gpu-state-before.csv` | 389 | `638fa118239979e48b406728251aac51537a824d74ff37ca7b3a6e16f2d6e6bc` | GPU state before the run |
| `kld.txt` | 1,525 | `f2ead3a4793e685fa32be9c734c01f168c8cd606b5a62d2a07d2018f95099006` | KLD status for this session |
| `scores.json` | 3,680 | `7bc2f49d78bc9a3771bdb40bcc27e42a71e42bbe163636b88ba93a5325a77eaf` | per-suite scores and counts |
| `server.log` | 666,010 | `ccc13e6a6e5dc57a06bfc0e45d631381440f79ec26c02d28b10f57357109942f` | llama-server log for the run |
| `system-info.txt` | 21,154 | `8aa3f2a844dee306e8e1883aa5a196ecab63934c4036592a2c398e0773f28d5d` | CPU, RAM, OS, driver, toolchain |

`manifest.json` describes this folder; it cannot record its own hash, so it is the one file
not listed inside itself. `README.md` (this file) is listed in it, so `validate.py` accepts it.

## Withheld files

Per-item answers and the scoring sandbox log are withheld for this model family. Their
hashes are recorded in `scores.json` under `private_verification`, so the scores stay
checkable against bytes that are not published.

| File (original path) | Bytes | SHA-256 |
| --- | ---: | --- |
| `quality/items-gsm8k.jsonl` | 165,586 | `daa429b49e0fd8375f1858c51116cad6a4ada3753296998c91425a3b0b6072ba` |
| `quality/items-humanevalplus.jsonl` | 395,683 | `037a60d07161d8b7c5b0b1a15252a51be29f782d708d561fe4b1efd047575547` |
| `quality/items-ifeval.jsonl` | 244,689 | `b126b5f0e33592b395d1e55cfde4d24b7e97de9fee42eb935616597fe2c458b3` |
| `quality/items-mbppplus.jsonl` | 115,066 | `7ffebd7e54a9af307657b3fbdfd237592bf0614373a13b817ae26b22e6548de4` |
| `quality/items-mmlu-pro.jsonl` | 416,789 | `96f1f39b700d6d0656b06a4083a5e14916af21165f0dd9887fee9ffce5a937e1` |
| `quality/sandbox.log` | 18,234 | `fbefc20b36b5342a7ee17aaacd6283bd77ab799a37a76d23f10688787b60703a` |
