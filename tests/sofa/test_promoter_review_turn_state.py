"""Guards for Promoter review-turn state (criterion c1)."""

import unittest
from contextlib import ExitStack
from unittest import mock

from diwan import Refused
from sofa.promote import Promoter


BASE = "1" * 40
HEAD_ONE = "2" * 40
HEAD_TWO = "3" * 40
REFUSALS = (Refused, ValueError, TypeError, KeyError, RuntimeError)


class _Store:
    def __init__(self):
        self.items = []
        self.links = []

    def list(self):
        return list(self.items)

    def create(self, **fields):
        item = {"id": "follow-%d" % (len(self.items) + 1), **fields}
        self.items.append(item)
        return item

    def link(self, *args):
        self.links.append(args)


class _TurnPromoter(Promoter):
    def __init__(self):
        self.repo = "/tmp/sofa-promoter-review-turn-guard"
        self.risk = "low"
        self.severity = "minor"
        self.op = {"owner": "guard"}
        self.store = _Store()
        self.events = []
        self.projections = []
        self.current_head = None
        self.next_out_of_scope = {}
        self.base_files = {"src/original.py": "class Symbol:\n    pass\n"}
        self.name_status = {HEAD_ONE: "", HEAD_TWO: "R100\tsrc/original.py\tsrc/renamed.py\n"}

    def log(self, *args, **kwargs):
        self.events.append((args, kwargs))

    def resume_at_entry(self, task, m):
        return None

    def tree_of(self, m):
        return "/tmp/sofa-promoter-review-turn-tree"

    def diff_base(self, tree, base, head):
        return base

    def perspectives(self, m, *args, **kwargs):
        return ([], 0)

    def decide(self, reports, names):
        return "accept", {}, dict(self.next_out_of_scope)

    def project_validate(self, task, m, nxt, *, parked=False, gated=False):
        self.projections.append(nxt)
        return nxt

    def git(self, tree, *args):
        args = tuple(str(arg) for arg in args)
        if args == ("rev-parse", "HEAD"):
            return self.current_head
        if args[:2] == ("cat-file", "-e"):
            return ""
        if args and args[0] == "show":
            _revision, path = args[1].split(":", 1)
            if path not in self.base_files:
                raise Refused("no such path at base: " + path)
            return self.base_files[path]
        if args and args[0] == "diff":
            if len(args) > 1 and args[1] == "--name-status":
                head = args[-1]
                return self.name_status.get(head, "")
            return ""
        raise AssertionError("unexpected git call: " + repr(args))


