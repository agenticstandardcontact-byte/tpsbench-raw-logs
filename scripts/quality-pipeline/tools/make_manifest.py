#!/usr/bin/env python3
"""Build manifest.json for one TPS Bench run folder.

Called by run_bench.sh after llama-bench has finished (successfully or not),
or after a download / checksum failure when llama-bench was not started.
Quality runs (TB-33, --run-type quality) get schema 1.1: run_type "quality", a quality block and
files from the quality/ sub-folder; files of withheld models live in a private copy and are listed
with withheld: true (hash and size only). eval_score.py calls refresh_quality_manifest() after scoring.
Hardware is detected here, directly from the machine, rather than typed in.
Standard library only.
"""
import argparse, hashlib, json, os, platform, re, subprocess, sys
from datetime import datetime, timezone

ROLES = {
    "llama-bench.json": "benchmark-output",
    "llama-bench.stderr.txt": "benchmark-stderr",
    "system-info.txt": "system-info",
    "gpu-state-before.csv": "gpu-state",
    "gpu-state-after.csv": "gpu-state",
}
QUALITY_ROLES = {"scores.json": "eval-scores", "kld.txt": "kld-output", "server.log": "eval-server-log",
                 "sandbox.log": "eval-sandbox-log"}
WITHHELD_REASON = "per-item outputs withheld pending CEO licence sign-off (design §7.6)"


def file_role(rel):
    base = os.path.basename(rel)
    if rel.startswith("quality/"):
        if base.startswith("items-") and base.endswith(".jsonl"):
            return "eval-items"
        return QUALITY_ROLES.get(base, "other")
    return ROLES.get(base, "other")


def list_files(run_dir, private_dir=None):
    """files[] for a run folder: top-level files plus quality/*; private files are listed as withheld."""
    files = []
    for name in sorted(os.listdir(run_dir)):
        p = os.path.join(run_dir, name)
        if name == "manifest.json" or not os.path.isfile(p):
            continue
        files.append({"name": name, "role": file_role(name), "sha256": sha256_file(p), "bytes": os.path.getsize(p)})
    for root, withheld in ((run_dir, False), (private_dir, True)):
        q = os.path.join(root, "quality") if root else None
        if not q or not os.path.isdir(q):
            continue
        for name in sorted(os.listdir(q)):
            p = os.path.join(q, name)
            if not os.path.isfile(p):
                continue
            rel = "quality/" + name
            e = {"name": rel, "role": file_role(rel), "sha256": sha256_file(p), "bytes": os.path.getsize(p)}
            if withheld:
                if any(f["name"] == rel for f in files):
                    sys.exit(f"make_manifest: {rel} exists in both the public and the private folder")
                e.update(withheld=True, withheld_reason=WITHHELD_REASON)
            files.append(e)
    files.sort(key=lambda f: f["name"])
    return files


def quality_status(gen_suites, kld_status, failure=None):
    """(quality.status, quality.failure_reason, top-level failure_reason or None)."""
    if failure:
        top = failure if failure in ("server_failed", "eval_timeout", "generation_failed") else None
        return "error", failure, top
    errs = [s for s in gen_suites if s.get("status") != "ok"]
    if gen_suites and len(errs) == len(gen_suites):
        r = errs[0].get("failure_reason") or "other"
        r = r if r in ("eval_timeout", "server_failed", "generation_failed") else "other"
        return "error", r, r if r in ("server_failed", "eval_timeout", "generation_failed") else None
    if errs:
        r = errs[0].get("failure_reason") or "other"
        return "partial", r if r in ("eval_timeout", "server_failed") else "other", None
    if kld_status == "error":
        return "partial", "kld_failed", None
    return "ok", None, None


