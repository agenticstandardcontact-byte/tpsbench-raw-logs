"""Tests for scripts/validate.py: schema 1.0 and 1.1, withheld files, Llama per-item rejection."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATE = ROOT / "scripts" / "validate.py"
EVAL_CONFIG = ROOT / "scripts" / "quality-pipeline" / "eval.config.json"
COMMIT = "918fe468dbaae80bcdaf975c1b368023f2578ead"
EVAL_SHA = hashlib.sha256(EVAL_CONFIG.read_bytes()).hexdigest() if EVAL_CONFIG.is_file() else "a" * 64


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)
    return sha(data), len(data)


def base_manifest(run_id, **extra):
    m = {
        "schema_version": "1.0",
        "run_id": run_id,
        "run_kind": "fixture",
        "status": "ok",
        "timestamp_utc": "2000-01-01T00:00:00Z",
        "provider": "local",
        "gpu": {"name": "none", "slug": "cpu", "vram_mib": 0, "driver_version": "n/a", "backend": "CPU"},
        "cpu": {"model": "test", "threads": 1},
        "os": {"pretty_name": "test", "kernel": "test"},
        "llama_cpp": {"commit": COMMIT, "build_flags": []},
        "model": {
            "slug": "fixture-model", "hf_repo": "local", "filename": "x.gguf", "quant": "Q4_K_M",
            "size_bytes": 1, "sha256": "b" * 64,
        },
        "settings": {"n_prompt": 512, "n_gen": 128, "n_gpu_layers": 99, "repetitions": 5},
        "command": "llama-bench -m x.gguf",
        "files": [],
    }
    m.update(extra)
    return m


def quality_block():
    return {
        "status": "ok",
        "mode": "full",
        "eval_config_version": "1.0",
        "eval_config_sha256": EVAL_SHA,
        "server_command": "llama-server -m x.gguf",
        "sampling": {"temperature": 0, "top_k": 1, "seed": 1234},
        "kld_role": "none",
        "kld_status": "skipped",
        "suites": [
            {"name": "gsm8k", "n_items": 1, "status": "ok"},
            {"name": "humanevalplus", "n_items": 1, "status": "ok"},
        ],
    }


def write_speed(dirpath, run_id="cpu-fixture-model-q4-k-m"):
    d = Path(dirpath) / run_id
    d.mkdir(parents=True)
    h, n = write(d / "system-info.txt", "info\n")
    m = base_manifest(run_id, files=[{"name": "system-info.txt", "role": "system-info", "sha256": h, "bytes": n}])
    (d / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    return d


def write_quality(dirpath, run_id, slug="fixture-model", withheld_items=False, include_items=True, mark_withheld=None):
    """mark_withheld: None = auto (True if withheld_items), True/False to force the flag."""
    d = Path(dirpath) / run_id
    (d / "quality").mkdir(parents=True)
    files = []
    h, n = write(d / "system-info.txt", "info\n")
    files.append({"name": "system-info.txt", "role": "system-info", "sha256": h, "bytes": n})
    hs, ns = write(d / "quality" / "scores.json", '{"run_id": "%s"}\n' % run_id)
    files.append({"name": "quality/scores.json", "role": "eval-scores", "sha256": hs, "bytes": ns})
    item = json.dumps({"suite": "gsm8k", "item_id": "test-0000", "output": "Answer: 1", "status": "ok"}) + "\n"
    if include_items:
        hi, ni = write(d / "quality" / "items-gsm8k.jsonl", item)
    else:
        hi, ni = sha(item.encode()), len(item.encode())
    rec = {"name": "quality/items-gsm8k.jsonl", "role": "eval-items", "sha256": hi, "bytes": ni}
    if mark_withheld is None:
        mark_withheld = withheld_items
    if mark_withheld:
        rec["withheld"] = True
        rec["withheld_reason"] = "per-item outputs withheld pending CEO licence sign-off (design §7.6)"
        if include_items is False:
            pass
        elif withheld_items:
            # present when we want the validator to reject them
            pass
    files.append(rec)
    m = base_manifest(
        run_id,
        schema_version="1.1",
        run_type="quality",
        settings={"n_ctx": 4096, "n_gpu_layers": 99, "n_parallel": 1},
        command="llama-server -m x.gguf",
        quality=quality_block(),
        files=files,
    )
    m["model"]["slug"] = slug
    (d / "manifest.json").write_text(json.dumps(m, indent=2) + "\n")
    return d


def run_validate(*paths):
    r = subprocess.run([sys.executable, str(VALIDATE), *map(str, paths)], capture_output=True, text=True)
    return r


class ValidateExisting(unittest.TestCase):
    def test_repository_runs_and_examples_still_validate(self):
        r = run_validate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK", r.stdout)


class ValidateSpeedAndQuality(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_schema_1_0_speed_run(self):
        d = write_speed(self.tmp)
        r = run_validate(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_schema_1_1_quality_run_with_nested_files(self):
        d = write_quality(self.tmp, "cpu-fixture-model-q4-k-m-quality")
        r = run_validate(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_withheld_file_absent_is_ok(self):
        d = write_quality(self.tmp, "cpu-llama-3.1-8b-instruct-q4-k-m-quality",
                          slug="llama-3.1-8b-instruct", withheld_items=True, include_items=False)
        r = run_validate(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_withheld_file_present_is_rejected(self):
        d = write_quality(self.tmp, "cpu-llama-3.1-8b-instruct-q4-k-m-quality",
                          slug="llama-3.1-8b-instruct", withheld_items=True, include_items=True)
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("withheld file present in the public tree", r.stdout)

    def test_unmarked_llama_per_item_file_is_rejected(self):
        d = write_quality(self.tmp, "cpu-llama-3.1-8b-instruct-q8-0-quality",
                          slug="llama-3.1-8b-instruct", withheld_items=False, include_items=True)
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Llama per-item file present in the public tree", r.stdout)

    def test_llama_prefix_slug_is_also_withheld(self):
        d = write_quality(self.tmp, "cpu-llama-new-8b-q4-k-m-quality",
                          slug="llama-new-8b", withheld_items=False, include_items=True)
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Llama per-item file present in the public tree", r.stdout)

    def test_edited_public_file_is_rejected(self):
        d = write_quality(self.tmp, "cpu-fixture-model-q4-k-m-quality")
        (d / "quality" / "scores.json").write_text("{}\n")
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("does not match its recorded SHA-256/size", r.stdout)

    def test_unlisted_quality_file_is_rejected(self):
        d = write_quality(self.tmp, "cpu-fixture-model-q4-k-m-quality")
        (d / "quality" / "extra.txt").write_text("nope\n")
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unlisted files", r.stdout)

    def test_private_dir_in_run_folder_is_rejected(self):
        d = write_speed(self.tmp)
        (d / "private").mkdir()
        (d / "private" / "x").write_text("x\n")
        r = run_validate(d)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("private/ directory must not be in the public tree", r.stdout)


if __name__ == "__main__":
    unittest.main()