class PromoterReviewTurnStateTests(unittest.TestCase):
    def _patches(self, stack):
        stack.enter_context(mock.patch("sofa.project_config.load_workflow",
                                        return_value=({}, {"profile": "test"}, {})))
        stack.enter_context(mock.patch("sofa.project.declared_profile", return_value="test"))
        stack.enter_context(mock.patch("sofa.profile.load_profile",
                                        return_value=({"source": {"path": "internal"}}, {})))
        stack.enter_context(mock.patch("sofa.planning.already_filed", return_value=None))
        stack.enter_context(mock.patch("sofa.promote.staleness", return_value={}))

    def test_review_turn_data_is_explicit_and_scoped_to_the_turn(self):
        """Criterion c1: explicit turn threading; defaults preserved; a second turn sees its own head/probes."""
        fresh = _TurnPromoter()
        for bad_head in (None, ""):
            self.assertEqual(fresh.probe_renamed("src/renamed.py", "Symbol", BASE, bad_head), "unprobed")

        promoter = _TurnPromoter()
        task = {"id": "task-guard", "title": "Guard task", "description": "guard"}
        m = {"done_criteria": [], "touchpoints": [], "impl": {"base": BASE}}
        finding = {
            "attribution": "pre-existing-unrelated",
            "severity": "minor",
            "location": "src/renamed.py:1",
            "symbol": "Symbol",
            "scenario": "the symbol exists at base under the pre-rename path",
            "expected": "the reviewed head is used for the rename probe",
            "observed": "stale or missing turn state",
            "evidence": "guard",
            "fix": "Thread the review head and probes explicitly.",
        }

        with ExitStack() as stack:
            self._patches(stack)
            promoter.file_followup(task, m, "before-review",
                                   {**finding, "scenario": "filed before review"})
            before = promoter.store.items[0]
            self.assertEqual(before["metadata"]["sofa"]["origin"]["head_revision"], "")
            self.assertIn("base probe: unprobed", before["description"])

            promoter.current_head = HEAD_ONE
            promoter.next_out_of_scope = {}
            promoter.review(task, m)

            promoter.file_followup(task, m, "between-review-turns",
                                   {**finding, "scenario": "filed between review turns"})
            between = promoter.store.items[1]
            self.assertEqual(between["metadata"]["sofa"]["origin"]["head_revision"], "")
            self.assertIn("base probe: unprobed", between["description"])

            promoter.current_head = HEAD_TWO
            promoter.next_out_of_scope = {"sig-renamed": {**finding, "scenario": "rename probe filing"}}
            promoter.review(task, m)

        self.assertEqual(promoter.projections, ["merge", "merge"])
        self.assertEqual(m["impl"]["adversarial_review"]["base_probes"], {"sig-renamed": "present"})
        self.assertEqual(len(promoter.store.items), 3)
        filed = promoter.store.items[2]
        self.assertEqual(filed["metadata"]["sofa"]["origin"]["head_revision"], HEAD_TWO)
        self.assertIn("base probe: present", filed["description"])

    def test_accepts_requires_keyword_capability(self):
        """_accepts is keyword-call aware; positional catch-alls and uninspectable callables fall back."""
        class ArgsOnly:
            def perspectives(self, m, *args):
                return ([], 0)

        class KeywordOnly:
            def perspectives(self, m, *, head=None):
                return ([], 0)

        class Kwargs:
            def perspectives(self, m, **kwargs):
                return ([], 0)

        class Uninspectable:
            def __call__(self, *args, **kwargs):
                return ([], 0)

            @property
            def __signature__(self):
                raise ValueError("no signature")

        self.assertFalse(Promoter._accepts(ArgsOnly().perspectives, "head"))
        self.assertTrue(Promoter._accepts(KeywordOnly().perspectives, "head"))
        self.assertTrue(Promoter._accepts(Kwargs().perspectives, "head"))
        self.assertFalse(Promoter._accepts(Uninspectable(), "head"))

    def test_probe_base_keyword_only_head_is_threaded(self):
        """A keyword-only probe_base receives the review turn's head."""
        class KeywordOnlyProbe(_TurnPromoter):
            def probe_base(self, finding, base, *, head=None):
                self.probed_head = head
                return "present"

        promoter = KeywordOnlyProbe()
        finding = {"attribution": "pre-existing-unrelated", "location": "src/x.py:1", "symbol": "Symbol"}
        in_scope, out_of_scope, probes = promoter.scope_by_base({"sig": finding}, BASE, head=HEAD_TWO)
        self.assertEqual(promoter.probed_head, HEAD_TWO)
        self.assertEqual(in_scope, {})
        self.assertEqual(out_of_scope, {"sig": finding})
        self.assertEqual(probes, {"sig": "present"})

    def test_args_only_perspective_double_still_runs(self):
        """A *args-only perspectives double is called with its historical signature."""
        class ArgsOnlyPerspectives(_TurnPromoter):
            def perspectives(self, m, *args):
                return ([], 0)

        promoter = ArgsOnlyPerspectives()
        task = {"id": "task-args-only", "title": "Args only", "description": "guard"}
        m = {"done_criteria": [], "touchpoints": [], "impl": {"base": BASE}}
        with ExitStack() as stack:
            self._patches(stack)
            promoter.current_head = HEAD_ONE
            promoter.review(task, m)
        self.assertEqual(promoter.projections, ["merge"])

    def test_kwargs_only_probe_base_receives_head(self):
        """A **kwargs-only probe_base receives the review turn's head as a keyword."""
        class KwargsProbe(_TurnPromoter):
            def probe_base(self, finding, base, **kwargs):
                self.probed_head = kwargs.get("head")
                return "present"

        promoter = KwargsProbe()
        finding = {"attribution": "pre-existing-unrelated", "location": "src/x.py:1", "symbol": "Symbol"}
        in_scope, out_of_scope, probes = promoter.scope_by_base({"sig": finding}, BASE, head=HEAD_TWO)
        self.assertEqual(promoter.probed_head, HEAD_TWO)
        self.assertEqual(in_scope, {})
        self.assertEqual(out_of_scope, {"sig": finding})
        self.assertEqual(probes, {"sig": "present"})