def refresh_quality_manifest(run_dir, private_dir, scores):
    """After off-pod scoring: re-hash files[], copy suite statuses and the scorer block in."""
    mpath = os.path.join(run_dir, "manifest.json")
    m = json.load(open(mpath, encoding="utf-8"))
    m["files"] = list_files(run_dir, private_dir)
    q = m["quality"]
    by = {s["name"]: s for s in q.get("suites", [])}
    for name, sc in scores["suites"].items():
        if name in by:
            by[name]["status"] = sc["status"]
            if sc.get("failure_reason"):
                by[name]["failure_reason"] = sc["failure_reason"]
            else:
                by[name].pop("failure_reason", None)
    q["scorer"] = {k: scores["scorer"][k] for k in ("commit", "sandbox", "sandbox_image", "versions")}
    if m.get("failure_reason") not in ("download_failed", "checksum_mismatch", "server_failed"):
        kst = (scores.get("kld") or {}).get("status")
        st, fr, top = quality_status(list(by.values()), kst)
        q["status"] = st
        if fr:
            q["failure_reason"] = fr
        else:
            q.pop("failure_reason", None)
        m["status"] = "error" if st == "error" else "ok"
        if top:
            m["failure_reason"] = top
        elif m["status"] == "ok":
            m.pop("failure_reason", None)
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)
        f.write("\n")


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def gpu_slug(name):
    s = re.sub(r"\bnvidia\b|\bgeforce\b|\bgraphics\b|\bgpu\b", "", name, flags=re.I)
    s = re.sub(r"\b(\d+)\s*gb\b", "", s, flags=re.I)
    return slugify(s) or "unknown-gpu"


def detect_gpu(backend):
    if backend != "CUDA":
        return {"name": "none", "slug": "cpu", "vram_mib": 0, "driver_version": "n/a",
                "cuda_version": None, "compute_capability": None, "count_on_host": 0,
                "power_limit_w": None, "backend": backend}
    q = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version,compute_cap,power.limit",
             "--format=csv,noheader,nounits", "-i", "0"])
    if not q:
        sys.exit("make_manifest: nvidia-smi returned nothing; cannot describe the GPU")
    name, mem, drv, cc, pl = [x.strip() for x in q.split(",")]
    count = len([l for l in run(["nvidia-smi", "-L"]).splitlines() if l.startswith("GPU ")])
    cuda = None
    m = re.search(r"CUDA Version:\s*([\d.]+)", run(["nvidia-smi"]))
    if m:
        cuda = m.group(1)
    try:
        power = float(pl)
    except ValueError:
        power = None
    return {"name": name, "slug": gpu_slug(name), "vram_mib": int(float(mem)), "driver_version": drv,
            "cuda_version": cuda, "compute_capability": cc or None, "count_on_host": count,
            "power_limit_w": power, "backend": "CUDA"}


def detect_cpu():
    model = ""
    try:
        for line in open("/proc/cpuinfo"):
            if line.lower().startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    ram = None
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal:"):
                ram = int(line.split()[1]) // 1024
                break
    except OSError:
        pass
    return {"model": model or platform.processor() or "unknown", "threads": os.cpu_count() or 1, "ram_mib": ram}


def detect_os():
    pretty = platform.system()
    try:
        for line in open("/etc/os-release"):
            if line.startswith("PRETTY_NAME="):
                pretty = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return {"pretty_name": pretty, "kernel": platform.release(),
            "container": os.environ.get("TPSBENCH_CONTAINER") or None}


