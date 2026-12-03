"""Runs ONE generated solution against its tests, inside the sandbox only (bwrap or Docker, see eval_score.py).

Input: one JSON object on stdin
  {"nonce": str, "suite": "humanevalplus"|"mbppplus", "solution": str, "entry_point": str,
   "plus_test": str, "base_test": str, "base_asserts": [str], "test_imports": [str]}
Output: one line on stdout, "<nonce>{json}", with exec_status, passed, base_passed, tests_passed, tests_total.
Every per-input check of the EvalPlus test loop is counted (the loop body is wrapped in try/except by an
AST rewrite), so tests_passed/tests_total are exact; an item passes only if every base and plus test passes.

The official report is written only by this file's parent process. The solution runs in a forked child
that is not given the nonce, which stops the __main__._out/_nonce forgery. A remaining limitation:
the child still inherits the result pipe, so a hostile solution that writes a forged report line to
an inherited fd and exits can still look like a pass. Closing that would need the test harness out
of the candidate's process tree. eval_score.py --check re-scores the same recorded code and would
not catch a forged pass. Time limits are enforced from outside.
"""
import ast, json, os, sys


def _counting(test_src):
    """Wrap the body of every `for i, ... in enumerate(...)` loop so each input is counted, not fatal."""
    tree = ast.parse(test_src)
    found = 0
    for node in ast.walk(tree):
        if (isinstance(node, ast.For) and isinstance(node.target, ast.Tuple) and node.target.elts
                and isinstance(node.target.elts[0], ast.Name) and node.target.elts[0].id == "i"
                and isinstance(node.iter, ast.Call) and getattr(node.iter.func, "id", None) == "enumerate"):
            found += 1
            inc = lambda key: ast.parse(f"_tps_count['{key}'] += 1").body[0]
            node.body = [inc("total"), ast.Try(body=node.body + [inc("passed")],
                                               handlers=[ast.ExceptHandler(type=ast.Name("BaseException", ast.Load()), name=None,
                                                                           body=[inc("failed")])],
                                               orelse=[], finalbody=[])]
    ast.fix_missing_locations(tree)
    return compile(tree, "plus_test.py", "exec"), found


def _fresh(code):
    ns = {"__name__": "__candidate__"}
    exec(code, ns)
    return ns


def _run_candidate(payload):
    """Grade the solution. Called only in the child; has no nonce and no report fd."""
    res = {"exec_status": "ok", "passed": False, "base_passed": False, "tests_passed": 0, "tests_total": 0, "error": None}
    sol = payload["solution"]
    if not sol.strip():
        res["exec_status"] = "no_code"
        return res
    try:
        code = compile(sol, "solution.py", "exec")
    except (SyntaxError, ValueError) as e:
        res.update(exec_status="syntax_error", error=f"{type(e).__name__}: {e}"[:500])
        return res
    sys.setrecursionlimit(10000)
    entry = payload["entry_point"]
    try:
        if not callable(_fresh(code).get(entry)):
            res.update(exec_status="runtime_error", error=f"entry point {entry!r} not defined")
            return res
    except BaseException as e:  # noqa: BLE001
        res.update(exec_status="runtime_error", error=f"load: {type(e).__name__}: {str(e)[:300]}")
        return res

    base_ok = False
    try:
        ns = _fresh(code)
        if payload["suite"] == "humanevalplus":
            exec(compile(payload["base_test"], "base_test.py", "exec"), ns)
            ns["check"](ns[entry])
        else:
            for imp in payload.get("test_imports") or []:
                exec(imp, ns)
            for a in payload["base_asserts"]:
                exec(a, ns)
        base_ok = True
    except BaseException as e:  # noqa: BLE001
        res["error"] = f"base: {type(e).__name__}: {str(e)[:300]}"
    res["base_passed"] = base_ok

    plus_code, loops = _counting(payload["plus_test"])
    count = {"total": 0, "passed": 0, "failed": 0}
    plus_ok = False
    try:
        ns = _fresh(code)
        for imp in payload.get("test_imports") or []:
            exec(imp, ns)
        ns["_tps_count"] = count
        exec(plus_code, ns)
        if payload["suite"] == "humanevalplus":
            ns["check"](ns[entry])
        plus_ok = loops > 0 and count["total"] > 0 and count["failed"] == 0
        if loops == 0:
            count.update(total=1, passed=1)
            plus_ok = True
    except BaseException as e:  # noqa: BLE001
        if loops == 0:
            count.update(total=1, failed=1)
        res["error"] = (res["error"] or "") + f" plus: {type(e).__name__}: {str(e)[:300]}"
    res["tests_total"] = count["total"]
    res["tests_passed"] = count["passed"]
    res["passed"] = bool(base_ok and plus_ok)
    return res


def _with_numpy(res):
    try:
        import numpy
        res["numpy"] = numpy.__version__
    except Exception:
        res["numpy"] = None
    return res


def _parent():
    payload = json.loads(sys.stdin.read())
    nonce = payload["nonce"]
    child_payload = {k: v for k, v in payload.items() if k != "nonce"}
    report_fd = os.dup(1)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        os.close(report_fd)
        try:
            res = _with_numpy(_run_candidate(child_payload))
        except BaseException as e:  # noqa: BLE001
            res = {"exec_status": "runtime_error", "passed": False, "base_passed": False,
                   "tests_passed": 0, "tests_total": 0, "error": f"harness: {type(e).__name__}: {str(e)[:300]}"}
        try:
            os.write(w, json.dumps(res).encode("utf-8"))
        except BrokenPipeError:
            pass
        os.close(w)
        os._exit(0)
    os.close(w)
    chunks = b""
    while True:
        block = os.read(r, 65536)
        if not block:
            break
        chunks += block
    os.close(r)
    os.waitpid(pid, 0)
    if not chunks:
        res = {"exec_status": "runtime_error", "passed": False, "base_passed": False,
               "tests_passed": 0, "tests_total": 0, "error": "no result from sandbox child"}
    else:
        try:
            res = json.loads(chunks.decode("utf-8"))
        except ValueError:
            res = {"exec_status": "runtime_error", "passed": False, "base_passed": False,
                   "tests_passed": 0, "tests_total": 0, "error": "invalid result from sandbox child"}
    os.write(report_fd, ("\n" + nonce + json.dumps(res) + "\n").encode("utf-8"))
    os.close(report_fd)


if __name__ == "__main__":
    _parent()
