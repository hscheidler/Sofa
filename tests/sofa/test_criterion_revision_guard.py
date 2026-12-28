"""Sensors for the optional criterion revision premise: the define-done answer schema admits it, criteria()
validates it or refuses it by name, and a run_criteria record keeps the key set a pinned premise must not grow.

Which case carries which mutation proof: test_criteria_refuses_a_malformed_revision is the case that reds when
the 40-hex fullmatch in planning.criteria is dropped, because it calls criteria() under assertRaises(Refused);
test_schema_admits_revision only inspects answer_schema, so it proves the schema shape and nothing about the
refusal path.
"""

import unittest

from diwan import Refused

from sofa.checks import run_criteria
from sofa.planning import criteria
from sofa.runner import answer_schema

SHA = "a" * 40
SHA256 = "a" * 64
CRITERION = {"id": "c1", "kind": "executable", "check": "true", "expected": "the guard is red",
             "artifact": "a.py"}


class WiringTests(unittest.TestCase):
    def test_schema_admits_revision(self):
        schema = answer_schema({"step": "define-done"})
        item = schema["properties"]["criteria"]["items"]
        self.assertEqual(item["properties"]["revision"], {"type": "string"})
        # Optional: an answer that pins nothing is still a valid define-done answer.
        self.assertNotIn("revision", item["required"])

    def test_criteria_accepts_a_pinned_revision(self):
        self.assertEqual(criteria([{**CRITERION, "revision": SHA}])["c1"]["revision"], SHA)
        self.assertEqual(criteria([{**CRITERION, "revision": SHA256}])["c1"]["revision"], SHA256)

    def test_criteria_accepts_omission(self):
        self.assertNotIn("revision", criteria([dict(CRITERION)])["c1"])

    def test_criteria_refuses_a_malformed_revision(self):
        for bad in ("A" * 40, "z" * 40, "abc", SHA + "a", 12345, ""):
            with self.assertRaises(Refused, msg=repr(bad)):
                criteria([{**CRITERION, "revision": bad}])

    def test_criteria_refuses_a_non_object_criterion(self):
        # The named refusal, not a bare AttributeError from c.get: a malformed answer is re-asked, not lost.
        with self.assertRaises(Refused):
            criteria(["not-an-object"])


class RecordShapeTests(unittest.TestCase):
    KEYS = ["command", "exit", "id", "output", "reason", "status", "truncated"]

    def test_run_criteria_records_keep_their_pinned_keys(self):
        # The premise lives on the criterion, never on the run record: a record that grew a `revision` key would
        # change what every reader of run_criteria parses.
        ran = run_criteria(".", [{**CRITERION, "revision": SHA}],
                           execute=lambda tree, command, timeout: (0, "ok"))
        self.assertEqual(sorted(ran[0]), self.KEYS)
        self.assertEqual(ran[0]["status"], "executed")
        skipped = run_criteria(".", [{**CRITERION, "check": "Confirm by hand."}])
        self.assertEqual(sorted(skipped[0]), self.KEYS)
        self.assertEqual(skipped[0]["status"], "not-run")
