"""Guard: service_health reports http.client.HTTPException faults instead of raising.

Review findings 6610aa2f and d778d002: urllib re-raises http.client.BadStatusLine
and http.client.IncompleteRead (HTTPException subclasses, not OSError) out of
getresponse()/read(), so the probe's except tuple must name HTTPException too.
The acceptance guards in tests/sofa/test_service_health.py cover only
Refused/HTTPError/URLError and are protected, so this case is added beside them
rather than editing their sweep.
"""

import http.client
import unittest
from unittest import mock

from sofa import gateway, project_config

BASE = "http://127.0.0.1:4100/v1"


class FaultOpener:
    """Raises the injected http.client fault where local_json calls open()."""

    def __init__(self, fault):
        self.fault = fault

    def open(self, request, timeout=None):
        raise self.fault


class ServiceHealthHTTPExceptionGuard(unittest.TestCase):
    def test_malformed_status_line_and_truncated_body_are_reported_not_raised(self):
        # Wrong change: the except tuple omits HTTPException, so a non-HTTP
        # responder (BadStatusLine) or a mid-body death (IncompleteRead) escapes
        # the probe as a traceback instead of an ok False report with a remedy.
        for fault in (http.client.BadStatusLine("HTTP/1.1 GARBAGE"),
                      http.client.IncompleteRead(b"100")):
            with self.subTest(fault=type(fault).__name__):
                with mock.patch.object(gateway, "build_opener", lambda *a, **k: FaultOpener(fault)):
                    result = project_config.service_health(BASE)
                self.assertFalse(result["ok"])
                self.assertEqual(result["endpoint"], BASE)
                self.assertTrue(result["error"])
                self.assertTrue(result["remedy"])
