"""An empty or non-JSON HTTP body must be named for what it is, so a caller retries rather than surfacing a bare
JSONDecodeError that reads like a code bug."""

import unittest
from unittest.mock import patch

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


def local_json_with(body, status=200):
    opener = Recording(FakeResponse(status, body))
    with patch.object(gateway, "build_opener", lambda *a, **k: opener):
        return gateway.local_json("http://127.0.0.1:1/x", {}, None, 5)


class GatewayInFlightTests(unittest.TestCase):
    """in_flight asks the shared gateway how many requests are running; zero proves the slot is free."""

    def test_it_reads_the_backlog_count(self):
        with patch.object(gateway, "local_json", return_value=({"in_flight_requests": 0}, {})):
            self.assertEqual(gateway.in_flight("http://127.0.0.1:1", {}), 0)
        with patch.object(gateway, "local_json", return_value=({"in_flight_requests": 4}, {})):
            self.assertEqual(gateway.in_flight("http://127.0.0.1:1", {}), 4)

    def test_an_unreadable_or_malformed_gateway_is_none_not_zero(self):
        # None (unknown) must never be mistaken for 0 (idle), which would release a hold into a busy slot.
        with patch.object(gateway, "local_json", side_effect=OSError("refused")):
            self.assertIsNone(gateway.in_flight("http://127.0.0.1:1", {}))
        with patch.object(gateway, "local_json", return_value=({"in_flight_requests": "4"}, {})):
            self.assertIsNone(gateway.in_flight("http://127.0.0.1:1", {}))


class GatewayProbeTests(unittest.TestCase):
    def test_origin_strips_the_openai_root_and_keeps_headers(self):
        import json
        import tempfile
        from pathlib import Path

        from sofa import project_config
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "operator.json").write_text(json.dumps(
                {"base": "http://127.0.0.1:4123/v1", "gateway_headers": {"Authorization": "Bearer x"}}))
            with patch.object(project_config, "state_dir", return_value=repo):
                self.assertEqual(project_config.gateway_probe(repo),
                                 ("http://127.0.0.1:4123", {"Authorization": "Bearer x"}))

    def test_a_missing_binding_is_none(self):
        import tempfile
        from pathlib import Path

        from sofa import project_config
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(project_config, "state_dir", return_value=Path(tmp)):
                self.assertIsNone(project_config.gateway_probe(Path(tmp)))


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
