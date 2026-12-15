"""Sensor for review finding F2: decision-record writes serialize on a dedicated lock.

``decide``/``tick`` and the close-time unwind both read-modify-write the waiter and gate
records, and ``Store.close`` cannot take the writer flock (it is also called from inside
``writer(store)``, and flock is not re-entrant). Both sides take ``.sofa/decisions.lock``
instead. These cases pin that lock: exclusive across threads, re-entrant in one thread.
"""

import tempfile
import threading
import unittest

from sofa.decisions import _decision_lock
from sofa.storage import Store


class DecisionLockTest(unittest.TestCase):
    """F2 acceptance sensor: the decision lock is a real, re-entrant mutual exclusion."""

    def test_lock_is_reentrant_in_one_thread(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            with _decision_lock(store):
                with _decision_lock(store):
                    pass

    def test_lock_is_exclusive_across_threads(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(workspace)
            acquired = threading.Event()
            finished = threading.Event()

            def worker():
                with _decision_lock(store):
                    acquired.set()
                finished.set()

            with _decision_lock(store):
                thread = threading.Thread(target=worker)
                thread.start()
                self.assertFalse(acquired.wait(0.2), "a second holder acquired the decision lock")
            thread.join(5)
            self.assertTrue(finished.is_set(), "the waiting holder did not acquire the lock after release")


if __name__ == "__main__":
    unittest.main()
