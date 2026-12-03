#!/usr/bin/env python3
"""Off-pod scorer for TB-33 quality runs (design §3.3, §3.4, §4.2, §7.3, §7.4, §7.6).

Runs on the box or in CI, never on a pod. For one quality run folder it:
  1. checks the pinned dataset files (SHA-256) and loads gold answers / tests;
  2. scores every item: GSM8K and MMLU-Pro by answer extraction, IFEval with Google's vendored checks,
     HumanEval+ / MBPP+ by executing the extracted code in a sandbox (bwrap or Docker, never bare);
  3. fills the score fields in quality/items-*.jsonl (generation fields are never changed);
  4. writes quality/scores.json and quality/sandbox.log, and refreshes the manifest's files[] hashes.
For a withheld model (files marked withheld in the manifest) the items and sandbox.log are read from and
written to the private copy (--private-run-dir); scores.json stays public and gets a private_verification record.

    eval_score.py --run-dir RUNS/2026-12-10/rtx-4090-qwen2.5-7b-instruct-q8-0-quality --cache ~/tpsbench-datasets \
        --nltk-data ~/nltk_data [--private-run-dir PRIVATE/runs/.../<run_id>] [--check]

--check re-scores into memory and exits 1 if any number differs from the committed scores.json (TB-34 CI gate).
Needs: pyarrow, nltk + punkt_tab, langdetect, absl-py, immutabledict (scorer side); numpy inside the sandbox.
"""
import argparse, ast, copy, hashlib, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import quality_scores as qs  # noqa: E402
import eval_datasets as ed  # noqa: E402
import make_manifest as mm  # noqa: E402

HARNESS = os.path.join(HERE, "sandbox", "harness.py")
SCORE_KEYS = ("extracted", "gold", "correct", "extract_failed", "passed", "base_passed", "tests_passed", "tests_total",
              "exec_status", "exec_stderr_tail", "instruction_strict", "instruction_loose", "prompt_loose")


# ---- code extraction ---------------------------------------------------------------------------
_FENCE_PY = re.compile(r"```[ \t]*(?:python|py|python3)[ \t]*\n(.*?)(?:```|\Z)", re.S | re.I)
_FENCE_ANY = re.compile(r"```[^\n`]*\n(.*?)(?:```|\Z)", re.S)


def extract_code(reply):
    """First ```python block; else the first fenced block; else the whole reply (design §3.3)."""
    if reply is None:
        return ""
    m = _FENCE_PY.search(reply) or _FENCE_ANY.search(reply)
    return m.group(1) if m else reply


def sanitize(code, prefix_imports=""):
    """Keep imports and top-level definitions/assignments, drop demo calls, prints, asserts and
    `if __name__ == "__main__"` blocks (an AST version of EvalPlus sanitize). If the code does not
    parse, the longest parseable prefix (by lines) is used; if nothing parses it is returned as is
    so the sandbox reports syntax_error."""
    lines = code.splitlines()
    tree = None
    for end in range(len(lines), 0, -1):
        try:
            tree = ast.parse("\n".join(lines[:end]))
            break
        except (SyntaxError, ValueError):
            continue
    if tree is None:
        return (prefix_imports + code) if code.strip() else ""
    keep = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign)
    body = [n for n in tree.body if isinstance(n, keep)]
    if not body:
        return ""
    return prefix_imports + ast.unparse(ast.Module(body=body, type_ignores=[])) + "\n"


def prompt_imports(prompt):
    try:
        tree = ast.parse(prompt)
    except SyntaxError:
        return ""
    imps = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    return (ast.unparse(ast.Module(body=imps, type_ignores=[])) + "\n") if imps else ""


def mbpp_entry_point(test_src):
    m = re.findall(r"assertion\((\w+)\(\*inp\)", test_src)
    return m[-1] if m else None


# ---- sandbox -----------------------------------------------------------------------------------
def sandbox_kind(requested):
    if requested != "auto":
        return requested
    if shutil.which("docker") and subprocess.run(["docker", "image", "inspect", "tpsbench-sandbox:1.0"],
                                                 capture_output=True).returncode == 0:
        return "docker"
    if shutil.which("bwrap"):
        return "bwrap"
    sys.exit("eval_score: no sandbox available (need Docker with tpsbench-sandbox:1.0, or bwrap); refusing to run generated code")


