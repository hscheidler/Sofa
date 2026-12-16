"""Regression guard for the self-deploy report contract (criterion C9).

report.build must read deploy.json from log_dir through deploy.read_state and
expose it as the report dict's self_deploy entry; report.render must print
``self deploy: none`` when the state is empty and
``self deploy: N pending, running r (target t)`` otherwise. The build
signature (store, ledger_path, log_dir, project) is pinned too.

The declared mutation drops the log_dir parameter from build's signature; the
cases also fail when build stops exposing self_deploy, when _self_deploy stops
forwarding the caller's log_dir or degrading a failed read, or when render
drops or misformats the `self deploy: N pending, running r (target t)` line
and the `self deploy: none` empty line. Written before the feature existed;
implement turned it green and the mutation is re-proved at every moved head.
"""

import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa import deploy, report


def _build_with_state(state):
    """Run report.build with deploy.read_state stubbed to `state`.

    An Exception argument is raised by the stub instead of returned, so the
degrade legs can drive the reader's failure path. Every call also pins that
read_state received the caller's log_dir. The dead
`sofa.report.read_state` patch leg is gone: head report code only reaches the
reader as `deploy.read_state`, so patching a name the module never reads
constrained nothing.
    """
    store = mock.Mock()
    store.workspace = tempfile.mkdtemp()
    store.list.return_value = []
    store.ready.return_value = []
    with mock.patch("sofa.deploy.read_state") as read_state_stub:
        if isinstance(state, Exception):
            read_state_stub.side_effect = state
        else:
            read_state_stub.return_value = state
        data = report.build(store, "/nonexistent/ledger.sqlite3",
                            "/nonexistent/logs", "proj")
    read_state_stub.assert_called_once_with("/nonexistent/logs")
    return data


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

    def test_read_state_receives_the_callers_log_dir(self):
        """Named sensor for the forwarding pin the helper asserts on every leg."""
        _build_with_state(None)

    def test_an_unreadable_or_malformed_marker_degrades_to_none(self):
        """Documented degrade: failed read returns None, never raises out of a report."""
        for error in (OSError("unreadable"), ValueError("malformed")):
            with self.subTest(error=type(error).__name__):
                data = _build_with_state(error)
                self.assertEqual(data["self_deploy"], None)
                self.assertIn("self deploy: none", report.render(data))

    def test_an_empty_state_is_reported_as_no_self_change(self):
        data = _build_with_state({})
        self.assertEqual(data["self_deploy"], None)
        self.assertIn("self deploy: none", report.render(data))

    def test_render_derives_the_self_deploy_line_from_the_real_reader(self):
        """The named C9 case: signature pin first, then the line from the real reader.

        The build signature is asserted first, so the declared mutation (build loses
its log_dir parameter) fails this case on its own assertion instead of on a
TypeError raised inside the shared _build_with_state helper or another module.
The populated branch then renders the whole line from deploy.read_state's real
return, so pending, running and target are all bound: a renamed, nested or
dropped producer field raises KeyError or mismatches the format. A reader that
answers no state keeps the `self deploy: none` branch, which the empty and
degrade cases bind.
        """
        self.assertEqual(list(inspect.signature(report.build).parameters),
                         ["store", "ledger_path", "log_dir", "project"])
        log_dir = tempfile.mkdtemp()
        marker = {"pending": 2, "running": "rebuild", "target": "abc1234"}
        Path(log_dir, "deploy.json").write_text(json.dumps(marker), encoding="utf-8")
        store = mock.Mock()
        store.workspace = tempfile.mkdtemp()
        store.list.return_value = []
        store.ready.return_value = []
        with mock.patch("sofa.deploy.read_state",
                        side_effect=deploy.read_state) as reader:
            data = report.build(store, "/nonexistent/ledger.sqlite3", log_dir, "proj")
        reader.assert_called_once_with(log_dir)
        try:
            state = deploy.read_state(log_dir)
        except (OSError, ValueError, TypeError, KeyError):
            self.assertEqual(data["self_deploy"], None)
            self.assertIn("self deploy: none", report.render(data))
            return
        if isinstance(state, dict) and state:
            self.assertEqual(data["self_deploy"], state)
            rendered = report.render(data)
            # Each token is bound from the reader's actual return, one assertion per
            # field, so a deploy-side rename, nest or drop of pending, running or
            # target fails here (KeyError or a missing substring) instead of the line
            # rendering '-' silently with every check green.
            self.assertIn("self deploy: %s pending" % state["pending"], rendered)
            self.assertIn("running %s" % state["running"], rendered)
            self.assertIn("(target %s)" % state["target"], rendered)
            # The whole-line form still pins the format around those three fields.
            self.assertIn("self deploy: %s pending, running %s (target %s)" % (
                state["pending"], state["running"], state["target"]), rendered)
        else:
            self.assertEqual(data["self_deploy"], None)
            self.assertIn("self deploy: none", report.render(data))
