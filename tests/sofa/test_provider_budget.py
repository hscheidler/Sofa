"""The budget is read from the provider (OpenRouter), not counted locally."""

import io
import json
import tempfile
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
    def read(self, payload, credits=None):
        def urlopen(request, timeout=10):
            if request.full_url == provider_budget.CREDITS_URL:
                if credits is None:
                    raise OSError("no credits response")
                return _Response(json.dumps(credits).encode())
            return _Response(json.dumps(payload).encode())
        with patch.object(provider_budget.urllib.request, "urlopen", side_effect=urlopen):
            return provider_budget.remaining("sk-or-test")

    def test_reads_the_effective_budget(self):
        got = self.read(BUDGETED)
        self.assertEqual((got["provider"], got["remaining_usd"], got["limit_usd"], got["spend_usd"]),
                         ("openrouter", 30.2, 50, 19.8))

    def test_falls_back_to_limit_remaining_without_a_budget_entry(self):
        self.assertEqual(self.read({"data": {"limit": 50, "limit_remaining": 30.2, "usage": 19.8}})
                         ["remaining_usd"], 30.2)

    def test_key_without_a_limit_uses_account_credits(self):
        got = self.read({"data": {"limit": None, "limit_remaining": None, "usage": 140.16}},
                        {"data": {"total_credits": 160, "total_usage": 140.16}})
        self.assertEqual((got["provider"], got["remaining_usd"], got["limit_usd"], got["spend_usd"]),
                         ("openrouter", 19.84, 160, 140.16))

    def test_account_credits_never_report_negative_remaining(self):
        got = self.read({"data": {"usage": 200.0}},
                        {"data": {"total_credits": 160, "total_usage": 200.0}})
        self.assertEqual(got["remaining_usd"], 0.0)

    def test_an_unlimited_account_reports_none(self):
        self.assertIsNone(self.read({"data": {"usage": 1.0}}, {"data": {}})["remaining_usd"])

    def test_an_unreadable_budget_is_refused(self):
        with patch.object(provider_budget.urllib.request, "urlopen", side_effect=OSError("no route")):
            with self.assertRaisesRegex(Refused, "cannot read the OpenRouter budget"):
                provider_budget.remaining("sk-or-test")


class StartupRefreshTests(unittest.TestCase):
    def test_refresh_caches_the_provider_budget_at_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(provider_budget, "from_gateway",
                              return_value={"provider": "openrouter", "remaining_usd": 19.84,
                                            "limit_usd": 160, "spend_usd": 140.16}):
                budget = provider_budget.refresh(tmp)
            self.assertEqual(budget["remaining_usd"], 19.84)
            cached = provider_budget.cached(tmp)
            self.assertEqual({key: cached[key] for key in ("provider", "remaining_usd",
                                                            "limit_usd", "spend_usd")}, budget)
            self.assertIn("at", cached)

    def test_refresh_is_best_effort_when_the_gateway_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(provider_budget, "from_gateway", side_effect=Refused("no gateway")):
                self.assertIsNone(provider_budget.refresh(tmp))
            self.assertIsNone(provider_budget.cached(tmp))


class IntervalTests(unittest.TestCase):
    """The read cadence follows the predicted time left: closer to empty, read more often."""

    def test_the_interval_follows_the_predicted_time_left(self):
        # A rate of 0.01 USD/s, so time left = remaining / 0.01.
        self.assertEqual(provider_budget.interval(2000.0, (2001.0, 0.0), now=100.0),
                         provider_budget.MAX_INTERVAL)   # ~55 h left
        self.assertEqual(provider_budget.interval(500.0, (501.0, 0.0), now=100.0),
                         provider_budget.MID_INTERVAL)   # ~14 h left
        self.assertEqual(provider_budget.interval(30.0, (31.0, 0.0), now=100.0),
                         provider_budget.MIN_INTERVAL)   # ~50 min left

    def test_no_usable_rate_polls_at_the_slow_end(self):
        self.assertEqual(provider_budget.interval(30.0, None, now=1.0), provider_budget.MAX_INTERVAL)
        self.assertEqual(provider_budget.interval(30.0, (30.0, 0.0), now=100.0),  # no change yet
                         provider_budget.MAX_INTERVAL)
        self.assertEqual(provider_budget.interval(None, (30.0, 0.0), now=100.0), provider_budget.MAX_INTERVAL)


if __name__ == "__main__":
    unittest.main()
