# Runs on 2026-12-14

One session ran on this date, on an RTX A6000. It used llama.cpp b12977 (`1579b02545274244eb159d204218d8dfab37baf0`) and `llama-bench -p 512 -n 128 -ngl 99 -r 5 -o json`. Every earlier run in this repository used b12843 (`918fe468dbaae80bcdaf975c1b368023f2578ead`), so these numbers are not directly comparable with those.

## `rtx-a6000-*`

* Runpod pod `vuj7uhdznwa61i`, `NVIDIA RTX A6000` 48 GB, driver 595.112.07, CUDA 13.2, compute capability 8.6, power limit 300 W.
* First run on a build other than b12843: b12977 is the release tag for commit `1579b025…baf0` (llama.cpp 1.1.1). llama-bench prints the seven-character commit `1579b02` in its own JSON, which is that same commit, not a different build.
* Panel: Qwen4 35B A3B at UD-Q4_K_M, one of the eleven configs in `bench.config.next.json` (config_version 1.1-next). The weights are a two-part GGUF: `Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf` (23,664,328,800 B, sha256 `d37d1909…b5f433`) and `Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf` (11,520,258,240 B, sha256 `419b9385…8dc4b4`), 35,184,587,040 B together.
* `status: ok`. The model fitted in 48 GB at `-ngl 99`, so there is no "did not fit" row for this config.
* Nothing beyond `-p 512 -n 128 -ngl 99 -r 5` was passed; context length and batching stayed at the pinned build's llama-bench defaults.
