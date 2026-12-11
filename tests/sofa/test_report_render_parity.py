"""Regression guard for C11-json-parity: render matches the relabelled ledger.

`sofa report --json` shows ledger.cost[*].provider as the upstream provider
(`openrouter`) for a known gateway alias, a local-alias row keeps the provider
the ledger recorded, and the text table render builds from the same build()
output shows the same providers. Render must not grow a second mapping table,
and the shared helper stays idempotent.
"""

import copy
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

from sofa import report


class _EmptyStore:
    """Minimal store: empty list and ready answers, so build() only shapes queues."""

    def list(self, **kw):
        return []

    def ready(self, **kw):
        return []


class RenderParityGuardTests(unittest.TestCase):
    """build() output, the rendered cost table and a second helper pass agree."""

    def _build_report(self):
        providers = {"gpt-x-alias": "openrouter"}
        requests = [
            ('{"provider": "strata", "model": "gpt-x-alias"}', 10, 20, 5.0),
            ('{"provider": "strata", "model": "strata-local-mini"}', 1, 2, 1.0),
        ]
        with tempfile.TemporaryDirectory() as temp:
            ledger_path = temp + "/ledger.db"
            con = sqlite3.connect(ledger_path)
            try:
                con.execute("CREATE TABLE runs (state TEXT)")
                con.execute("CREATE TABLE requests"
                            " (route TEXT, input INT, output INT, cost REAL)")
                con.executemany("INSERT INTO requests VALUES (?, ?, ?, ?)", requests)
                con.commit()
            finally:
                con.close()
            with mock.patch.object(report, "_upstream_providers",
                                   return_value=providers):
                data = report.build(_EmptyStore(), ledger_path, temp, "proj")
        return data, providers

    @staticmethod
    def _cost_table_rows(text):
        lines = text.splitlines()
        start = lines.index("COST BY PROVIDER / MODEL")
        return [re.split(r" {2,}", ln.strip()) for ln in lines[start + 3:]]

    def test_render_table_agrees_with_the_relabelled_ledger(self):
        data, providers = self._build_report()
        cost = data["ledger"]["cost"]
        # JSON side: known alias relabelled, local-alias row keeps "strata".
        self.assertEqual([row["provider"] for row in cost],
                         ["openrouter", "strata"])
        self.assertEqual([row["model"] for row in cost],
                         ["gpt-x-alias", "strata-local-mini"])
        text = report.render(data)
        parsed = self._cost_table_rows(text)
        # Text side: rendered rows are the relabelled ledger rows, not a second mapping.
        self.assertEqual(len(parsed), 3)
        self.assertEqual([[cells[0], cells[1]] for cells in parsed[:2]],
                         [[row["provider"], row["model"]] for row in cost])
        self.assertEqual([cells[2:] for cells in parsed[:2]],
                         [["1", "30", "$0.0000"], ["1", "3", "$0.0000"]])
        # Total row unchanged: same shape, summed requests, tokens and cost.
        self.assertEqual(parsed[2], ["Total", "2", "33", "$0.0000"])
        # Idempotence: a second pass of the shared helper over the ledger is a no-op.
        before = copy.deepcopy(cost)
        report._relabel_cost(data["ledger"], providers)
        self.assertEqual(data["ledger"]["cost"], before)
