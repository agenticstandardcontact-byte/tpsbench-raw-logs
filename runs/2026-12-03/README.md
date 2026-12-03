# Runs on 2026-12-03

One session ran on this date. It used llama.cpp b12843 (`918fe468dbaae80bcdaf975c1b368023f2578ead`) and `llama-bench -p 512 -n 128 -ngl 99 -r 5 -o json`.

## `rtx-4090-*`

* Runpod **Secure Cloud**, pod `55avems2nz1tsm`, `NVIDIA GeForce RTX 4090` 24 GB, driver 595.112.07, CUDA 13.2, compute capability 8.9, power limit 450 W, 50 GB container disk, no volume.
* Panel: the eight live configs plus Qwen3.8-27B Q4_K_M, from `bench.config.next.json` (config_version 1.1-next), the same panel as the 2026-12-02 RTX 3090 session.
* All 9 configs finished with `status: ok`. Every model fitted in 24 GB at `-ngl 99`, so there are no "did not fit" rows.
* The llama.cpp build on this host took about 14 minutes (08:17 to 08:31 UTC), against about 4 minutes on the RTX 3090 host. This affects cost only, not the measurements.
* The prompt-speed (`pp512`) standard deviation is high on the 7–8B configs (about 1,900–2,800 t/s on 8,600–11,000 t/s). The per-repetition values are in each `llama-bench.json`, unedited.
* Planned in the same request but **not run**: RTX 4060 Ti 16 GB and RTX 3060 12 GB. Neither card is offered by Runpod in Secure or Community Cloud (not in the GPU catalog on 2026-12-03), so there are no folders for them. No other card was substituted.
