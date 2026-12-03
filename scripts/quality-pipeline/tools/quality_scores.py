#!/usr/bin/env python3
"""Shared, stdlib-only quality maths for TB-33 (used by eval_score.py and normalise.py).

Everything here is deterministic and pure: answer extraction for the text suites, Wilson intervals,
the per-suite / headline aggregation that becomes quality/scores.json, and the llama-perplexity
KLD log parser. normalise.py re-runs `aggregate()` on the per-item files and refuses to publish a run
whose scores.json differs, so the site can only show numbers that re-derive from raw logs.
"""
import json, math, os, re
from decimal import Decimal, InvalidOperation

Z95 = 1.959963984540054
ROUND = 6  # every float in scores.json is rounded once, here
CODING = ("humanevalplus", "mbppplus")

TEXT = ("gsm8k", "mmlu-pro", "ifeval")
PER_ITEM_NAME_RE = re.compile(r"(?i)^(items-.*\.jsonl|sandbox\.log)$")


def slug_items_withheld(slug, pub):
    """True if this model slug's per-item files must stay private (eval.config per_item_publication)."""
    pub = pub or {}
    if slug in (pub.get("release_approved_slugs") or []):
        return False
    if slug in (pub.get("withhold_model_slugs") or []):
        return True
    return any(slug.startswith(p) for p in (pub.get("withhold_slug_prefixes") or []) if p)


def is_per_item_filename(name):
    return bool(PER_ITEM_NAME_RE.match(os.path.basename(name)))


def planned_item_ids(cfg, mode, limit=None, pipe=None):
    """Pinned item-id list per suite for this mode (subset order, then canary N, then optional smoke-test limit)."""
    pipe = pipe or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    wanted = cfg["modes"][mode]["suites"]
    out = {}
    for s in cfg["suites"]:
        if s["name"] not in wanted:
            continue
        path = os.path.join(pipe, s["subset_file"])
        ids = json.load(open(path, encoding="utf-8"))["item_ids"]
        n = wanted[s["name"]]
        if n is not None:
            ids = ids[:n]
        if limit:
            ids = ids[:int(limit)]
        out[s["name"]] = ids
    return out




def r6(x):
    return None if x is None else round(float(x), ROUND)


def wilson(k, n, z=Z95):
    """95 % Wilson score interval for k successes out of n (design §7.4)."""
    if n <= 0:
        return (None, None)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (r6(max(0.0, centre - half)), r6(min(1.0, centre + half)))


# ---- GSM8K -------------------------------------------------------------------------------------
_NUM = re.compile(r"-?\$?\d[\d,]*(?:\.\d+)?|-?\$?\.\d+")


def norm_number(s):
    """Strip , $ % and a trailing '.', return a Decimal or None."""
    if s is None:
        return None
    t = s.strip().replace(",", "").replace("$", "").replace("%", "").rstrip(".")
    try:
        return Decimal(t)
    except (InvalidOperation, ValueError):
        return None


def gsm8k_gold(answer_field):
    return answer_field.split("####")[-1].strip()


def gsm8k_extract(reply):
    """Number after the last 'Answer:'; fallback: the last number in the reply (design §4.2)."""
    if reply is None:
        return None
    idx = reply.rfind("Answer:")
    if idx >= 0:
        m = _NUM.search(reply[idx + len("Answer:"):])
        if m:
            return m.group(0)
    nums = _NUM.findall(reply)
    return nums[-1] if nums else None


def gsm8k_correct(extracted, gold):
    a, b = norm_number(extracted), norm_number(gold)
    return a is not None and b is not None and a == b


# ---- MMLU-Pro ----------------------------------------------------------------------------------
_MMLU_1 = re.compile(r"answer is \(?([A-J])\)?")
_MMLU_2 = re.compile(r".*[aA]nswer:\s*\(?([A-J])\)?", re.S)


def mmlu_pro_extract(reply):
    """MMLU-Pro reference extraction: 'answer is (X)', then the last 'Answer: X', else None."""
    if reply is None:
        return None
    m = _MMLU_1.search(reply)
    if m:
        return m.group(1)
    m = _MMLU_2.match(reply)
    if m:
        return m.group(1)
    return None


# ---- aggregation -------------------------------------------------------------------------------
def item_correct(suite, it):
    if it.get("status") != "ok":
        return False
    if suite in CODING:
        return bool(it.get("passed"))
    return bool(it.get("correct"))


def missing_suite_scores(suite, expected_ids=None):
    n = len(expected_ids or [])
    s = {"n_items": n, "n_correct": 0, "accuracy": r6(0.0) if n else None,
         "ci95_low": wilson(0, n)[0], "ci95_high": wilson(0, n)[1], "n_infra_errors": n if n else 0,
         "status": "error", "failure_reason": "incomplete"}
    if suite in CODING:
        s.update(n_timeouts=0, n_base_passed=0, base_accuracy=r6(0.0) if n else None)
    else:
        s["n_extract_failed"] = 0
    return s


