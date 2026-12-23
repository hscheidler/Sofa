"""Regression guards for the closed_at write boundary (protect-tests step).

Store.update must refuse a set() that carries a malformed ``closed_at``:
diwan.Refused naming the field and repr(value), nothing persisted. Red
before the change lands; the implementing step may not edit this file.
Valid aware stamps must still persist verbatim (promised compatible path).
"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from diwan import Refused

from sofa.storage import Store


class ClosedAtWriteBoundary(unittest.TestCase):
    def _item(self, store):
        return store.create(title="Done", description="d", issue_type="chore")

    def test_update_must_not_persist_unparseable_closed_at(self):
        # Reproduction sensor: the defect was a closed row carrying an
        # unparseable closed_at that later crashed the dedupe pool projection.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            made = self._item(store)
            with self.assertRaises(Refused) as caught:
                store.update(made["id"], set={"closed_at": "not-a-timestamp"})
            self.assertIn("closed_at", str(caught.exception))
            self.assertIn(repr("not-a-timestamp"), str(caught.exception))
            self.assertIsNone(store.issue(made["id"])["closed_at"])
            closed = store.close(made["id"], "done")
            parsed = datetime.fromisoformat(closed["closed_at"].replace("Z", "+00:00"))
            self.assertIsNotNone(parsed.tzinfo)

    def test_update_refuses_a_non_timestamp_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            made = self._item(store)
            with self.assertRaises(Refused) as caught:
                store.update(made["id"], set={"closed_at": "not-a-timestamp"})
            self.assertIn("closed_at", str(caught.exception))
            self.assertIn(repr("not-a-timestamp"), str(caught.exception))
            self.assertIsNone(store.issue(made["id"])["closed_at"])

    def test_update_refuses_none_closed_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            made = self._item(store)
            with self.assertRaises(Refused):
                store.update(made["id"], set={"closed_at": None})
            self.assertIsNone(store.issue(made["id"])["closed_at"])

    def test_update_refuses_a_naive_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            made = self._item(store)
            with self.assertRaises(Refused):
                store.update(made["id"], set={"closed_at": "2026-12-15T00:00:00"})
            self.assertIsNone(store.issue(made["id"])["closed_at"])

    def test_update_persists_a_valid_aware_stamp_verbatim(self):
        # Promised compatible path: a valid aware stamp round-trips untouched.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            made = self._item(store)
            store.update(made["id"], set={"closed_at": "2026-12-15T00:00:00Z"})
            self.assertEqual(store.issue(made["id"])["closed_at"], "2026-12-15T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
