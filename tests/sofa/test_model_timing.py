"""Every shipped gateway alias declares a context window.

Planning and classification routes carry the alias's declared context window from
``config/models/planner-timing.json`` (requirement 455: the threshold depends on the model variation). A
shipped gateway alias with no entry makes every route on it refuse before the ledger admits the run. The
delivered "per-model context_tokens" task added the strict lookup but shipped only one alias, so the
``strata`` classifier route refused everything ("planner-timing.json needs a positive integer context_tokens
for strata") until the missing entries were added. This guard keeps the two shipped files in step: any alias
the catalog can route must declare its window.
"""
import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TIMING = ROOT / "config" / "models" / "planner-timing.json"
CATALOG = ROOT / "config" / "gateway"


def catalog_aliases():
    aliases = []
    for path in sorted(CATALOG.glob("*.yaml")):
        for row in yaml.safe_load(path.read_text())["model_list"]:
            aliases.append(row["model_name"])
    return aliases


class ModelTimingTests(unittest.TestCase):
    def test_every_shipped_gateway_alias_declares_a_context_window(self):
        timing = json.loads(TIMING.read_text())
        missing = [a for a in catalog_aliases()
                   if not isinstance((timing.get(a) or {}).get("context_tokens"), int)
                   or timing[a]["context_tokens"] <= 0]
        self.assertEqual(missing, [], "no positive context_tokens for %s in %s" % (missing, TIMING))

    def test_timing_entries_are_well_formed(self):
        for alias, entry in json.loads(TIMING.read_text()).items():
            self.assertIsInstance(entry.get("timeout"), int, alias)
            self.assertIsInstance(entry.get("final_answer_reserve_seconds"), int, alias)
            self.assertIsInstance(entry.get("context_tokens"), int, alias)
            self.assertGreater(entry["context_tokens"], 0, alias)

    def test_the_catalog_is_not_empty(self):
        # A silent glob miss (renamed folder, moved file) would make the guard above vacuous.
        self.assertTrue(catalog_aliases())


if __name__ == "__main__":
    unittest.main()
