"""Guards for the dispatch decomposition (criterion c1, task sofa-52ee7b71805f02da6c98c3e01dc27f40).

Pins the promised post-change surface: a typed ``DispatchRequest`` constructible
without the 17 positional/keyword arguments the old ``dispatch`` required, and a
``dispatch`` coordinator whose own signature is narrower than those 17 parameters.
At the protection base both cases fail (the type does not exist, the signature is
still 17); after the extraction both must pass.
"""

import inspect
import unittest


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

    def test_dispatch_signature_no_longer_takes_17_arguments(self):
        from sofa import runner

        parameters = inspect.signature(runner.dispatch).parameters
        self.assertLess(
            len(parameters),
            17,
            "dispatch must take a request object plus explicit collaborators, "
            "not the 17 positional/keyword parameters of the pre-extraction coordinator",
        )
