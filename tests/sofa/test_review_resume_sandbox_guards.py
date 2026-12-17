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


class ReviewResumeLoudFailureGuard(unittest.TestCase):
    """A missing mandatory review record fails the drill loudly, naming the pattern."""

    MANDATORY = "delivery_conformance.py"

    def test_the_stage_fails_loudly_naming_the_pattern_when_the_review_record_is_missing(self):
        text = (TESTS / "m12_sandbox.py").read_text(encoding="utf-8")
        self.assertIn("sys.exit('review-evidence.json missing for ' + sys.argv[1])", text,
                      "the stage must exit loudly naming the pattern when the mandatory record is absent")
        self.assertIn("if not rc and sys.argv[1] == 'delivery_conformance.py' and not os.path.exists(review):",
                      text,
                      "the mandatory-record check must run only for a green drill")
        self.assertIn("sys.argv[1] == 'delivery_conformance.py' and not os.path.exists(review)", text,
                      "delivery_conformance.py must be pinned as the pattern that must emit the record")

    def test_the_host_fails_loudly_naming_the_pattern_when_no_review_record_is_forwarded(self):
        text = (TESTS / "m12_sandbox.py").read_text(encoding="utf-8")
        self.assertIn('if pattern == "delivery_conformance.py" and not reviews:', text,
                      "the host must treat delivery_conformance.py as the mandatory forwarder")
        self.assertIn('raise SystemExit("no REVIEW_EVIDENCE forwarded for " + pattern)', text,
                      "the host must fail loudly naming the pattern when no record was forwarded")


class ReviewResumeEvidenceGuard(unittest.TestCase):
    """The drill records its evidence under the DRILL_EVIDENCE prefix contract."""

    def test_the_review_record_carries_kind_perspectives_replayed_and_totals(self):
        method = method_node(TESTS / DELIVERY, "ReviewResumeAfterKill",
                             "test_killed_review_child_replays_only_unsettled_perspectives")
        self.assertIsNotNone(method, "the review-resume case must stay registered in the fixture")
        # The record is write_text's argument, never the receiver: the receiver is Path("review-evidence.json")
        # and its own argument is only the file name. The record lives in the argument's subtree.
        shapes = []
        for w in (node for node in ast.walk(method)
                  if isinstance(node, ast.Call) and call_name(node) == "write_text"):
            if not (isinstance(w.func, ast.Attribute) and isinstance(w.func.value, ast.Call)
                    and w.args):
                continue
            for inner in ast.walk(w.args[0]):
                if isinstance(inner, ast.Call) and call_name(inner) == "dict":
                    shapes.append({k.arg for k in inner.keywords if k.arg})
        self.assertTrue(shapes, "the review-resume drill must write review-evidence.json as a dict record")
        self.assertIn({"kind", "perspectives", "replayed", "totals"}, shapes,
                      "review-evidence.json must carry exactly kind, perspectives, replayed, totals")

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
