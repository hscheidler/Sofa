"""An empty or non-JSON HTTP body must be named for what it is, so a caller retries rather than surfacing a bare
JSONDecodeError that reads like a code bug."""

import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from sofa import gateway
from diwan import Refused


class ResearchBudgetTests(unittest.TestCase):
    def test_a_slow_research_round_keeps_the_final_answer_reserve(self):
        # With 283 s of research time left and a 93 s longest round, one more round may take longer than the
        # reserve: the margin must stop research there and leave the time for the final JSON answer.
        self.assertEqual(gateway.research_margin(0), 180)
        self.assertEqual(gateway.research_margin(93), 4 * 93 + 30)
        self.assertLess(gateway.research_margin(93), 4 * 93 + 60)
        self.assertGreater(gateway.research_margin(93), gateway.research_margin(60))

    def test_a_binding_with_no_reserve_gets_a_fraction_of_the_step(self):
        # A stale or bare init writes final_answer_reserve_seconds 0; without a floor the loop never tells the
        # model to stop researching and it runs into the deadline with every round's evidence discarded. The
        # floor is at most the ceiling and never so large that the step cannot also afford one research margin.
        self.assertEqual(gateway.research_reserve(240, 600), 240)   # a declared reserve is kept verbatim
        self.assertEqual(gateway.research_reserve(0, 600), 240)     # 600//2 = 300 -> capped at the ceiling
        self.assertEqual(gateway.research_reserve(0, 450), 225)     # 450//2 = 225, room for the margin
        self.assertEqual(gateway.research_reserve(0, 300), 0)       # 300 <= 225 + 180: leave room to research
        self.assertEqual(gateway.research_reserve(0, 30), 0)        # a short step keeps its declared reserve
        self.assertEqual(gateway.research_reserve(0, 0), 0)


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body
        self.headers = {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Recording:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout=None):
        return self.response


def local_json_with(body, status=200, **kw):
    opener = Recording(FakeResponse(status, body))
    with patch.object(gateway, "build_opener", lambda *a, **k: opener):
        return gateway.local_json("http://127.0.0.1:1/x", {}, None, 5, **kw)


class Raising:
    def __init__(self, error):
        self.error = error

    def open(self, request, timeout=None):
        raise self.error


def local_json_raising(error):
    with patch.object(gateway, "build_opener", lambda *a, **k: Raising(error)):
        return gateway.local_json("http://127.0.0.1:1/x", {}, None, 5)


class GatewayLocalJsonTransportTests(unittest.TestCase):
    def test_http_error_is_reraised_so_the_caller_can_name_it(self):
        # service_health classifies an HTTPError as a gateway fault; that
        # classification rests on local_json re-raising it (gateway.py:96-101)
        # instead of folding it into a generic Refused the caller cannot read.
        error = HTTPError("http://127.0.0.1:1/x", 500, "Internal Server Error", None, None)
        with self.assertRaises(HTTPError) as caught:
            local_json_raising(error)
        self.assertEqual(caught.exception.code, 500)


class GatewayLocalJsonTests(unittest.TestCase):
    def test_empty_body_is_a_named_refusal(self):
        with self.assertRaises(Refused) as caught:
            local_json_with(b"")
        self.assertIn("empty response", str(caught.exception))

    def test_an_empty_200_is_accepted_when_the_caller_opts_in(self):
        # The forge merge API answers 200 with an empty body on success, so that caller opts in; every other
        # caller still treats an empty body as a named refusal.
        data, _headers = local_json_with(b"", allow_empty=True)
        self.assertEqual(data, {})

    def test_non_json_body_is_a_named_refusal(self):
        with self.assertRaises(Refused) as caught:
            local_json_with(b"<html>upstream error</html>")
        self.assertIn("non-JSON response", str(caught.exception))

    def test_valid_json_is_returned(self):
        data, _headers = local_json_with(b'{"a": 1}')
        self.assertEqual(data, {"a": 1})


if __name__ == "__main__":
    unittest.main()
