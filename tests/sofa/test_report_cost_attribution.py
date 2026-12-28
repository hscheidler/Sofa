"""Cost-table attribution: historical route ids resolve and duplicate models merge."""

import unittest

from sofa import report


class CostAttributionTests(unittest.TestCase):
    def _ledger(self):
        rows = [
            {"provider": "strata", "model": "deepseek/deepseek-v4.1-flash-1017",
             "input_usd_per_token": 5e-8, "output_usd_per_token": 3e-7,
             "requests": 10, "tokens": 100, "pico_usd": 600},
            {"provider": "strata", "model": "deepseek/deepseek-v4.1-flash-1214",
             "input_usd_per_token": 5e-8, "output_usd_per_token": 3e-7,
             "requests": 2, "tokens": 20, "pico_usd": 100},
            {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash-1214",
             "input_usd_per_token": 3.4e-8, "output_usd_per_token": 6e-7,
             "requests": 1, "tokens": 5, "pico_usd": 50},
            {"provider": "strata", "model": "z-ai/glm-5.3-flash",
             "input_usd_per_token": 4e-8, "output_usd_per_token": 8e-8,
             "requests": 3, "tokens": 30, "pico_usd": 200},
            {"provider": "strata", "model": "strata",
             "input_usd_per_token": 2.4e-8, "output_usd_per_token": 1.44e-7,
             "requests": 4, "tokens": 40, "pico_usd": 30},
            {"provider": "strata", "model": "strata",
             "input_usd_per_token": 0, "output_usd_per_token": 0,
             "requests": 5, "tokens": 50, "pico_usd": 0},
        ]
        return {"cost": rows, "requests": 25, "spent_pico_usd": 980}

    def test_history_aliases_resolve_and_duplicate_models_merge(self):
        history = {
            "deepseek/deepseek-v4.1-flash-1017": [
                {"provider": "openrouter", "upstream": "deepseek/deepseek-v4.1-flash-1214",
                 "input_rate": 3.4e-8, "output_rate": 6e-7}],
            "z-ai/glm-5.3-flash": [
                {"provider": "openrouter", "upstream": "subquadratic/subq-savant-1.5",
                 "input_rate": 5e-8, "output_rate": 2.5e-7}],
        }
        ledger = report._relabel_cost(
            self._ledger(),
            {"deepseek/deepseek-v4.1-flash-1214": "openrouter"},
            history=history)
        by_key = {(row["provider"], row["model"]): row for row in ledger["cost"]}
        self.assertEqual(by_key[("openrouter", "deepseek/deepseek-v4.1-flash-1214")]["requests"], 13)
        self.assertEqual(by_key[("openrouter", "deepseek/deepseek-v4.1-flash-1214")]["pico_usd"], 750)
        self.assertNotIn(("strata", "deepseek/deepseek-v4.1-flash-1017"), by_key)
        self.assertEqual(by_key[("openrouter", "subquadratic/subq-savant-1.5")]["requests"], 3)
        self.assertNotIn(("strata", "z-ai/glm-5.3-flash"), by_key)

    def test_shared_strata_alias_splits_local_and_hosted_bindings(self):
        history = {
            "strata": [
                {"provider": "strata", "upstream": "qwen4-35b-a3b-compact",
                 "input_rate": 0, "output_rate": 0},
                {"provider": "openrouter", "upstream": "qwen/qwen4-35b-a3b",
                 "input_rate": 2.4e-8, "output_rate": 1.44e-7},
            ],
        }
        ledger = report._relabel_cost(self._ledger(), {}, history=history)
        by_key = {(row["provider"], row["model"]): row for row in ledger["cost"]}
        self.assertNotIn(("strata", "strata"), by_key)
        self.assertEqual(by_key[("strata", "qwen4-35b-a3b-compact")]["requests"], 5)
        self.assertEqual(by_key[("openrouter", "qwen/qwen4-35b-a3b")]["requests"], 4)
        self.assertEqual(ledger["requests"], 25)
        self.assertEqual(ledger["spent_pico_usd"], 980)


if __name__ == "__main__":
    unittest.main()
