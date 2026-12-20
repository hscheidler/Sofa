"""Guards for the dispatch decomposition (criterion c1, task sofa-52ee7b71805f02da6c98c3e01dc27f40).

Pins the promised post-change surface: a typed ``DispatchRequest`` constructible
without the 17 positional/keyword arguments the old ``dispatch`` required, and a
``dispatch`` coordinator whose own signature is narrower than those 17 parameters.
At the protection base both cases fail (the type does not exist, the signature is
still 17); after the extraction both must pass.
"""

import inspect
import unittest


class _EmptyStore:
    """Only the queue read: no ready rows, so dispatch reaches its no-candidate return."""

    def step_ready(self, queue, **selector):
        return []


class _NullLedger:
    """A ledger that admits nothing: the candidate set records as no run at all."""

    def admit(self, candidates):
        return None


class DispatchRequestSurface(unittest.TestCase):
    def test_dispatch_request_constructs_without_the_17_arguments(self):
        from sofa import runner

        request_type = getattr(runner, "DispatchRequest", None)
        self.assertIsNotNone(
            request_type,
            "sofa.runner must expose a typed DispatchRequest",
        )
        self.assertIsInstance(
            request_type,
            type,
            "DispatchRequest must be a type, not a factory function",
        )
        # No 17 positional/keyword arguments: constructing the request must not
        # re-create the wide call surface the extraction removes.
        request = request_type()
        self.assertIsNotNone(request)

    def _bundle(self, route):
        return {"queue": "ready-for-implementation", "step": "separate-defects",
                "source_path": "internal", "routes": [route]}

    def test_dispatch_accepts_an_explicit_request(self):
        # The mode the extraction exists for must run, not just construct: an empty queue returns None
        # through request -> validate -> select -> admit.
        from sofa import runner

        route = {"provider": "strata", "model": "m"}
        request = runner.DispatchRequest(routes=[route], output_cap=8)
        self.assertIsNone(
            runner.dispatch(_NullLedger(), _EmptyStore(), None, None, self._bundle(route), request=request),
            "an empty queue must return None through the explicit-request entry",
        )

    def test_request_and_keywords_is_refused(self):
        from sofa import runner

        with self.assertRaises(ValueError) as caught:
            runner.dispatch(None, None, None, None, {}, request=runner.DispatchRequest(), routes=[])
        self.assertEqual(str(caught.exception),
                         "pass a DispatchRequest or dispatch keyword arguments, not both")

    def test_non_request_is_refused(self):
        from sofa import runner

        with self.assertRaises(ValueError) as caught:
            runner.dispatch(None, None, None, None, {}, request="not-a-request")
        self.assertEqual(str(caught.exception), "request must be a DispatchRequest")

    def test_dispatch_signature_no_longer_takes_17_arguments(self):
        from sofa import runner

        parameters = inspect.signature(runner.dispatch).parameters
        self.assertLess(
            len(parameters),
            17,
            "dispatch must take a request object plus explicit collaborators, "
            "not the 17 positional/keyword parameters of the pre-extraction coordinator",
        )