def build_quality(manifest, a, cfg):
    """Turn a speed-shaped manifest into a schema 1.1 quality manifest (design §7.2)."""
    if not a.eval_config or not a.quality_mode:
        sys.exit("make_manifest: quality runs need --eval-config and --quality-mode")
    ecfg = json.load(open(a.eval_config, encoding="utf-8"))
    gen = json.load(open(a.gen_meta, encoding="utf-8")) if a.gen_meta and os.path.isfile(a.gen_meta) else None
    srv = ecfg["server"]
    manifest["schema_version"] = "1.1"
    manifest["run_type"] = "quality"
    manifest["settings"] = {"n_ctx": ecfg["sampling"]["ctx"], "n_gpu_layers": int(srv["args"][srv["args"].index("-ngl") + 1]),
                            "n_parallel": ecfg["sampling"]["n_parallel"], "extra_args": list(srv["args"])}
    by_name = {s["name"]: s for s in ecfg["suites"]}
    suites = []
    for gs in (gen or {}).get("suites", []):
        sc = by_name[gs["name"]]
        e = {"name": gs["name"], "dataset": sc["source"]["dataset"], "revision": sc["source"]["revision"],
             "data_sha256": sc["source"]["data_sha256"], "subset_sha256": sc["subset_sha256"], "n_items": gs["n_items"],
             "status": gs["status"], "duration_seconds": gs["duration_seconds"], "gen_tokens": gs["gen_tokens"]}
        if gs.get("failure_reason"):
            e["failure_reason"] = gs["failure_reason"]
        suites.append(e)
    failure = a.failure_reason if a.failure_reason in ("server_failed", "eval_timeout", "generation_failed") else None
    if a.failure_reason and not failure:
        failure = "other"  # download_failed / checksum_mismatch: top-level reason says why
    st, fr, top = quality_status(suites, a.kld_status, failure)
    corpus = ecfg["kld"]["corpus"]
    q = {"status": st, "mode": a.quality_mode, "eval_config_version": ecfg["eval_config_version"],
         "eval_config_sha256": sha256_file(a.eval_config), "prompt_pack_sha256": ecfg["prompt_pack"]["sha256"],
         "server_command": a.command, "perplexity_command": a.perplexity_command or None,
         "chat_template_sha256": (gen or {}).get("chat_template_sha256"),
         "sampling": dict(ecfg["sampling"]), "reference_run_id": a.reference_run_id or None,
         "kld_role": a.kld_role, "kld_status": a.kld_status, "kld_base_sha256": a.kld_base_sha256 or None,
         "kld_corpus": {"url": corpus["url"], "sha256": corpus["sha256"], "member_sha256": corpus["member_sha256"],
                        "chunks": a.kld_chunks or ecfg["modes"][a.quality_mode]["kld_chunks"], "ctx": ecfg["kld"]["ctx"]},
         "suites": suites, "scorer": None}
    if (gen or {}).get("limit"):
        q["item_limit"] = gen["limit"]
    if fr:
        q["failure_reason"] = fr
    manifest["quality"] = q
    if top and not manifest.get("failure_reason"):
        manifest["failure_reason"] = top
    if st == "error" or a.failure_reason:
        manifest["status"] = "error"
        if manifest.get("exit_code", 0) == 0:
            manifest["exit_code"] = 1
        manifest.setdefault("failure_reason", "other")
    else:
        manifest["status"] = "ok"
        manifest["exit_code"] = 0
        manifest.pop("failure_reason", None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir")
    ap.add_argument("--print-run-id", action="store_true", help="print the run id for this GPU/model and exit")
    ap.add_argument("--config", required=True)
    ap.add_argument("--model-slug")
    ap.add_argument("--quant")
    ap.add_argument("--local-model", help="path to a local GGUF (smoke tests only)")
    ap.add_argument("--kind", default="benchmark", choices=["benchmark", "smoke-test", "fixture"])
    ap.add_argument("--provider", default="other")
    ap.add_argument("--backend", default="CUDA", choices=["CUDA", "CPU"])
    ap.add_argument("--exit-code", type=int, default=0)
    ap.add_argument("--duration", type=float, default=0)
    ap.add_argument("--command", default="")
    ap.add_argument("--timestamp")
    ap.add_argument("--build-flags", default="")
    ap.add_argument("--compiler", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument("--failure-reason", default=None,
                    choices=["out_of_memory", "model_load_failed", "benchmark_failed",
                             "timeout", "other", "download_failed", "checksum_mismatch",
                             "eval_timeout", "server_failed"],
                    help="set status to error with this reason (e.g. download or checksum failures)")
    # quality runs (TB-33)
    ap.add_argument("--run-type", default="speed", choices=["speed", "quality"])
    ap.add_argument("--quality-mode", choices=["full", "canary"])
    ap.add_argument("--eval-config")
    ap.add_argument("--gen-meta", help="eval_generate.py summary JSON (absent if generation never started)")
    ap.add_argument("--perplexity-command", default="")
    ap.add_argument("--kld-role", default="none", choices=["reference", "compare", "none"])
    ap.add_argument("--kld-status", default="skipped", choices=["ok", "error", "skipped"])
    ap.add_argument("--kld-chunks", type=int)
    ap.add_argument("--kld-base-sha256")
    ap.add_argument("--reference-run-id")
    ap.add_argument("--private-dir", help="private copy of this run folder (withheld per-item files)")
    a = ap.parse_args()

    cfg = json.load(open(a.config))
    s = cfg["settings"]
    if a.local_model:
        size = os.path.getsize(a.local_model)
        model = {"slug": slugify(os.path.basename(a.local_model).rsplit(".", 1)[0]),
                 "hf_repo": "local", "hf_revision": None, "filename": os.path.basename(a.local_model),
                 "quant": a.quant or "unknown", "size_bytes": size, "sha256": sha256_file(a.local_model)}
        if a.kind == "benchmark":
            sys.exit("make_manifest: --local-model is only allowed for smoke-test or fixture runs")
    else:
        found = [m for m in cfg["models"] if m["slug"] == a.model_slug and m["quant"] == a.quant]
        if len(found) != 1:
            sys.exit(f"make_manifest: no unique model {a.model_slug}/{a.quant} in config")
        model = {k: found[0][k] for k in ("slug", "display_name", "hf_repo", "hf_revision", "filename", "quant", "size_bytes", "sha256")}

    gpu = detect_gpu(a.backend)
    base_id = f"{gpu['slug']}-{model['slug']}-{slugify(model['quant'])}"
    if a.run_type == "quality":
        base_id += "-quality"
    if a.print_run_id:
        print(base_id)
        return
    if not a.run_dir or not a.command:
        sys.exit("make_manifest: --run-dir and --command are required")
    folder = os.path.basename(os.path.normpath(a.run_dir))
    if folder != base_id and not re.fullmatch(re.escape(base_id) + r"-[1-9][0-9]*", folder):
        sys.exit(f"make_manifest: run folder is '{folder}' but run_id would be '{base_id}' (optional -N suffix allowed)")
    run_id = folder

    if a.run_type == "quality":
        files = list_files(a.run_dir, a.private_dir)
    else:
        files = []
        for name in sorted(os.listdir(a.run_dir)):
            if name == "manifest.json":
                continue
            p = os.path.join(a.run_dir, name)
            files.append({"name": name, "role": ROLES.get(name, "other"),
                          "sha256": sha256_file(p), "bytes": os.path.getsize(p)})

    stderr_txt = ""
    try:
        stderr_txt = open(os.path.join(a.run_dir, "llama-bench.stderr.txt"), errors="replace").read()
    except OSError:
        pass

    manifest = {
        "schema_version": "1.0",
        "run_id": run_id,
        "run_kind": a.kind,
        "status": "ok" if a.exit_code == 0 else "error",
        "exit_code": a.exit_code,
        "timestamp_utc": a.timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": round(a.duration, 3),
        "provider": a.provider,
        "gpu": gpu,
        "cpu": detect_cpu(),
        "os": detect_os(),
        "llama_cpp": {"repo": cfg["llama_cpp"]["repo"], "commit": cfg["llama_cpp"]["commit"],
                      "tag": cfg["llama_cpp"].get("tag"),
                      "build_flags": a.build_flags.split() if a.build_flags else [],
                      "compiler": a.compiler or None},
        "model": model,
        "settings": {"n_prompt": s["n_prompt"], "n_gen": s["n_gen"], "n_gpu_layers": s["n_gpu_layers"],
                     "repetitions": s["repetitions"], "extra_args": []},
        "command": a.command,
        "files": files,
    }
    if a.notes:
        manifest["notes"] = a.notes
    if a.failure_reason:
        manifest["status"] = "error"
        manifest["failure_reason"] = a.failure_reason
        if manifest["exit_code"] == 0:
            manifest["exit_code"] = 1
    elif a.exit_code != 0:
        if a.exit_code == 124:
            manifest["failure_reason"] = "timeout"
        elif re.search(r"out of memory|failed to allocate|cudaMalloc failed|unable to allocate", stderr_txt, re.I):
            manifest["failure_reason"] = "out_of_memory"
        elif re.search(r"failed to load model|unable to load model", stderr_txt, re.I):
            manifest["failure_reason"] = "model_load_failed"
        else:
            manifest["failure_reason"] = "benchmark_failed"

    if a.run_type == "quality":
        build_quality(manifest, a, cfg)

    with open(os.path.join(a.run_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"wrote {os.path.join(a.run_dir, 'manifest.json')} ({manifest['status']})")


if __name__ == "__main__":
    main()
