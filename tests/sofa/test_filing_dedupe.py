"""Filing must not create a work item for a problem the system already holds.

The review filed the same "collect the test inventory in the suite environment" defect from one pull request
after another: each finding had a different signature (the scenario wording differed), so the signature-keyed
`external_ref` check missed them and every copy became its own item, then intake closed it as a duplicate. A new
filing must instead find the existing item - by the same cited location, or by the same problem in the same
words - and add its detail to that item."""

import unittest

from sofa.planning import add_occurrence, already_filed


class FakeStore:
    def __init__(self, items):
        self.items = items
        self.updated = {}

    def list(self, *, labels=(), label_any=(), exclude=(), status=None, type=None, assignee=None):
        out = []
        for r in self.items:
            if status is not None and r.get("status") != status:
                continue
            if labels and not set(labels) <= set(r.get("labels") or []):
                continue
            out.append(r)
        return out

    def issue(self, item_id):
        return next(r for r in self.items if r["id"] == item_id)

    def update(self, item_id, *, set=None, metadata=None, add=(), remove=(), guard=None, priority=None):
        self.updated[item_id] = set
        for r in self.items:
            if r["id"] == item_id:
                r.update(set or {})
        return self.issue(item_id)


Q = ["sofa:q-internal-issues"]


def item(item_id, title, description, *, status="open", labels=Q, **sofa):
    return {"id": item_id, "title": title, "description": description, "status": status,
            "labels": list(labels), "metadata": {"sofa": dict(sofa)}}


class AlreadyFiledTests(unittest.TestCase):
    def test_the_same_problem_in_the_same_words_is_found(self):
        store = FakeStore([item("sofa-a", "Collect the test inventory in the suite environment",
                                "location: src/sofa/implement.py:673\nscenario: the collector imports fail")])
        found = already_filed(store, "Collect the test inventory in the suite environment as the suite",
                              "location: src/sofa/implement.py:673\nscenario: the collector imports fail here")
        self.assertEqual(found["id"], "sofa-a")

    def test_the_same_cited_location_is_found_despite_different_wording(self):
        store = FakeStore([item("sofa-b", "A completely different title",
                                "some other description", origin={"location": "src/sofa/implement.py:673"})])
        found = already_filed(store, "Inventory collector uses the wrong environment",
                              "independent wording entirely", location="src/sofa/implement.py:673")
        self.assertEqual(found["id"], "sofa-b")

    def test_a_different_problem_is_not_found(self):
        store = FakeStore([item("sofa-c", "Fix the dashboard reload", "the loopback server",
                                origin={"location": "src/sofa/dashboard.py:11"})])
        self.assertIsNone(already_filed(store, "Collect the test inventory in the suite environment",
                                        "location: src/sofa/implement.py:673"))

    def test_a_line_location_does_not_collapse_symbols_in_the_same_file(self):
        # Live regression: `src/sofa/runner.py:1` token-matched every `src/sofa/runner.py:<symbol>`
        # location, so 33 findings from later review perspectives were appended to the docstring issue.
        store = FakeStore([item("sofa-h", "Module docstring is stale", "stale prose",
                                origin={"location": "src/sofa/runner.py:1"})])
        self.assertIsNone(already_filed(store, "Result normalizes report blocks twice",
                                        "independent evidence about normalization",
                                        location="src/sofa/runner.py:result"))
        self.assertIsNone(already_filed(store, "Dispatch mixes capacity and admission",
                                        "independent evidence about dispatch",
                                        location="src/sofa/runner.py:dispatch"))

    def test_different_symbols_in_one_file_are_different_locations(self):
        store = FakeStore([item("sofa-i", "Dispatch problem", "independent evidence",
                                origin={"location": "src/sofa/runner.py:dispatch"})])
        self.assertIsNone(already_filed(store, "Worktree problem", "other independent evidence",
                                        location="src/sofa/runner.py:worktree"))

    def test_a_closed_item_is_not_already_filed(self):
        store = FakeStore([item("sofa-d", "Collect the test inventory in the suite environment",
                                "the same collector", status="closed")])
        self.assertIsNone(already_filed(store, "Collect the test inventory in the suite environment",
                                        "the same collector"))

    def test_a_task_is_not_an_intake_item(self):
        store = FakeStore([item("sofa-e", "Collect the test inventory in the suite environment",
                                "the same collector", parent="sofa-parent")])
        self.assertIsNone(already_filed(store, "Collect the test inventory in the suite environment",
                                        "the same collector"))


class AddOccurrenceTests(unittest.TestCase):
    def test_detail_is_appended_to_notes_without_touching_the_body(self):
        store = FakeStore([item("sofa-f", "t", "the trusted digested body")])
        add_occurrence(store, "sofa-f", "a second occurrence")
        self.assertEqual(store.issue("sofa-f")["description"], "the trusted digested body")
        self.assertIn("a second occurrence", store.updated["sofa-f"]["notes"])

    def test_a_second_occurrence_keeps_the_first(self):
        row = item("sofa-g", "t", "body")
        row["notes"] = "first occurrence"
        store = FakeStore([row])
        add_occurrence(store, "sofa-g", "second occurrence")
        notes = store.updated["sofa-g"]["notes"]
        self.assertIn("first occurrence", notes)
        self.assertIn("second occurrence", notes)


class FollowupReuseTests(unittest.TestCase):
    def test_a_later_finding_at_a_filed_location_reuses_the_item(self):
        # A second PR's review re-finds the same defect at the same cited file. Its signature differs, so the
        # external_ref check does not match; the location does, and the existing item must be reused, not filed
        # again.
        from unittest.mock import patch

        from test_promote import finding, promoter

        class Store:
            def __init__(self):
                self.created = []
                self.updated = {}

            def list(self, *args, **kwargs):
                return [{"id": "sofa-old", "title": "Repair the cited file",
                         "description": "the earlier occurrence", "status": "open",
                         "labels": ["sofa:q-internal-issues"],
                         "metadata": {"sofa": {"origin": {"kind": "review-finding",
                                                         "location": "src/sofa/x.py"}}}}]

            def create(self, **kw):
                self.created.append(kw)
                return {"id": "sofa-new", "title": kw["title"]}

            def link(self, *a, **k):
                pass

            def issue(self, iid):
                return {"id": iid, "notes": ""}

            def update(self, iid, *, set=None, **kw):
                self.updated[iid] = set

        store = Store()
        w = promoter(store)
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        follow = {**finding("minor", "pre-existing-unrelated"), "location": "src/sofa/x.py",
                  "fix": "Repair the cited file"}
        with patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})):
            with patch("sofa.profile.load_profile", return_value=({"source": {"path": "src/sofa/x.py"}}, {})):
                got = w.file_followup(task, m, "a-different-signature", follow)
        self.assertEqual(got["id"], "sofa-old")
        self.assertEqual(store.created, [])
        self.assertIn("Independently found by the review of sofa-1", store.updated["sofa-old"]["notes"])


if __name__ == "__main__":
    unittest.main()