def sandbox_cmd(kind, cfg, python):
    """Return (argv, docker_container_name_or_None)."""
    if kind == "docker":
        name = "tpsbench-sb-" + secrets.token_hex(8)
        flags = list(cfg["sandbox"]["docker_flags"])
        if not any(flags[i] == "--ulimit" and str(flags[i + 1]).startswith("cpu=") for i in range(len(flags) - 1)):
            flags += ["--ulimit", f"cpu={cfg['sandbox']['rlimits']['cpu_seconds']}"]
        return (["docker", "run", "--rm", "-i", "--name", name, *flags, "tpsbench-sandbox:1.0"], name)
    rl = cfg["sandbox"]["rlimits"]
    tmp_bytes = int(cfg["sandbox"].get("tmpfs_size_bytes") or 64 * 1024 * 1024)
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PYTHONHASHSEED", str(cfg["scoring"]["pythonhashseed"]), "--setenv", "PATH", "/usr/bin:/bin",
           "--setenv", "HOME", "/tmp", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--ro-bind", HARNESS, "/sandbox/harness.py",
           "--size", str(tmp_bytes), "--tmpfs", "/tmp",
           "--proc", "/proc", "--dev", "/dev",
           "--remount-ro", "/",
           "--chdir", "/tmp", "--",
           "prlimit", f"--as={rl['as_bytes']}", f"--nofile={rl['nofile']}", f"--fsize={rl['fsize_bytes']}",
           f"--cpu={rl['cpu_seconds']}", f"--nproc={rl['nproc']}", "--", python, "-I", "/sandbox/harness.py"]
    return (cmd, None)


def _drain(stream, keep, buf):
    """Read a pipe to the end, keeping only the last `keep` bytes (floods cannot exhaust host memory)."""
    data = b""
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        data = (data + chunk)[-keep:]
    buf.append(data)


def _kill_sandbox(proc, container):
    if container:
        subprocess.run(["docker", "kill", container], capture_output=True)
        subprocess.run(["docker", "rm", "-f", container], capture_output=True)
    try:
        os.killpg(proc.pid, 9)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def run_sandboxed(cmd, payload, wall, tail_bytes, container=None):
    nonce = "TPSBENCH-RESULT-" + secrets.token_hex(16) + ":"
    payload = dict(payload, nonce=nonce)
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    out, err = [], []
    to = threading.Thread(target=_drain, args=(p.stdout, 1 << 16, out))
    te = threading.Thread(target=_drain, args=(p.stderr, tail_bytes, err))
    to.start(); te.start()
    try:
        p.stdin.write(json.dumps(payload).encode("utf-8"))
        p.stdin.close()
    except BrokenPipeError:
        pass
    timed_out = False
    try:
        p.wait(timeout=wall)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_sandbox(p, container)
        p.wait()
    to.join(); te.join()
    stderr_tail = err[0].decode("utf-8", "replace")[-tail_bytes:] if err else ""
    if timed_out:
        return {"exec_status": "timeout", "passed": False, "base_passed": False, "tests_passed": 0, "tests_total": 0}, stderr_tail
    text = out[0].decode("utf-8", "replace") if out else ""
    for line in reversed(text.splitlines()):
        if line.startswith(nonce):
            try:
                return json.loads(line[len(nonce):]), stderr_tail
            except ValueError:
                break
    return {"exec_status": "runtime_error", "passed": False, "base_passed": False, "tests_passed": 0, "tests_total": 0,
            "error": f"no result from sandbox (exit {p.returncode})"}, stderr_tail


# ---- IFEval ------------------------------------------------------------------------------------
def ifeval_checker(nltk_data):
    if nltk_data:
        os.environ["NLTK_DATA"] = nltk_data
    import nltk
    if nltk_data and nltk_data not in nltk.data.path:
        nltk.data.path.insert(0, nltk_data)
    import langdetect
    langdetect.DetectorFactory.seed = 0  # langdetect is random unless seeded
    from ifeval import instructions_registry as reg

    def follows(row, response, loose):
        if loose:
            r = response.split("\n")
            rf, rl, rb = "\n".join(r[1:]).strip(), "\n".join(r[:-1]).strip(), "\n".join(r[1:-1]).strip()
            variants = [response, response.replace("*", ""), rf, rl, rb, rf.replace("*", ""), rl.replace("*", ""), rb.replace("*", "")]
        else:
            variants = [response]
        res = []
        for idx, iid in enumerate(row["instruction_id_list"]):
            inst = reg.INSTRUCTION_DICT[iid](iid)
            kwargs = {k: v for k, v in (row["kwargs"][idx] or {}).items() if v is not None}
            inst.build_description(**kwargs)
            args = inst.get_instruction_args()
            if args and "prompt" in args:
                inst.build_description(prompt=row["prompt"])
            res.append(any(v.strip() and inst.check_following(v) for v in variants))
        return res
    return follows


