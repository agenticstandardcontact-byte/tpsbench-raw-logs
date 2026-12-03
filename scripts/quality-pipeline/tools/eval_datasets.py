#!/usr/bin/env python3
"""Fetch the pinned quality-eval datasets, build the fixed subsets and the prompt pack (TB-33).

Runs on the box or in CI, never on a pod (it needs pyarrow to read parquet).

    python3 pipeline/tools/eval_datasets.py fetch   --cache DIR     # download + SHA-256 check
    python3 pipeline/tools/eval_datasets.py build   --cache DIR     # subsets/*.json + prompts-v1.jsonl, hashes into eval.config.json
    python3 pipeline/tools/eval_datasets.py check   --cache DIR     # rebuild in memory, fail if anything differs

Subset rule (design §3.1): sort item ids by sha256("tpsbench-quality-v1:" + id), take the first N
(MMLU-Pro: first 10 per category). The generation order is the subset file order, so the canary's
"first 20 items" are the first 20 ids in the subset file.

The prompt pack (evals/prompts-v1.jsonl) is what the pod reads: one rendered user message per item,
stdlib-readable, SHA-256 pinned in eval.config.json. Gold answers and tests are NOT in the pack; the
off-pod scorer reads them from the pinned dataset files.
"""
import argparse, hashlib, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
CONFIG = os.path.join(PIPE, "eval.config.json")
SALT = "tpsbench-quality-v1:"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def canonical_json_bytes(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def all_sources(cfg):
    """Every pinned data file: the suites plus the extra base-test sources."""
    out = []
    for s in cfg["suites"]:
        out.append((s["name"], s["source"]))
    for name, src in cfg.get("extra_sources", {}).items():
        out.append((name, src))
    return out


def local_path(cache, src):
    return os.path.join(cache, src["dataset"].replace("/", "__"), src["revision"], src["data_file"])


def fetch(cfg, cache, base_url="https://huggingface.co"):
    ok = True
    for name, src in all_sources(cfg):
        p = local_path(cache, src)
        if not os.path.isfile(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            url = f"{base_url}/datasets/{src['dataset']}/resolve/{src['revision']}/{src['data_file']}"
            print(f"downloading {name}: {url}")
            urllib.request.urlretrieve(url, p + ".part")
            os.replace(p + ".part", p)
        got = sha256_file(p)
        if src.get("data_sha256") and got != src["data_sha256"]:
            print(f"SHA-256 MISMATCH {name}: expected {src['data_sha256']} got {got}", file=sys.stderr)
            ok = False
        else:
            print(f"ok {name} {got}")
    return ok


def read_rows(path):
    if path.endswith(".jsonl"):
        with open(path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    import pyarrow.parquet as pq  # box / CI only
    return pq.read_table(path).to_pylist()


def item_id(suite, row, index):
    if suite == "humanevalplus":
        return row["task_id"]
    if suite == "mbppplus":
        return f"Mbpp/{row['task_id']}"
    if suite == "gsm8k":
        return f"test-{index:04d}"
    if suite == "mmlu-pro":
        return str(row["question_id"])
    if suite == "ifeval":
        return str(row["key"])
    raise ValueError(suite)


def load_suite(cfg, cache, suite_cfg):
    """Return {item_id: row} for a suite (all rows of the pinned data file)."""
    rows = read_rows(local_path(cache, suite_cfg["source"]))
    return {item_id(suite_cfg["name"], r, i): r for i, r in enumerate(rows)}


def hash_key(i):
    return hashlib.sha256((SALT + i).encode("utf-8")).hexdigest()


def select(suite_cfg, rows):
    n = suite_cfg["n_items"]
    if suite_cfg.get("per_category"):
        per = suite_cfg["per_category"]
        cats = sorted({r["category"] for r in rows.values()})
        ids = []
        for c in cats:
            ids += sorted((i for i, r in rows.items() if r["category"] == c), key=hash_key)[:per]
        ids.sort(key=hash_key)
    else:
        ids = sorted(rows, key=hash_key)[:n]
    if len(ids) != n:
        raise ValueError(f"{suite_cfg['name']}: selected {len(ids)} items, expected {n}")
    return ids


LETTERS = "ABCDEFGHIJ"


def render(suite_cfg, row):
    t = suite_cfg["prompt_template"]
    name = suite_cfg["name"]
    if name == "humanevalplus":
        return t.replace("{prompt}", row["prompt"])
    if name == "mbppplus":
        return t.replace("{text}", row["prompt"]).replace("{first_test}", row["test_list"][0])
    if name == "gsm8k":
        return t.replace("{question}", row["question"])
    if name == "mmlu-pro":
        opts = "\n".join(f"{LETTERS[k]}. {o}" for k, o in enumerate(row["options"]))
        return t.replace("{category}", row["category"]).replace("{question}", row["question"]).replace("{options}", opts)
    if name == "ifeval":
        return t.replace("{prompt}", row["prompt"])
    raise ValueError(name)


def build(cfg, cache):
    """Return (subset files {path: bytes}, prompt pack bytes, updated cfg)."""
    files, pack_lines = {}, []
    for s in cfg["suites"]:
        rows = load_suite(cfg, cache, s)
        ids = select(s, rows)
        sub = {"suite": s["name"], "rule": f"sha256('{SALT}' + item_id), first N"
               + (f" per category ({s['per_category']} each)" if s.get("per_category") else ""),
               "n_items": len(ids), "item_ids": ids}
        b = canonical_json_bytes(sub)
        files[os.path.join(PIPE, s["subset_file"])] = b
        s["subset_sha256"] = hashlib.sha256(b).hexdigest()
        for i in ids:
            content = render(s, rows[i])
            pack_lines.append(json.dumps({"suite": s["name"], "item_id": i,
                                          "messages": [{"role": "user", "content": content}],
                                          "prompt_sha256": sha256_text(content)}, ensure_ascii=False))
    pack = ("\n".join(pack_lines) + "\n").encode("utf-8")
    cfg["prompt_pack"]["sha256"] = hashlib.sha256(pack).hexdigest()
    cfg["prompt_pack"]["n_items"] = len(pack_lines)
    return files, pack, cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "build", "check"])
    ap.add_argument("--cache", required=True)
    ap.add_argument("--config", default=CONFIG)
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    if not fetch(cfg, a.cache):
        sys.exit(1)
    if a.cmd == "fetch":
        return
    files, pack, new_cfg = build(json.loads(json.dumps(cfg)), a.cache)
    pack_path = os.path.join(PIPE, new_cfg["prompt_pack"]["file"])
    if a.cmd == "check":
        bad = []
        for p, b in list(files.items()) + [(pack_path, pack)]:
            if not os.path.isfile(p) or open(p, "rb").read() != b:
                bad.append(os.path.relpath(p, PIPE))
        if new_cfg != cfg:
            bad.append("eval.config.json hashes")
        if bad:
            sys.exit("differs from a fresh build: " + ", ".join(bad))
        print("subsets, prompt pack and config hashes match a fresh build")
        return
    for p, b in files.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b)
    open(pack_path, "wb").write(pack)
    with open(a.config, "w", encoding="utf-8") as f:
        json.dump(new_cfg, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {len(files)} subset files, {new_cfg['prompt_pack']['n_items']} prompts, updated {a.config}")


if __name__ == "__main__":
    main()
