"""Acceptance guards for the service_health probe helper (sofa-e88eee6542fb8bcffdff83805ea608a4).

Written before the helper exists (acceptance tests pre-implementation, high
risk): each case carries one done criterion and is red until service_health
lands, so `implement` is measured against them. Faults are injected at
gateway.build_opener, the lowest seam local_json uses, so the cases also pin
the gateway.py:80-101 fault classification the probe must surface, not raise.
"""

import inspect
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError

from sofa import gateway
from sofa import project_config

BASE = "http://127.0.0.1:4100/v1"


class FakeResponse:
    """Just the response surface local_json touches."""

    def __init__(self, status=200, body=b""):
        self.status = status
        self.headers = {}
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class FakeOpener:
    """Replays one canned result and records every call it receives."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def open(self, request, timeout=None):
        self.calls.append((request, timeout))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def opened(opener):
    return mock.patch.object(gateway, "build_opener", lambda *args, **kwargs: opener)


class ServiceHealthAcceptance(unittest.TestCase):
    """One case per done criterion; each names the wrong change it must catch."""

    def test_c1_healthy_200_returns_ok_with_endpoint_and_no_error(self):
        # Wrong change: a healthy gateway is reported down (e.g. local_json
        # refuses a non-empty successful body, gateway.py:91), or the success
        # shape grows an error/remedy or carries a wrong endpoint.
        for body in (b'{"data":[{"id":"m"}]}', b'{"hello":"world"}'):
            with self.subTest(body=body):
                opener = FakeOpener(FakeResponse(200, body))
                with opened(opener):
                    result = project_config.service_health(BASE)
                self.assertEqual(result, {"ok": True, "endpoint": BASE})

    def test_c2_nonlocal_base_refused_as_a_result_not_an_exception(self):
        # Wrong change: the _local_v1_models_url guard is dropped (or its
        # ValueError escapes the probe), so a remote or portless base is
        # probed or raises instead of ok False with a remedy.
        opener = FakeOpener(FakeResponse(200, b'{"data":[]}'))
        with opened(opener):
            for base in ("https://remote.example/v1", "http://127.0.0.1/v1"):
                with self.subTest(base=base):
                    result = project_config.service_health(base)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["endpoint"], base.rstrip("/"))
                    self.assertTrue(result["error"])
                    self.assertTrue(result["remedy"])

    def test_c3_connection_refused_keeps_the_oserror_text(self):
        # Wrong change: transport faults are collapsed into a generic refusal
        # (or the (OSError, URLError) clause is missing), so the reason text
        # the operator needs is lost or the probe raises.
        opener = FakeOpener(URLError(ConnectionRefusedError("Connection refused")))
        with opened(opener):
            result = project_config.service_health(BASE)
        self.assertFalse(result["ok"])
        self.assertIn("Connection refused", result["error"])
        self.assertTrue(result["remedy"])

    def test_c4_http_500_reported_as_a_result_not_an_exception(self):
        # Wrong change: HTTPError escapes the probe, or local_json stops
        # re-raising it (gateway.py:96-101) so a failing gateway looks healthy.
        opener = FakeOpener(HTTPError(BASE + "/models", 500, "Internal Server Error", None, None))
        with opened(opener):
            result = project_config.service_health(BASE)
        self.assertFalse(result["ok"])
        self.assertIn("500", result["error"])
        self.assertTrue(result["remedy"])

    def test_c5_empty_and_nonjson_bodies_surface_the_refusal(self):
        # Wrong change: local_json stops refusing an empty or non-JSON 200 body
        # (gateway.py:91,95) and the probe calls a broken gateway healthy, or
        # the probe drops the refusal text.
        for body, needle in ((b"", "empty response"), (b"<html>gateway crash page</html>", "non-JSON")):
            with self.subTest(body=body):
                opener = FakeOpener(FakeResponse(200, body))
                with opened(opener):
                    result = project_config.service_health(BASE)
                self.assertFalse(result["ok"])
                self.assertIn(needle, result["error"])
                self.assertTrue(result["remedy"])

    def test_c6_probe_hits_the_models_url_with_default_and_overridden_timeout(self):
        # Wrong change: the probe builds the wrong request URL
        # (project_config.py:148-151) or hardcodes a timeout instead of
        # passing the caller's override.
        opener = FakeOpener(FakeResponse(200, b'{"data":[]}'))
        with opened(opener):
            project_config.service_health(BASE)
            project_config.service_health(BASE, timeout=30)
        self.assertEqual([timeout for _, timeout in opener.calls], [10, 30])
        self.assertEqual(opener.calls[0][0].full_url, BASE + "/models")
        self.assertEqual(opener.calls[1][0].full_url, BASE + "/models")

    def test_c9_model_inventory_untouched_and_probe_never_raises(self):
        # C9: implement adds service_health beside model_inventory; the
        # inventory read keeps its text and signature, and no fetch fault
        # class raises out of the probe. The gateway import already exists at
        # project_config.py:13, so a new import cycle would fail this module's
        # own import and every case here (indirect guard, noted as weakest).
        source = inspect.getsource(project_config.model_inventory)
        self.assertIn("def model_inventory(base, *, headers=None):", source)
        self.assertIn("local_json(_local_v1_models_url(base), headers or {}, None, 10)", source)
        faults = [FakeOpener(FakeResponse(200, b"")),
                  FakeOpener(HTTPError(BASE + "/models", 500, "Internal Server Error", None, None)),
                  FakeOpener(URLError(ConnectionRefusedError("Connection refused")))]
        for opener in faults:
            with self.subTest(fault=type(opener.result).__name__):
                with opened(opener):
                    result = project_config.service_health(BASE)
                self.assertFalse(result["ok"])
        self.assertEqual(project_config.service_health("https://remote.example/v1")["ok"], False)
