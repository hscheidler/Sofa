"""The budget is read from the provider (OpenRouter), not counted locally."""

import io
import json
import unittest
from unittest.mock import patch

from diwan import Refused
from sofa import provider_budget

BUDGETED = {"data": {"limit": 50, "limit_remaining": 30.2, "usage": 19.8,
                     "budgets": [{"scope": "key_limit", "limit_usd": 50, "spend_usd": 19.8,
                                  "remaining_usd": 30.2}],
                     "effective_budget": {"limit_usd": 50, "spend_usd": 19.8, "remaining_usd": 30.2}}}


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class RemainingTests(unittest.TestCase):
    def read(self, payload):
        body = _Response(json.dumps(payload).encode())
        with patch.object(provider_budget.urllib.request, "urlopen", return_value=body):
            return provider_budget.remaining("sk-or-test")

    def test_reads_the_effective_budget(self):
        got = self.read(BUDGETED)
        self.assertEqual((got["provider"], got["remaining_usd"], got["limit_usd"], got["spend_usd"]),
                         ("openrouter", 30.2, 50, 19.8))

    def test_falls_back_to_limit_remaining_without_a_budget_entry(self):
        self.assertEqual(self.read({"data": {"limit": 50, "limit_remaining": 30.2, "usage": 19.8}})
                         ["remaining_usd"], 30.2)

    def test_an_unlimited_key_reports_none(self):
        self.assertIsNone(self.read({"data": {"usage": 1.0}})["remaining_usd"])

    def test_an_unreadable_budget_is_refused(self):
        with patch.object(provider_budget.urllib.request, "urlopen", side_effect=OSError("no route")):
            with self.assertRaisesRegex(Refused, "cannot read the OpenRouter budget"):
                provider_budget.remaining("sk-or-test")


if __name__ == "__main__":
    unittest.main()