# ---- scoring -----------------------------------------------------------------------------------
def _mark_sandbox_infra(rec):
    """A broken sandbox or a set-wide time cap is an infra error, not an ordinary wrong answer (QA S4)."""
    err = (rec.get("error") or "") + " " + (rec.get("exec_stderr_tail") or "")
    if rec.get("exec_status") == "timeout" and "set time limit reached" in err:
        rec = dict(rec, status="error", error_reason="sandbox_failed")
    elif rec.get("exec_status") == "runtime_error" and "no result from sandbox" in err:
        rec = dict(rec, status="error", error_reason="sandbox_failed")
    return rec


class Scorer:
    def __init__(self, cfg, cache, nltk_data, sandbox, python, log):
        self.cfg, self.cache, self.log = cfg, cache, log
        self.sandbox = sandbox
        cmd = sandbox_cmd(sandbox, cfg, python) if sandbox != "none" else (None, None)
        self.cmd, self.container_name = cmd
        self.gold, self._ifeval, self.nltk_data = {}, None, nltk_data
        self.numpy_seen = set()

    def suite_cfg(self, name):
        return next(s for s in self.cfg["suites"] if s["name"] == name)

    def rows(self, name):
        if name not in self.gold:
            self.gold[name] = ed.load_suite(self.cfg, self.cache, self.suite_cfg(name))
            if name == "humanevalplus":
                src = self.cfg["extra_sources"]["humaneval-base"]
                base = ed.read_rows(ed.local_path(self.cache, src))
                self.gold["humaneval-base"] = {r["task_id"]: r for r in base}
        return self.gold[name]

    def score_text(self, name, rec, row):
        out = rec.get("output") or ""
        if name == "gsm8k":
            gold = qs.gsm8k_gold(row["answer"])
            ext = qs.gsm8k_extract(out)
            return {"extracted": ext, "gold": gold, "correct": qs.gsm8k_correct(ext, gold), "extract_failed": ext is None}
        if name == "mmlu-pro":
            ext = qs.mmlu_pro_extract(out)
            return {"extracted": ext, "gold": row["answer"], "correct": ext is not None and ext == row["answer"],
                    "extract_failed": ext is None}
        if name == "ifeval":
            if self._ifeval is None:
                self._ifeval = ifeval_checker(self.nltk_data)
            strict = self._ifeval(row, out, False)
            loose = self._ifeval(row, out, True)
            return {"extracted": None, "gold": None, "correct": all(strict), "extract_failed": False,
                    "instruction_strict": strict, "instruction_loose": loose, "prompt_loose": all(loose)}
        raise ValueError(name)

    def score_code(self, name, rec, row, set_deadline):
        if name == "humanevalplus":
            entry, prefix = row["entry_point"], prompt_imports(row["prompt"])
            payload = {"suite": name, "entry_point": entry, "plus_test": row["test"],
                       "base_test": self.gold["humaneval-base"][row["task_id"]]["test"], "base_asserts": [], "test_imports": []}
        else:
            entry, prefix = mbpp_entry_point(row["test"]), ""
            payload = {"suite": name, "entry_point": entry, "plus_test": row["test"], "base_test": "",
                       "base_asserts": list(row["test_list"]), "test_imports": list(row["test_imports"] or [])}
        patch = self.cfg["scoring"].get("test_patches", {}).get(rec["item_id"])
        if patch:
            if patch["from"] not in payload["plus_test"]:
                raise SystemExit(f"eval_score: test patch for {rec['item_id']} no longer applies")
            payload["plus_test"] = payload["plus_test"].replace(patch["from"], patch["to"])
        code = sanitize(extract_code(rec.get("output")), prefix)
        payload["solution"] = code
        base = {"extracted": code, "gold": None, "passed": False, "base_passed": False, "tests_passed": 0, "tests_total": 0}
        if not code.strip():
            return dict(base, exec_status="no_code", exec_stderr_tail="")
        if time.time() >= set_deadline:
            return dict(base, exec_status="timeout", exec_stderr_tail="set time limit reached before this item ran")
        res, tail = run_sandboxed(self.cmd, payload, self.cfg["scoring"]["item_wall_seconds"],
                                 self.cfg["scoring"]["stderr_tail_bytes"], self.container_name)
        if res.get("numpy"):
            self.numpy_seen.add(res["numpy"])
        self.log.write(f"=== {rec['item_id']}: {res.get('exec_status')} passed={res.get('passed')} "
                       f"base={res.get('base_passed')} tests={res.get('tests_passed')}/{res.get('tests_total')}"
                       f"{' error=' + res['error'] if res.get('error') else ''}\n")
        if tail.strip():
            self.log.write(tail.rstrip("\n") + "\n")
        return dict(base, passed=bool(res.get("passed")), base_passed=bool(res.get("base_passed")),
                    tests_passed=int(res.get("tests_passed") or 0), tests_total=int(res.get("tests_total") or 0),
                    exec_status=res.get("exec_status", "runtime_error"), exec_stderr_tail=tail)

    def score_file(self, name, records):
        rows = self.rows(name)
        set_deadline = time.time() + self.cfg["scoring"]["set_wall_seconds"]
        out = []
        for rec in records:
            gen = {k: v for k, v in rec.items() if k not in SCORE_KEYS}
            if rec.get("status") != "ok":
                extra = {"passed": False, "base_passed": False, "exec_status": None} if name in qs.CODING else {"correct": False}
                out.append(dict(gen, **extra))
                continue
            if rec["item_id"] not in rows:
                extra = {"passed": False, "base_passed": False, "exec_status": None} if name in qs.CODING else {"correct": False}
                out.append(dict(gen, status="error", error_reason="unknown_item", **extra))
                continue
            row = rows[rec["item_id"]]
            if name in qs.CODING:
                scored = dict(gen, **self.score_code(name, rec, row, set_deadline))
                out.append(_mark_sandbox_infra(scored))
            else:
                out.append(dict(gen, **self.score_text(name, rec, row)))
        return out


