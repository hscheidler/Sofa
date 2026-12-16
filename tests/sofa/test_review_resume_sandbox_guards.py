"""Static guards for the review-interrupt fixture's delivery-sandbox wiring.

The review-interrupt fixture only executes inside the sandbox (unshare child),
so these guards pin its wiring instead of its runtime: m14_sandbox.py must
stage it through the delivery branch, the delivery staging set must cover every
helper it imports, its cleanup may signal only the forked child, the
DRILL_EVIDENCE prefix contract must keep mapping it, and the drill must write
review evidence alongside delivery-evidence.json.
"""

import ast
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DELIVERY = "delivery_conformance.py"
REVIEW = "recovery_conformance.py"


def parsed(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def call_name(call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def literal_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def literal_bool(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return node.value
    return None


def sandbox_calls(path):
    return [node for node in ast.walk(parsed(path))
            if isinstance(node, ast.Call) and call_name(node) == "sandbox_case"]


def staged_sets(path):
    """String-literal sets in sandbox_case's staging comprehension."""
    sets = []
    for node in ast.walk(parsed(path)):
        if isinstance(node, ast.Set) and node.elts:
            names = [literal_str(elt) for elt in node.elts]
            if names and all(names):
                sets.append(names)
    return sets


def imported_helpers(path):
    """tests/-level helper modules the fixture imports (top-level names only)."""
    names = set()
    for node in ast.walk(parsed(path)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    own = Path(path).name[:-3]
    return {n + ".py" for n in names
            if n != own and (n.endswith("conformance") or n == "test_runner")}


def method_node(path, class_name, method_name):
    for node in ast.walk(parsed(path)):
        if isinstance(node, (ast.ClassDef,)) and node.name == class_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == method_name:
                    return item
    return None


class ReviewResumeStagingGuard(unittest.TestCase):
    """The new m14 case must stage the review-interrupt fixture as a delivery pattern."""

    def test_the_review_interrupt_case_is_staged_through_the_delivery_path(self):
        calls = sandbox_calls(TESTS / "m14_sandbox.py")
        patterns = {}
        for call in calls:
            if call.args:
                name = literal_str(call.args[0])
                keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg}
                patterns[name] = literal_bool(keywords.get("delivery"))
        self.assertIn(DELIVERY, patterns, "the existing delivery case must stay registered")
        self.assertIn(REVIEW, patterns, "m14 must add the review-interrupt fixture")
        self.assertTrue(patterns[DELIVERY], "the existing delivery case must keep delivery=True")
        self.assertTrue(patterns[REVIEW],
                        "the review-interrupt case must pass delivery=True through m12 staging")
        delivery_sets = staged_sets(TESTS / "m12_sandbox.py")
        needed = imported_helpers(TESTS / REVIEW) | {DELIVERY}
        self.assertTrue(delivery_sets, "m12 staging sets not found")
        for helper in sorted(needed):
            self.assertTrue(any(helper in names for names in delivery_sets),
                            f"delivery staging must include {helper} for the review-interrupt case")


class ReviewResumeSignalGuard(unittest.TestCase):
    """Signals in the delivery fixture target the forked child only."""

    def test_kills_target_only_the_forked_fixture_child(self):
        tree = parsed(TESTS / DELIVERY)
        child_pids = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "stopped_child":
                child_pids = {n.id for n in ast.walk(node)
                              if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                              and n.id == "pid"}
        self.assertTrue(child_pids, "stopped_child must fork a child pid")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and call_name(node) == "kill":
                target = node.args[0] if node.args else None
                ok = isinstance(target, ast.Name) and target.id in child_pids
                if not ok and isinstance(target, ast.Call):
                    ok = call_name(target) == "getpid"
                self.assertTrue(ok, f"os.kill must target the forked child pid, saw {ast.dump(target)}")


class ReviewResumeEvidenceGuard(unittest.TestCase):
    """The drill records its evidence under the DRILL_EVIDENCE prefix contract."""

    def test_the_drill_evidence_prefix_contract_covers_the_review_interrupt_pattern(self):
        text = (TESTS / "m12_sandbox.py").read_text(encoding="utf-8")
        self.assertIn(f'"{REVIEW}": "m15-recovery-"', text,
                      "the prefix map must keep the recovery_conformance.py entry")
        m15 = (TESTS / "m15_sandbox.py").read_text(encoding="utf-8")
        self.assertIn(REVIEW, m15, "m15_sandbox must drive the review-interrupt pattern")

    def test_the_review_resume_drill_writes_review_evidence_alongside_the_delivery_evidence(self):
        stage = (TESTS / "m12_sandbox.py").read_text(encoding="utf-8")
        self.assertIn(f"'{REVIEW}'", stage,
                      "the DRILL_EVIDENCE stage tuple must keep selecting the review-interrupt pattern")
        method = method_node(TESTS / DELIVERY, "ReviewResumeAfterKill",
                             "test_killed_review_child_replays_only_unsettled_perspectives")
        self.assertIsNotNone(method, "the review-resume case must stay registered in the fixture")
        writes = [node for node in ast.walk(method)
                  if isinstance(node, ast.Call) and call_name(node) == "write_text"]
        self.assertTrue(writes, "the review-resume drill must write an evidence JSON")
        names = []
        for w in writes:
            if not (isinstance(w.func, ast.Attribute) and isinstance(w.func.value, ast.Call)):
                continue
            if w.func.value.args:
                n = literal_str(w.func.value.args[0])
                if n and "review-evidence.json" in n:
                    names.append(n)
        self.assertTrue(names, "review evidence must be written next to delivery-evidence.json")


if __name__ == "__main__":
    unittest.main()
