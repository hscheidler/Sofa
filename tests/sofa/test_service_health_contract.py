"""Signature and argument-forwarding guards for service_health (task sofa-1e28bbc50c8e9f22860f8d286c4324a8).

The acceptance cases in tests/sofa/test_service_health.py pin C1-C6 results.
None of them pins the call contract the operator answer fixed:
service_health(base, *, headers=None, timeout=10).  Moving `headers` to a
positional parameter or renaming the keyword would keep every C1-C6 case green
while breaking a caller that passes headers by keyword, so this module extends
the coverage instead of editing the protected acceptance file.
"""

import inspect
import unittest
from unittest import mock

from sofa import project_config

BASE = "http://127.0.0.1:4100/v1"


class ServiceHealthSignatureTests(unittest.TestCase):
    def test_header_and_timeout_keywords_match_the_published_call(self):
        params = inspect.signature(project_config.service_health).parameters
        self.assertEqual(list(params), ["base", "headers", "timeout"])
        self.assertEqual(params["headers"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(params["timeout"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(params["headers"].default)
        self.assertEqual(params["timeout"].default, 10)

    def test_caller_headers_reach_the_gateway_request(self):
        # C6 pins the URL and the timeout; the third input a caller can vary is
        # headers, and a probe that silently drops them sends an unauthenticated
        # request that a gateway behind auth answers 401 to.
        calls = []

        def recorder(url, headers, payload, timeout):
            calls.append((url, headers, payload, timeout))
            return {"data": [{"id": "m"}]}, {}

        with mock.patch.object(project_config, "local_json", recorder):
            project_config.service_health(BASE, headers={"Authorization": "Bearer token"})
        self.assertEqual(calls[0][1], {"Authorization": "Bearer token"})


if __name__ == "__main__":
    unittest.main()