def git_commit():
    try:
        c = subprocess.run(["git", "-C", PIPE, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", PIPE, "status", "--porcelain", "--", "tools"], capture_output=True, text=True).stdout.strip()
        return c or None, bool(dirty)
    except OSError:
        return None, True


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def comparable(scores):
    return {k: scores.get(k) for k in ("mode", "suites", "coding_pass_rate", "coding_ci", "coding_base_pass_rate",
                                       "text_mean", "summary_mean", "headline_status", "kld")}


def write_attestation(path, manifest, scores_path, items_root):
    """A QA-only sidecar: run hashes. normalise.py trusts this file, not scores.json verified_by."""
    files = {}
    qdir = os.path.join(items_root, "quality")
    if os.path.isdir(qdir):
        for name in sorted(os.listdir(qdir)):
            p = os.path.join(qdir, name)
            if os.path.isfile(p):
                files["quality/" + name] = mm.sha256_file(p)
    body = {"run_id": manifest["run_id"], "scores_sha256": mm.sha256_file(scores_path),
            "files": files, "date": time.strftime("%Y-%m-%d", time.gmtime())}
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(body, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"wrote attestation {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--private-run-dir", help="private copy of this run folder (withheld models)")
    ap.add_argument("--config", default=os.path.join(PIPE, "eval.config.json"))
    ap.add_argument("--cache", required=True, help="dataset cache (eval_datasets.py fetch)")
    ap.add_argument("--nltk-data", help="folder holding tokenizers/punkt_tab")
    ap.add_argument("--sandbox", default="auto", choices=["auto", "docker", "bwrap"])
    ap.add_argument("--sandbox-python", default="/usr/bin/python3", help="python inside the bwrap sandbox")
    ap.add_argument("--verified-by", default="dev", help="recorded in private_verification (cannot be 'qa')")
    ap.add_argument("--check", action="store_true", help="re-score in memory and compare with scores.json")
    ap.add_argument("--write-attestation", help="write a QA attestation JSON (hashes only; used by normalise --qa-attestation)")
    a = ap.parse_args()
    if (a.verified_by or "").strip().lower() == "qa":
        sys.exit("eval_score: --verified-by qa is reserved; QA sign-off is a separate attestation file "
                 "(--write-attestation), never a self-declared string in scores.json")

    cfg = json.load(open(a.config, encoding="utf-8"))
    mpath = os.path.join(a.run_dir, "manifest.json")
    manifest = json.load(open(mpath, encoding="utf-8"))
    if manifest.get("run_type") != "quality":
        sys.exit("eval_score: not a quality run")
    q = manifest["quality"]
    if q.get("eval_config_version") != cfg["eval_config_version"]:
        sys.exit(f"eval_score: run used eval_config_version {q.get('eval_config_version')}, config is {cfg['eval_config_version']}")
    withheld = any(f.get("withheld") for f in manifest["files"])
    if withheld and not a.private_run_dir:
        sys.exit("eval_score: this run has withheld files; pass --private-run-dir")
    items_root = a.private_run_dir if withheld else a.run_dir
    if not ed.fetch(cfg, a.cache):
        sys.exit("eval_score: dataset files do not match the pinned SHA-256")

    kind = sandbox_kind(a.sandbox)
    qdir = os.path.join(items_root, "quality")
    names = [s["name"] for s in cfg["suites"] if os.path.isfile(os.path.join(qdir, f"items-{s['name']}.jsonl"))]
    log_path = os.path.join(qdir, "sandbox.log")
    tmp_log = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
    scorer = Scorer(cfg, a.cache, a.nltk_data, kind, a.sandbox_python, tmp_log)
    scored = {}
    for name in names:
        recs = read_jsonl(os.path.join(qdir, f"items-{name}.jsonl"))
        tmp_log.write(f"##### {name} ({len(recs)} items, sandbox {kind})\n")
        scored[name] = scorer.score_file(name, recs)
    tmp_log.close()

    expected = qs.planned_item_ids(cfg, q["mode"], q.get("item_limit"), PIPE)
    for name in expected:
        if name not in scored:
            scored[name] = []  # missing suite: aggregate marks it incomplete
    kld_txt = os.path.join(a.run_dir, "quality", "kld.txt")
    kld = qs.parse_kld(open(kld_txt, encoding="utf-8", errors="replace").read(), q.get("kld_role", "compare")) \
        if os.path.isfile(kld_txt) and q.get("kld_role") in ("reference", "compare") else None
    body = qs.aggregate(scored, q["mode"], cfg["scoring"]["suite_infra_error_threshold"], kld, expected)

    spath = os.path.join(a.run_dir, "quality", "scores.json")
    if a.check:
        os.unlink(tmp_log.name)
        old = json.load(open(spath, encoding="utf-8"))
        if comparable(old) != comparable(body):
            print(json.dumps({"committed": comparable(old), "rescored": comparable(body)}, indent=1))
            sys.exit("eval_score --check: scores differ from the committed scores.json")
        print("eval_score --check: scores re-derive exactly")
        if a.write_attestation:
            write_attestation(a.write_attestation, manifest, os.path.join(a.run_dir, "quality", "scores.json"),
                              items_root)
        return

    for name, recs in scored.items():
        write_jsonl(os.path.join(qdir, f"items-{name}.jsonl"), recs)
    shutil.move(tmp_log.name, log_path)
    commit, dirty = git_commit()
    import platform
    versions = dict(cfg.get("scorer_versions", {}))
    versions["python_scorer"] = platform.python_version()
    if scorer.numpy_seen:
        versions["numpy_in_sandbox"] = ",".join(sorted(scorer.numpy_seen))
    patches = sorted((cfg.get("scoring") or {}).get("test_patches") or {})
    scorer_block = {"commit": commit, "dirty": dirty, "sandbox": kind,
                    "sandbox_image": cfg["sandbox"]["docker_image"] if kind == "docker" else
                    subprocess.run(["bwrap", "--version"], capture_output=True, text=True).stdout.strip(),
                    "versions": versions,
                    "test_patches": patches}
    scores = {"run_id": manifest["run_id"], "eval_config_version": cfg["eval_config_version"], **body, "scorer": scorer_block}
    if withheld:
        scores["private_verification"] = {
            "scorer_commit": commit, "sandbox": scorer_block["sandbox_image"],
            "files": {f"quality/{os.path.basename(p)}": mm.sha256_file(p)
                      for p in sorted(os.path.join(qdir, n) for n in os.listdir(qdir))},
            "date": time.strftime("%Y-%m-%d", time.gmtime()), "verified_by": a.verified_by}
    with open(spath, "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=2, ensure_ascii=False)
        f.write("\n")
    mm.refresh_quality_manifest(a.run_dir, a.private_run_dir if withheld else None, scores)
    print(f"scored {manifest['run_id']}: " + ", ".join(f"{n} {s['n_correct']}/{s['n_items']} ({s['status']})"
                                                     for n, s in body["suites"].items())
          + (f"; KLD {kld.get('kld_mean')}" if kld else ""))


if __name__ == "__main__":
    main()
