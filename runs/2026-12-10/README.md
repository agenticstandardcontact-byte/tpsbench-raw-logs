# Runs on 2026-12-10

Two sessions ran on this date, one on an RTX 4090 and one on an RTX 3090. Both used llama.cpp b12843 (`918fe468dbaae80bcdaf975c1b368023f2578ead`) and `llama-bench -p 512 -n 128 -ngl 99 -r 5 -o json`.

## `rtx-4090-*`

* Runpod **Secure Cloud**, `NVIDIA GeForce RTX 4090` 24 GB, driver 595.112.07, CUDA 13.2, compute capability 8.9, power limit 450 W.
* Pod identifier not recorded for this session: the launch did not write it down, so the run manifests are the only host record (fixed for later runs in [tpsbench#144](https://github.com/agenticstandardcontact-byte/tpsbench/issues/144)).
* Panel: Gemma 4 12B IT at Q4_K_M and Q8_0, from `bench.config.next.json` (config_version 1.1-next), two of the eleven configs in that next panel.
* Both configs finished with `status: ok`. Both fitted in 24 GB at `-ngl 99`, so there are no "did not fit" rows.

## `rtx-3090-*`

* Runpod **Secure Cloud**, pod `nchjgkss3fu0iz`, `NVIDIA GeForce RTX 3090` 24 GB, driver 595.112.13, CUDA 13.2, compute capability 8.6, power limit 350 W.
* The driver is one patch release ahead of the 595.112.07 on the other nine RTX 3090 runs in this repository. CUDA is the same 13.2, and the difference is recorded here rather than smoothed over.
* Panel: the same two configs as the RTX 4090 session, same build, same settings.
* Both configs finished with `status: ok`. Both fitted in 24 GB at `-ngl 99`.
* Secure 3090 capacity was unavailable earlier the same day; this half was rented once supply returned, which is why the same date carries two sessions.
