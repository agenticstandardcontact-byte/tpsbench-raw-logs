# Third-party content in TPS Bench quality evals

Quality run folders (`runs/<date>/<run_id>-quality/`) and the scorer snapshot under
`scripts/quality-pipeline/` contain text from the datasets below. That text stays under
its own licence; the TPS Bench CC BY 4.0 licence covers only TPS Bench's own material.
Pins (repo, revision, data-file SHA-256) are in `scripts/quality-pipeline/eval.config.json`,
a snapshot of `pipeline/eval.config.json` in the site repository.

| Dataset | Source (pinned revision) | Licence | Attribution |
| --- | --- | --- | --- |
| HumanEval+ | `evalplus/humanevalplus` @ `d32357cf319e50e9c8d8dab5ea876c72b0fd321b` | Apache-2.0 | EvalPlus team (Liu et al., 2023), built on OpenAI HumanEval (MIT, Copyright (c) 2021 OpenAI) |
| HumanEval (base tests only) | `openai/openai_humaneval` @ `7dce6050a7d6d172f3cc5c32aa97f52fa1a2e544` | MIT | Copyright (c) 2021 OpenAI |
| MBPP+ | `evalplus/mbppplus` @ `b2d74c91837c3f2a20c1299ae98133cbe7cfa077` | Apache-2.0 | EvalPlus team, built on Google MBPP (CC BY 4.0, Austin et al., 2021) |
| GSM8K | `openai/gsm8k` (config `main`) @ `740312add88f781978c0658806c59bc2815b9866` | MIT | Copyright (c) 2021 OpenAI (Cobbe et al., 2021) |
| MMLU-Pro | `TIGER-Lab/MMLU-Pro` @ `b189ec765aa7ed75c8acfea42df31fdae71f97be` | MIT | Copyright (c) 2024 TIGER-Lab (Wang et al., 2024) |
| IFEval | `google/IFEval` @ `966cd89545d6b6acfd7638bc708b98261ca58e84` | Apache-2.0 | Google LLC (Zhou et al., 2023) |
| IFEval checks (code) | `google-research/google-research` @ `e6890f85757dd84e27ca6df2dd30651dafad28e0`, vendored in `scripts/quality-pipeline/tools/ifeval/` with its LICENSE | Apache-2.0 | Google LLC; two marked local changes |
| Wikitext-2 (KLD corpus) | `ggml-org/ci` @ `927b3642933080f1b0e811e2f916e14c292992f9`, `wikitext-2-raw-v1.zip` | CC BY-SA 3.0 / GFDL | **Not redistributed**: only its URL, SHA-256 and the resulting statistics (`quality/kld.txt`) are published |

Model outputs: Qwen2.5 and Mistral 7B v0.3 per-item outputs are published under this notice.
Llama 3.1 per-item outputs are **withheld** (Llama 3.1 Community Licence, pending CEO sign-off) and
kept only in the private `tpsbench-withheld` repository; their aggregate scores are published.
Qwen3.8-27B (Qwen Community License 1.0) is not in the live panel; its publication rule needs a
decision before its outputs are published.

`scripts/validate.py` fails CI if a file marked `withheld`, or a Llama per-item file
(`quality/items-*.jsonl`, `quality/sandbox.log`), is present in this public tree.
