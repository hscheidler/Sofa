"""Guard: service_health reports timeout faults instead of raising.

The acceptance set in tests/sofa/test_service_health.py (C1-C6, C9) and the
HTTPException sibling cover refused, HTTP-error, connection and http.client
faults, but no timeout: a gateway that accepts the connection and stalls, or a
URLError wrapping a TimeoutError, is reported only because TimeoutError is an
OSError subclass named in the probe's except tuple
(src/sofa/project_config.py:305). This sibling closes that gap and pins the
transport-fault remedy branch (src/sofa/project_config.py:318-320) at
gateway.build_opener, the seam local_json uses (src/sofa/gateway.py:99-101).
"""

import unittest
from unittest import mock
from urllib.error import URLError

from sofa import gateway, project_config

BASE = "http://127.0.0.1:4100/v1"


class FaultOpener:
    """Raises the injected timeout fault where local_json calls open()."""

    def __init__(self, fault):
        self.fault = fault

    def open(self, request, timeout=None):
        raise self.fault


class ServiceHealthTimeoutGuard(unittest.TestCase):
    def test_timeout_faults_are_reported_not_raised(self):
        # Wrong change: the except tuple at src/sofa/project_config.py:305
        # narrows (drops OSError, the name that catches a raw TimeoutError) or
        # an explicit TimeoutError clause re-raises, so a stalled gateway
        # escapes the probe as a traceback instead of an ok False report; or
        # the else branch at src/sofa/project_config.py:318-320 stops telling
        # the operator to start the model server.
        for fault in (TimeoutError("timed out"),
                      URLError(TimeoutError("timed out"))):
            with self.subTest(fault=type(fault).__name__):
                with mock.patch.object(gateway, "build_opener",
                                       lambda *a, **k: FaultOpener(fault)):
                    result = project_config.service_health(BASE)
                self.assertFalse(result["ok"])
                self.assertEqual(result["endpoint"], BASE)
                self.assertIn("timed out", result["error"])
                remedy = result["remedy"]
                self.assertTrue(remedy)
                self.assertTrue(remedy.startswith("start the model server at"))
                # The remedy must name the endpoint the caller passed, not a
                # generic hint: a copy-paste base in the else branch
                # (project_config.py:318-320) would send the operator to the
                # wrong port.
                self.assertIn(BASE, remedy)
