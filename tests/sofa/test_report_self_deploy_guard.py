"""Regression guard for the self-deploy report contract (criterion C9).

report.build must read deploy.json from log_dir through deploy.read_state and
expose it as the report dict's self_deploy entry; report.render must print
``self deploy: none`` when the state is empty and
``self deploy: N pending, running r (target t)`` otherwise. The build
signature (store, ledger_path, log_dir, project) is pinned too.

Written before the feature exists: it fails until implement adds the wiring,
and the declared mutation (empty marker swapped for a fabricated count) must
make it fail.
"""

import tempfile
import unittest
from unittest import mock

from sofa import report


def _build_with_state(state):
    """Run report.build with deploy.read_state stubbed to `state`."""
    store = mock.Mock()
    store.workspace = tempfile.mkdtemp()
    store.list.return_value = []
    store.ready.return_value = []
    # Patch both binding styles: `deploy.read_state` on the module and a
    # `from .deploy import read_state` rebind. create=True covers the base
    # revision where neither name exists on sofa.report yet.
    with mock.patch("sofa.deploy.read_state", return_value=state, create=True), \
            mock.patch("sofa.report.read_state", return_value=state, create=True):
        return report.build(store, "/nonexistent/ledger.sqlite3",
                            "/nonexistent/logs", "proj")


class SelfDeployReportGuard(unittest.TestCase):
    def test_build_reads_deploy_json_and_render_prints_the_self_deploy_line(self):
        data = _build_with_state(None)
        self.assertEqual(data["self_deploy"], None)
        self.assertIn("self deploy: none", report.render(data))

        state = {"pending": 2, "running": "rebuild", "target": "abc123"}
        data = _build_with_state(state)
        self.assertEqual(data["self_deploy"], state)
        self.assertIn(
            "self deploy: 2 pending, running rebuild (target abc123)",
            report.render(data))
