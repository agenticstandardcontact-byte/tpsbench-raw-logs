# Runs on 2026-12-02

Two TB-13 sessions ran on this date. Both used llama.cpp b12843 (`918fe468dbaae80bcdaf975c1b368023f2578ead`) and `llama-bench -p 512 -n 128 -ngl 99 -r 5 -o json`.

## `rtx-a5000-*`: attempt 3, harness bug, not speed results

* Runpod **Secure Cloud**, pod `bvsz51x0810oqy`, `NVIDIA RTX A5000` 24 GB, data centre CA-MTL-1, 40 GB container disk.
* The five `rtx-a5000-*` folders are kept unedited with `status: error` and `failure_reason: model_load_failed`. A harness bug, since fixed, passed llama-bench a log line as the model path. They describe the harness, not the card.
* **Qwen2.5 14B Instruct Q8_0 has no folder.** Because of the same bug, the downloaded models were not deleted. The 40 GB disk filled during this config's download, so its run folder could not be written, and an empty folder cannot be stored in git. The download failed with curl error 23 (failure writing output).
* **Mistral 7B Instruct v0.3 Q4_K_M and Q8_0 did not run.** The harness stopped after the disk filled.

## `rtx-3090-*`: attempt 4

* Runpod **Secure Cloud**, pod `l0350ipcufcdhz`, `NVIDIA GeForce RTX 3090` 24 GB, data centre EU-CZ-1, 50 GB container disk.
* Panel: the eight live configs plus Qwen3.8-27B Q4_K_M, from `bench.config.next.json` (config_version 1.1-next).
