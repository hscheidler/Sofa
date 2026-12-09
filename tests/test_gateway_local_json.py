"""An empty or non-JSON HTTP body must be named for what it is, so a caller retries rather than surfacing a bare
JSONDecodeError that reads like a code bug."""

import unittest
from unittest.mock import patch

from sofa import gateway
from sofa.ledger import Refused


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


def local_json_with(body, status=200):
    opener = Recording(FakeResponse(status, body))
    with patch.object(gateway, "build_opener", lambda *a, **k: opener):
        return gateway.local_json("http://127.0.0.1:1/x", {}, None, 5)


class GatewayLocalJsonTests(unittest.TestCase):
    def test_empty_body_is_a_named_refusal(self):
        with self.assertRaises(Refused) as caught:
            local_json_with(b"")
        self.assertIn("empty response", str(caught.exception))

    def test_non_json_body_is_a_named_refusal(self):
        with self.assertRaises(Refused) as caught:
            local_json_with(b"<html>upstream error</html>")
        self.assertIn("non-JSON response", str(caught.exception))

    def test_valid_json_is_returned(self):
        data, _headers = local_json_with(b'{"a": 1}')
        self.assertEqual(data, {"a": 1})


if __name__ == "__main__":
    unittest.main()