def suite_scores(suite, items, threshold=0.02, expected_ids=None):
    n = len(items)
    k = sum(1 for it in items if item_correct(suite, it))
    infra = sum(1 for it in items if it.get("status") != "ok")
    lo, hi = wilson(k, n)
    s = {"n_items": n, "n_correct": k, "accuracy": r6(k / n) if n else None,
         "ci95_low": lo, "ci95_high": hi, "n_infra_errors": infra,
         "n_truncated": sum(1 for it in items if it.get("finish_reason") == "length")}
    if suite in CODING:
        s["n_timeouts"] = sum(1 for it in items if it.get("exec_status") == "timeout")
        kb = sum(1 for it in items if it.get("status") == "ok" and it.get("base_passed"))
        s["n_base_passed"] = kb
        s["base_accuracy"] = r6(kb / n) if n else None
    else:
        s["n_extract_failed"] = sum(1 for it in items if it.get("status") == "ok" and it.get("extract_failed"))
    if suite == "ifeval":
        s["metric"] = "prompt_level_strict"
        ok_items = [it for it in items if it.get("status") == "ok"]
        s["n_prompt_loose"] = sum(1 for it in ok_items if it.get("prompt_loose"))
        s["prompt_loose_accuracy"] = r6(s["n_prompt_loose"] / n) if n else None
        inst_total = sum(len(it.get("instruction_strict") or []) for it in items)
        s["instruction_strict_accuracy"] = r6(sum(sum(1 for x in (it.get("instruction_strict") or []) if x) for it in ok_items) / inst_total) if inst_total else None
        s["instruction_loose_accuracy"] = r6(sum(sum(1 for x in (it.get("instruction_loose") or []) if x) for it in ok_items) / inst_total) if inst_total else None
    timeboxed = any(it.get("error_reason") == "time_box_exceeded" for it in items)
    got_ids = [it.get("item_id") for it in items]
    if expected_ids is not None and got_ids != list(expected_ids):
        s["status"], s["failure_reason"] = "error", "incomplete"
    elif n == 0:
        s["status"], s["failure_reason"] = "error", "no_items"
    elif timeboxed:
        s["status"], s["failure_reason"] = "error", "eval_timeout"
    elif infra / n > threshold:
        s["status"], s["failure_reason"] = "error", "infra_errors"
    else:
        s["status"] = "ok"
    return s


def aggregate(items_by_suite, mode="full", threshold=0.02, kld=None, expected_by_suite=None):
    """Build the scores.json body (without scorer metadata) from per-item records."""
    names = set(items_by_suite)
    if expected_by_suite:
        names |= set(expected_by_suite)
    suites = {}
    for name in sorted(names):
        exp = None if expected_by_suite is None else expected_by_suite.get(name)
        if expected_by_suite is not None and name not in items_by_suite:
            suites[name] = missing_suite_scores(name, exp)
        else:
            suites[name] = suite_scores(name, items_by_suite.get(name) or [], threshold, expected_ids=exp)
    out = {"mode": mode, "suites": suites,
           "coding_pass_rate": None, "coding_ci": None, "coding_base_pass_rate": None,
           "text_mean": None, "summary_mean": None, "headline_status": "not_applicable"}
    if mode == "full":
        have_coding = all(s in suites and suites[s]["status"] == "ok" for s in CODING)
        have_text = all(s in suites and suites[s]["status"] == "ok" for s in TEXT)
        if have_coding:
            k = sum(suites[s]["n_correct"] for s in CODING)
            n = sum(suites[s]["n_items"] for s in CODING)
            kb = sum(suites[s]["n_base_passed"] for s in CODING)
            out["coding_pass_rate"] = r6(k / n)
            out["coding_ci"] = list(wilson(k, n))
            out["coding_base_pass_rate"] = r6(kb / n)
        if have_text:
            out["text_mean"] = r6(sum(suites[s]["n_correct"] / suites[s]["n_items"] for s in TEXT) / 3)
        if have_coding and have_text:
            out["summary_mean"] = r6((out["coding_pass_rate"] + out["text_mean"]) / 2)
            out["headline_status"] = "ok"
        else:
            out["headline_status"] = "error"
    out["kld"] = kld
    return out


# ---- KLD log parser ----------------------------------------------------------------------------
def _f(pat, text, group=1):
    m = re.search(pat, text, re.M)
    return float(m.group(group)) if m else None


def parse_kld(text, role):
    """Parse llama-perplexity output. role = 'reference' (Q8_0 base run) or 'compare' (--kl-divergence)."""
    if text is None:
        return None
    out = {"role": role}
    if role == "reference":
        out["ppl"] = _f(r"Final estimate: PPL = ([0-9.]+)", text)
        out["ppl_uncertainty"] = _f(r"Final estimate: PPL = [0-9.]+ \+/- ([0-9.]+)", text)
        out.update(kld_mean=0.0, same_top_p=100.0)
        out["status"] = "ok" if out["ppl"] is not None else "error"
        return out
    num = r"(-?[0-9.]+(?:e[-+]?\d+)?)"
    out["ppl"] = _f(r"^Mean PPL\(Q\)\s*:\s*" + num, text)
    out["ppl_base"] = _f(r"^Mean PPL\(base\)\s*:\s*" + num, text)
    out["ppl_ratio"] = _f(r"^Mean PPL\(Q\)/PPL\(base\)\s*:\s*" + num, text)
    out["kld_mean"] = _f(r"^Mean\s+KLD:\s*" + num, text)
    out["kld_uncertainty"] = _f(r"^Mean\s+KLD:\s*-?[0-9.]+(?:e[-+]?\d+)?\s*±\s*" + num, text)
    out["kld_p99"] = _f(r"^99\.0%\s+KLD:\s*" + num, text)
    out["mean_dp_pct"] = _f(r"^Mean\s+Δp:\s*" + num, text)
    out["rms_dp_pct"] = _f(r"^RMS Δp\s*:\s*" + num, text)
    out["same_top_p"] = _f(r"^Same top p:\s*" + num, text)
    out["status"] = "ok" if out["kld_mean"] is not None and out["same_top_p"] is not None else "error"
    return out
