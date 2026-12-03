"""Runs ONE generated solution against its tests, inside the sandbox only (bwrap or Docker, see eval_score.py).

Input: one JSON object on stdin
  {"nonce": str, "suite": "humanevalplus"|"mbppplus", "solution": str, "entry_point": str,
   "plus_test": str, "base_test": str, "base_asserts": [str], "test_imports": [str]}
Output: one line on stdout, "<nonce>{json}", with exec_status, passed, base_passed, tests_passed, tests_total.
Every per-input check of the EvalPlus test loop is counted (the loop body is wrapped in try/except by an
AST rewrite), so tests_passed/tests_total are exact; an item passes only if every base and plus test passes.
Nothing here is trusted by the host beyond the nonce-prefixed line; time limits are enforced from outside.
"""
import ast, json, os, sys

# The report goes out on a private copy of fd 1; the candidate's own stdout goes to /dev/null so a
# chatty or flooding solution can never hide or forge the report line (stderr is kept, tail only).
_out = os.fdopen(os.dup(1), "w")
os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
_payload = json.loads(sys.stdin.read())
_nonce = _payload["nonce"]
_res = {"exec_status": "ok", "passed": False, "base_passed": False, "tests_passed": 0, "tests_total": 0, "error": None}


def _report():
    try:
        import numpy
        _res["numpy"] = numpy.__version__
    except Exception:
        _res["numpy"] = None
    _out.write("\n" + _nonce + json.dumps(_res) + "\n")
    _out.flush()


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


def _main():
    sol = _payload["solution"]
    if not sol.strip():
        _res["exec_status"] = "no_code"
        return
    try:
        code = compile(sol, "solution.py", "exec")
    except (SyntaxError, ValueError) as e:
        _res.update(exec_status="syntax_error", error=f"{type(e).__name__}: {e}"[:500])
        return
    sys.setrecursionlimit(10000)
    entry = _payload["entry_point"]
    try:  # the solution must load and define the entry point, otherwise it is a runtime error
        if not callable(_fresh(code).get(entry)):
            _res.update(exec_status="runtime_error", error=f"entry point {entry!r} not defined")
            return
    except BaseException as e:  # noqa: BLE001
        _res.update(exec_status="runtime_error", error=f"load: {type(e).__name__}: {str(e)[:300]}")
        return

    # base tests (original HumanEval check / original MBPP asserts)
    base_ok = False
    try:
        ns = _fresh(code)
        if _payload["suite"] == "humanevalplus":
            exec(compile(_payload["base_test"], "base_test.py", "exec"), ns)
            ns["check"](ns[entry])
        else:
            for imp in _payload.get("test_imports") or []:
                exec(imp, ns)
            for a in _payload["base_asserts"]:
                exec(a, ns)
        base_ok = True
    except BaseException as e:  # noqa: BLE001 - any failure of untrusted code is a test failure
        _res["error"] = f"base: {type(e).__name__}: {str(e)[:300]}"
    _res["base_passed"] = base_ok

    # plus tests (EvalPlus inputs, base + plus), every input counted
    plus_code, loops = _counting(_payload["plus_test"])
    count = {"total": 0, "passed": 0, "failed": 0}
    plus_ok = False
    try:
        ns = _fresh(code)
        for imp in _payload.get("test_imports") or []:
            exec(imp, ns)
        ns["_tps_count"] = count
        exec(plus_code, ns)
        if _payload["suite"] == "humanevalplus":
            ns["check"](ns[entry])
        plus_ok = loops > 0 and count["total"] > 0 and count["failed"] == 0
        if loops == 0:  # no counted loop: the whole check is one test
            count.update(total=1, passed=1)
            plus_ok = True
    except BaseException as e:  # noqa: BLE001
        if loops == 0:
            count.update(total=1, failed=1)
        _res["error"] = (_res["error"] or "") + f" plus: {type(e).__name__}: {str(e)[:300]}"
    _res["tests_total"] = count["total"]
    _res["tests_passed"] = count["passed"]
    _res["passed"] = bool(base_ok and plus_ok)


try:
    _main()
except BaseException as e:  # noqa: BLE001
    _res.update(exec_status="runtime_error", passed=False, error=f"harness: {type(e).__name__}: {str(e)[:300]}")
_report()
