"""A raised fault in one advance must not wedge the controller until a relaunch.

A transient OSError (ENODATA) once latched the controller unhealthy: it kept supervising its workers but
never dispatched again. The next tick retries, and the first advance that succeeds clears the error, so
the factory self-heals while a persistent fault still names what is wrong.
"""

import unittest

from sofa import controller


def bare():
    c = controller.Controller.__new__(controller.Controller)   # tick only needs error and an advance
    c.error = None
    return c


class ControllerTickTests(unittest.TestCase):
    def test_a_raised_fault_latches_then_recovers_on_the_next_success(self):
        c = bare()
        calls = []

        def advance(force):
            calls.append(force)
            if len(calls) == 1:
                raise OSError(61, "No data available")
        c.advance = advance
        self.assertEqual(c.tick(), ("controller.paused", "OSError: [Errno 61] No data available"))
        self.assertEqual(c.error, "OSError: [Errno 61] No data available")
        self.assertEqual(c.tick(), ("controller.recovered", "OSError: [Errno 61] No data available"))
        self.assertIsNone(c.error)
        self.assertIsNone(c.tick())                # a healthy tick reports no transition

    def test_the_same_fault_is_reported_once_not_every_tick(self):
        c = bare()

        def advance(force):
            raise ValueError("same fault")
        c.advance = advance
        self.assertEqual(c.tick(), ("controller.paused", "ValueError: same fault"))
        self.assertIsNone(c.tick())                # unchanged fault: no duplicate transition
        self.assertEqual(c.error, "ValueError: same fault")   # ...and it stays unhealthy
