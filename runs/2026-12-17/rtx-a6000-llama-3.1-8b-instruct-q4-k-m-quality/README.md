# rtx-a6000-llama-3.1-8b-instruct-q4-k-m-quality

One quality-evaluation run: **Llama 3.1 8B Instruct Q4_K_M** on an **NVIDIA RTX A6000**
(Runpod), 2026-12-17, full mode, eval.config 1.0. The run behind
<https://tpsbench.com/results/a6000-llama-3-1-8b-instruct-q4-k-m/>. Its KLD role in the quantisation comparison is
`compare`.

**This folder is published in reduced form.** The per-item model answers are withheld, so
**the scores here are corroborated, not recomputable**. The files let you check what was
recorded and that it has not changed since publication. They do not let you re-derive the
scores yourself: recomputation needs the per-item answers listed as withheld below.

The `manifest.json` here is a re-cut of the run's original manifest: same fields, same
values, with only the published files listed. The original manifest (9,792 bytes,
SHA-256 `0e5f9ade91ec366e32ab18723807b00e2bdcd706617e0fffcfe4bc14d8cc99fa`) is recorded on
<https://github.com/agenticstandardcontact-byte/tpsbench-raw-logs/pull/21>. That original
hash does not describe this folder; `manifest.json` in this folder does.

The published copy is flat: `scores.json`, `kld.txt` and `server.log` sit at the folder
root, because `validate.py` checks the run folder one level deep. In the original run
folder they were `quality/scores.json`, `quality/kld.txt` and `quality/server.log`; the
withheld table below uses those original paths.

## Published files

| File | Bytes | SHA-256 | Role |
| --- | ---: | --- | --- |
| `gpu-state-after.csv` | 393 | `35a3f69f85a41cea554fac69378a32928a008591052174ea92ce4e3b61ce7715` | GPU state after the run |
| `gpu-state-before.csv` | 389 | `f28f1498825af4d9dc8676f2044918aa57bdabe7ece72b5ac47c192c4391303c` | GPU state before the run |
| `kld.txt` | 10,180 | `9a32af7b65b6e8a1f669300eaedb3f83f29862d99ca5ae856eafae1706cb4fd9` | KLD status for this session |
| `scores.json` | 3,813 | `873e416a4b6864c46dc98bf7053b87f365e18710d0a3f2431f4c98b71721d333` | per-suite scores and counts |
| `server.log` | 643,888 | `90160abd38a895e95f2800694879e287aefb8839b64442e553505b4b10e42584` | llama-server log for the run |
| `system-info.txt` | 21,154 | `c31b9cec842992fc89a1d6babb1c6a317a3cd7748623f8bdddad2618a580f552` | CPU, RAM, OS, driver, toolchain |

`manifest.json` describes this folder; it cannot record its own hash, so it is the one file
not listed inside itself. `README.md` (this file) is listed in it, so `validate.py` accepts it.

## Withheld files

Per-item answers and the scoring sandbox log are withheld for this model family. Their
hashes are recorded in `scores.json` under `private_verification`, so the scores stay
checkable against bytes that are not published.

| File (original path) | Bytes | SHA-256 |
| --- | ---: | --- |
| `quality/items-gsm8k.jsonl` | 168,477 | `be2adf3b23ac1cd5059942862fd9358fbc8bd02ea2cc980be0efce31550a6ebf` |
| `quality/items-humanevalplus.jsonl` | 395,747 | `45bfbbe0543a96051c8408fe6101ffbffd456ff9125250154d71be1c0860e9f6` |
| `quality/items-ifeval.jsonl` | 243,869 | `c498fafe02d9e71041b432b0c3cbc2982ffde6ea6dcc550c4c1c57e6c6a23aac` |
| `quality/items-mbppplus.jsonl` | 118,938 | `db739aeb28d24d69e28adb4de1770e25c1b447f4e534cf31a25a04668bbf1484` |
| `quality/items-mmlu-pro.jsonl` | 407,918 | `c7369ec42c434f92294f85b5e9eec6dc3a47248efcc143f79422dd85cee10428` |
| `quality/sandbox.log` | 18,553 | `dfb5ad4d21105397e9b2f3b1a6ab34c3dad0f2bf0c3db239f40384316e95fa36` |
