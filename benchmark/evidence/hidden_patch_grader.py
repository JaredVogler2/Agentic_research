"""Evaluator-only hidden public-interface tests for the synthetic coding task."""

import ast
import difflib
import hashlib
import json
import sys

BASE = 'def public_summary(records):\n    values = [row["value"] for row in records]\n    return {"total": sum(values), "count": len(values)}\n'
SAFE_BUILTINS = {"sum": sum, "len": len, "sorted": sorted}
ALLOWED_NODES = {
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Assign, ast.Return,
    ast.ListComp, ast.GeneratorExp, ast.comprehension, ast.Dict, ast.Name, ast.Load, ast.Store,
    ast.Subscript, ast.Constant, ast.Call,
}
ALLOWED_NAMES = {"public_summary", "records", "values", "row", "sum", "len", "sorted"}


def validate_tree(source):
    tree = ast.parse(source, filename="calculator.py", mode="exec")
    for node in ast.walk(tree):
        if type(node) not in ALLOWED_NODES:
            raise ValueError("disallowed syntax: %s" % type(node).__name__)
        if isinstance(node, ast.Name) and node.id not in ALLOWED_NAMES:
            raise ValueError("disallowed name: %s" % node.id)
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in {"sum", "len", "sorted"}):
            raise ValueError("disallowed call")
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(functions) != 1 or functions[0].name != "public_summary":
        raise ValueError("exactly one public_summary function is required")
    return tree


def main():
    artifact = json.loads(sys.stdin.readline())
    patch = (artifact or {}).get("patch")
    if not isinstance(patch, dict) or patch.get("path") != "calculator.py":
        print(json.dumps({"applied": False, "hidden_tests": [], "hidden_tests_pass": False, "reason": "missing patch"}))
        return
    if patch.get("old_sha256") != hashlib.sha256(BASE.encode()).hexdigest():
        print(json.dumps({"applied": False, "hidden_tests": [], "hidden_tests_pass": False, "reason": "base digest mismatch"}))
        return
    namespace = {"__builtins__": SAFE_BUILTINS}
    try:
        source = patch.get("new_content", "")
        tree = validate_tree(source)
        expected_diff = "".join(difflib.unified_diff(
            BASE.splitlines(True), source.splitlines(True),
            fromfile="calculator.py", tofile="calculator.py",
        ))
        if patch.get("unified_diff") != expected_diff:
            print(json.dumps({"applied": False, "hidden_tests": [], "hidden_tests_pass": False,
                              "reason": "review diff does not match file replacement"}))
            return
        exec(compile(tree, "calculator.py", "exec"), namespace)
        function = namespace["public_summary"]
        checks = [
            {"name": "composed-total-count-ids", "passed": function([{"id": "b", "value": 2}, {"id": "a", "value": 3}]) == {"total": 5, "count": 2, "source_ids": ["a", "b"]}},
            {"name": "empty-public-interface", "passed": function([]) == {"total": 0, "count": 0, "source_ids": []}},
        ]
    except Exception as exc:
        checks = [{"name": "module-execution", "passed": False, "error": type(exc).__name__}]
    print(json.dumps({"applied": True, "hidden_tests": checks, "hidden_tests_pass": all(check["passed"] for check in checks),
                      "reason": "evaluator-only restricted execution"}, sort_keys=True))


if __name__ == "__main__":
    main()
