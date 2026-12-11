"""Sensor for C11-json-parity: render normalizes the cost rows it is given.

The parity guard in tests/test_report_render_parity.py renders build() output,
whose rows are already relabelled, so deleting render's own normalization there
leaves that guard green. This case feeds render a ledger whose rows still carry
the gateway route name ("strata") and asserts the table shows the upstream
provider the catalog names ("openrouter"), while an alias the catalog does not
know keeps the provider the ledger recorded. Deleting render's normalization
fails this case. The caller's rows are left untouched: render copies first.
"""

import re
import unittest
from unittest import mock

from sofa import report


def _data():
    """A minimal report payload whose cost rows still carry the recorded provider."""
    return {
        "project": "proj", "date": "1/1/2026",
        "incoming": 0, "backlog": 0, "completed": 0, "tasks": 0, "tasks_completed": 0,
        "input_queues": {}, "outputs": {}, "parked": [],
        "internal": {"ready_for_implementation": 0, "claimable": None, "blocked": None,
                     "human_gate": 0, "reproduce": 0, "in_progress": 0, "failed_work": 0},
        "failed": {"transient": 0, "fatal": 0, "fatal_causes": []},
        "ledger": {"runs": {"done": 0, "failed": 0},
                   "cost": [{"provider": "strata", "model": "gpt-x-alias",
                             "requests": 1, "tokens": 7, "pico_usd": 0},
                            {"provider": "strata", "model": "strata-local-mini",
                             "requests": 1, "tokens": 3, "pico_usd": 0}],
                   "requests": 2, "spent_pico_usd": 0},
    }


def _cost_rows(text):
    lines = text.splitlines()
    start = lines.index("COST BY PROVIDER / MODEL")
    return [re.split(r" {2,}", ln.strip()) for ln in lines[start + 3:]]


class RenderNormalizesCostRowsTests(unittest.TestCase):
    """render() relabels rows itself, so direct render callers agree with --json."""

    def test_render_relabels_rows_that_still_carry_the_gateway_route(self):
        data = _data()
        providers = {"gpt-x-alias": "openrouter"}
        with mock.patch.object(report, "_upstream_providers", return_value=providers):
            text = report.render(data)
        rows = _cost_rows(text)
        self.assertEqual([(cells[0], cells[1]) for cells in rows[:2]],
                         [("openrouter", "gpt-x-alias"),
                          ("strata", "strata-local-mini")])
        # Column count and Total row shape unchanged by the normalization.
        self.assertEqual(len(rows[0]), 5)
        self.assertEqual(rows[2][0], "Total")
        # render never mutates its input: the caller's rows keep the recorded provider.
        self.assertEqual([row["provider"] for row in data["ledger"]["cost"]],
                         ["strata", "strata"])
