"""Reproduce historical lock-order defects using extracted functions and temp roots.

Only source text is read from supplied paths. No supplied runtime, lock, ledger,
health probe, model, discovery or job is invoked. All data/locks are synthetic.
"""
import argparse
import ast
import contextlib
import fcntl
import hashlib
import json
from pathlib import Path
import tempfile
import types
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "phase2"))
from pdac import ledger


def functions(source, names, namespace):
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    code = ast.Module(body=nodes, type_ignores=[])
    exec(compile(code, "synthetic-extracted-functions", "exec"), namespace)
    return hashlib.sha256(ast.dump(code, include_attributes=False).encode()).hexdigest()


def reproduce(pdac_source, maths_source):
    with tempfile.TemporaryDirectory(prefix="pdac-lock-order-fixture-") as temporary:
        home = Path(temporary)
        class FixturePath(type(Path())):
            @classmethod
            def home(cls): return home
        root = home / "synthetic-pdac"
        root.mkdir()
        db = ledger.connect(root)
        ledger.setting(db, "paused", "0"); ledger.setting(db, "released", "1")
        ledger.add(db, {"stream": "PCR-001", "protocol": "synthetic-no-computation", "priority": 0})
        db.close()
        math_root = home / "Research/runs/a398769"
        events = []
        ns = {"__package__": "pdac", "contextlib": contextlib, "fcntl": fcntl,
              "Path": FixturePath, "ledger": ledger,
              "verify_snapshot": lambda *_a, **_k: {"mode": "real"},
              "pause": lambda *_: events.append("pause"),
              "digest": lambda *_: None}
        pdac_ast = functions(pdac_source, {"exclusive", "dispatch"}, ns)
        maths = {"contextlib": contextlib, "fcntl": fcntl, "Path": Path}
        maths_ast = functions(maths_source, {"dispatcher_lock"}, maths)
        calls = []
        def claim(_root, _config, _db, inherited):
            calls.append(len(inherited))
            return {"status": "synthetic_claim_reached", "inherited_descriptors": len(inherited)}
        ns["run_claim"] = claim
        missing = ns["dispatch"](root)
        assert missing["status"] == "synthetic_claim_reached" and calls == [1]
        assert not math_root.exists()
        math_root.mkdir(parents=True); (math_root / "dispatcher.lock").touch()
        with maths["dispatcher_lock"](math_root) as fd:
            assert fd is not None
            maths_first = ns["dispatch"](root)
            assert maths_first == {"status": "other_research_busy"}
        def protected_tick(*args):
            with maths["dispatcher_lock"](math_root) as fd:
                events.append("maths_protected_tick_busy" if fd is None else "maths_protected_tick_entered")
            return {"status": "synthetic_pdc_holds_across_tick"}
        ns["run_claim"] = protected_tick
        pdac_first = ns["dispatch"](root)
        assert events == ["maths_protected_tick_busy"]
        with maths["dispatcher_lock"](math_root) as fd:
            assert fd is not None
        return {"source_sha256": {"pdac_runner": hashlib.sha256(pdac_source.encode()).hexdigest(),
                                  "maths_runner": hashlib.sha256(maths_source.encode()).hexdigest()},
                "function_ast_sha256": {"pdac_exclusive_dispatch": pdac_ast, "maths_dispatcher_lock": maths_ast},
                "missing_math_directory": missing, "maths_first": maths_first,
                "pdac_first": pdac_first, "protected_tick": events[0],
                "claims_are_stub_calls": True, "scientific_jobs": 0, "live_lock_handles": 0,
                "scope": "Deterministic ordering counterexample, not a measurement of past live skipped ticks; no priority guarantee follows from mutual exclusion."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdac-runner", type=Path, required=True)
    parser.add_argument("--math-runner", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = reproduce(args.pdac_runner.read_text(), args.math_runner.read_text())
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True); stream.write("\n")
    print(json.dumps({"output": args.output.name, "protected_tick": result["protected_tick"]}))
