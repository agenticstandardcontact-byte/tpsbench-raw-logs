"""Check that the manifest schema accepts every failure_reason value that
tpsbench makes into a run manifest (the 7 original values, the 4
cuda_health values added for tpsbench#163 / raw-logs#18 and the 3
eval/quality values added for raw-logs#29), and rejects an
unknown one.

    python3 scripts/test_failure_reasons.py
"""
import copy
import json
import os
import sys

try:
    import jsonschema
except ImportError:
    sys.exit("pip install jsonschema")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = json.load(open(os.path.join(ROOT, "schema", "run-manifest.schema.json"), encoding="utf-8"))
validator = jsonschema.Draft202012Validator(SCHEMA)

REASONS = [
    "out_of_memory",
    "model_load_failed",
    "benchmark_failed",
    "timeout",
    "other",
    "download_failed",
    "checksum_mismatch",
    "cuda_not_initialised",
    "driver_below_floor",
    "llama_bench_json_malformed",
    "llama_bench_json_empty",
    "eval_timeout",
    "server_failed",
    "generation_failed",
]

BASE = {
    "schema_version": "1.0",
    "run_id": "failure-reason-test",
    "run_kind": "fixture",
    "status": "error",
    "failure_reason": "other",
    "exit_code": 1,
    "timestamp_utc": "2026-01-01T00:00:00Z",
    "provider": "synthetic",
    "gpu": {"name": "none", "vram_mib": 0, "driver_version": "none", "backend": "CPU"},
    "cpu": {"model": "fixture", "threads": 1},
    "os": {"pretty_name": "fixture", "kernel": "fixture"},
    "llama_cpp": {"commit": "0" * 40, "build_flags": []},
    "model": {
        "slug": "fixture",
        "hf_repo": "fixture/fixture",
        "filename": "fixture.gguf",
        "quant": "Q4_K_M",
        "size_bytes": 1,
        "sha256": "0" * 64,
    },
    "settings": {"n_prompt": 512, "n_gen": 128, "n_gpu_layers": 99, "repetitions": 3},
    "command": "synthetic fixture, no command was run",
    "files": [
        {"name": "README.md", "sha256": "0" * 64, "bytes": 1, "role": "other"}
    ],
}

# The schema must also already allow the four cuda_health values on a 1.1
# quality run (same failure_reason property).
BASE_QUALITY = {
    "schema_version": "1.1",
    "run_id": "failure-reason-test",
    "run_kind": "fixture",
    "run_type": "quality",
    "status": "error",
    "failure_reason": "other",
    "exit_code": 1,
    "timestamp_utc": "2026-01-01T00:00:00Z",
    "provider": "synthetic",
    "gpu": {"name": "none", "vram_mib": 0, "driver_version": "none", "backend": "CPU"},
    "cpu": {"model": "fixture", "threads": 1},
    "os": {"pretty_name": "fixture", "kernel": "fixture"},
    "llama_cpp": {"commit": "0" * 40, "build_flags": []},
    "model": {
        "slug": "fixture",
        "hf_repo": "fixture/fixture",
        "filename": "fixture.gguf",
        "quant": "Q4_K_M",
        "size_bytes": 1,
        "sha256": "0" * 64,
    },
    "settings": {"n_ctx": 512, "n_gpu_layers": 0, "n_parallel": 1},
    "command": "synthetic fixture, no command was run",
    "quality": {
        "status": "fixture",
        "mode": "fixture",
        "eval_config_version": "fixture",
        "eval_config_sha256": "0" * 64,
        "prompt_pack_sha256": "0" * 64,
        "suites": [],
    },
    "files": [
        {"name": "README.md", "sha256": "0" * 64, "bytes": 1, "role": "other"}
    ],
}


def errors(manifest):
    return [e.message for e in validator.iter_errors(manifest)]


def main():
    failed = 0
    for reason in REASONS:
        for label, base in (("1.0 speed", BASE), ("1.1 quality", BASE_QUALITY)):
            m = copy.deepcopy(base)
            m["failure_reason"] = reason
            errs = errors(m)
            if errs:
                failed += 1
                print(f"FAIL {label} {reason}: {errs[0]}")
    m = copy.deepcopy(BASE)
    m["failure_reason"] = "not_a_real_reason"
    if not errors(m):
        failed += 1
        print("FAIL unknown failure_reason was accepted")
    m = copy.deepcopy(BASE)
    del m["failure_reason"]
    if not errors(m):
        failed += 1
        print("FAIL error run without failure_reason was accepted")
    print(f"failure_reason check: {len(REASONS)} values x 2 schemas, unknown rejected: {'FAILED' if failed else 'OK'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
