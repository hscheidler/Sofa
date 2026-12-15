"""Guards for the keyed per-step carry store.

These cases are the done criteria of task sofa-e3ef1be7a5dfc91abc0f65402a916355
("Add keyed per-step carry store") and belong to the protected set that the
implement step may not edit. They pin the documented contract of
src/sofa/carry.py, which does not exist yet: discovery stays red on this
module until that step lands it.
"""

import unittest

from sofa.carry import complete, input_key, load, put


class _RecordingStore:
    """Store-seam double that records every update call carry makes."""

    def __init__(self):
        self.updates = []

    def update(self, item, **kwargs):
        self.updates.append((item, kwargs))
        return {"id": item}


def _entry(key, parts):
    return {"key": key, "input": "i", "parts": dict(parts), "complete": False,
            "posted_head": None, "stamped": None}


def _sofa_meta(step, entry):
    return {"step_carry": {step: entry}}


class InputKeyTests(unittest.TestCase):
    def test_key_covers_every_input(self):
        parts = {"base": "b0", "head": "h0", "names": ["a", "b"],
                 "checks": ["lint", "types"], "test_inventory": ["t1", "t2"]}
        key = input_key("implement", **parts)
        self.assertEqual(key, input_key("implement", **parts))
        # keyword order must not move the digest: the key is ordered json,
        # stable across processes
        shuffled = dict(reversed(list(parts.items())))
        self.assertEqual(key, input_key("implement", **shuffled))
        # no input may be dropped: each named input moves the digest alone
        for name, changed in (("base", "b1"), ("head", "h1"), ("names", ["a"]),
                              ("checks", ["lint"]),
                              ("test_inventory", ["t9"])):
            altered = dict(parts)
            altered[name] = changed
            self.assertNotEqual(input_key("implement", **altered), key, name)
        self.assertNotEqual(input_key("research", **parts), key)
        self.assertEqual(len(key), 64)
        int(key, 16)


class LoadTests(unittest.TestCase):
    def test_mismatched_key_discards_parts(self):
        stored = _entry("k-old", {"summary": "stale"})
        sofa_meta = _sofa_meta("implement", stored)
        with self.assertLogs(level="WARNING") as caught:
            discarded = load(sofa_meta, "implement", "k-new")
        self.assertEqual(discarded, {})
        self.assertTrue(any("implement.carry_discarded" in line
                            for line in caught.output), caught.output)
        # a read never mutates the stored entry
        self.assertEqual(stored, _entry("k-old", {"summary": "stale"}))
        # a missing entry is a discard too, not a crash
        self.assertEqual(load({"step_carry": {}}, "implement", "k-new"), {})
        # the matching key hands the parts back
        self.assertEqual(load(sofa_meta, "implement", "k-old"),
                         {"summary": "stale"})


class PutTests(unittest.TestCase):
    def test_put_truncates_and_persists_one_part(self):
        store = _RecordingStore()
        item = {"id": "sofa-abc", "metadata": {"sofa": {}}}
        put(store, item, "implement", "k1", "summary", "x" * 4500)
        entry = item["metadata"]["sofa"]["step_carry"]["implement"]
        self.assertEqual(entry["key"], "k1")
        self.assertEqual(entry["parts"], {"summary": "x" * 4000})
        self.assertEqual(store.updates,
                         [("sofa-abc", {"metadata": item["metadata"]})])
        # a second put adds its part and keeps the earlier one
        put(store, item, "implement", "k1", "notes", "kept")
        entry = item["metadata"]["sofa"]["step_carry"]["implement"]
        self.assertEqual(entry["parts"],
                         {"summary": "x" * 4000, "notes": "kept"})
        self.assertEqual(store.updates[1],
                         ("sofa-abc", {"metadata": item["metadata"]}))


class CompleteTests(unittest.TestCase):
    def test_complete_true_when_every_expected_part_present(self):
        entry = _entry("k1", {"summary": "s", "notes": "n"})
        sofa_meta = _sofa_meta("implement", entry)
        self.assertTrue(complete(sofa_meta, "implement", "k1",
                                 ["summary", "notes"]))
        self.assertFalse(complete(sofa_meta, "implement", "k1",
                                  ["summary", "posted"]))
