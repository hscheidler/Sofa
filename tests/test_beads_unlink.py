"""Regression guards for dependency-edge removal in the Beads adapter.

Carries done criterion `edge-removal-available` and the boundary promise that
the existing required-capability set stays valid. The transport is a spy, so
these run in the plain unit discovery without a Beads service. The two unlink
guards are red (explicit failure naming the criterion) until the adapter
implements the removal; they are the sensors the implementation turns green.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sofa.beads import Beads

BASE_CAPABILITIES = ("issues.create", "issues.get", "issues.claimNext",
                     "dependencies.add", "dependencies.list", "memories.get")


class _Spy:
    """In-memory transport: records HTTP requests and native bd calls."""

    def __init__(self, capabilities, workspace):
        self.capabilities = list(capabilities)
        self.requests = []
        self.natives = []
        self._workspace = workspace

    def request(self, method, path, body=None, **query):
        self.requests.append({"method": method, "path": path, "body": body,
                              "query": dict(query)})
        if (method, path) == ("GET", "context"):
            return {"beads_dir": str(self._workspace / ".beads"),
                    "capabilities": self.capabilities}
        return {}

    def native(self, *args):
        self.natives.append(list(args))
        return "{}"


class RemovalGuard(unittest.TestCase):
    """Guards around the dependency-edge operations of sofa.beads.Beads."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.spy = _Spy([], Path(self._tmp.name))
        for name in ("request", "native"):
            patcher = mock.patch.object(Beads, name, getattr(self.spy, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def _beads(self, capabilities):
        self.spy.capabilities = list(capabilities)
        return Beads("http://127.0.0.1:8311", "unused-token", self._tmp.name)

    def _http_calls(self, spy):
        return [r for r in spy.requests
                if (r["method"], r["path"]) != ("GET", "context")]

    def test_construction_requires_each_documented_operation(self):
        # Boundary promise: the existing required-capability set may not lose
        # an operation. A server missing any documented operation is refused.
        for dropped in BASE_CAPABILITIES:
            with self.subTest(operation=dropped):
                with self.assertRaises(ValueError):
                    self._beads([c for c in BASE_CAPABILITIES if c != dropped])
        with self.assertRaises(ValueError):
            self._beads([])

    def test_link_adds_exactly_the_named_edge(self):
        # The re-point reuses link(); the add side must keep the edge triple.
        beads = self._beads([*BASE_CAPABILITIES, "dependencies.remove"])
        beads.link("sofa-s", "sofa-x", "blocks")
        calls = self._http_calls(self.spy)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["path"], "dependencies:add")
        self.assertEqual(calls[0]["body"],
                         {"actor": "sofa",
                          "edges": [{"issue_id": "sofa-s", "depends_on_id": "sofa-x",
                                     "type": "blocks"}]})

    def test_unlink_removes_exactly_the_named_edge(self):
        # Criterion edge-removal-available: a wrong unlink that no-ops (the
        # item forbids silent history) or that swaps the endpoints must fail.
        beads = self._beads([*BASE_CAPABILITIES, "dependencies.remove"])
        self.assertTrue(hasattr(beads, "unlink"),
                        "Beads.unlink is missing: criterion edge-removal-available")
        beads.unlink("sofa-s", "sofa-x", "blocks")
        calls = self._http_calls(self.spy)
        self.assertEqual(len(calls) + len(self.spy.natives), 1)
        if calls:
            self.assertIn("remove", calls[0]["path"])
            body = calls[0]["body"]
            edges = body.get("edges") if isinstance(body, dict) else None
            if edges is not None:
                self.assertIn({"issue_id": "sofa-s", "depends_on_id": "sofa-x",
                               "type": "blocks"}, edges)
            else:
                flat = json.dumps({"body": body, "query": calls[0]["query"]})
                for field in ("sofa-s", "sofa-x", "blocks"):
                    self.assertIn(field, flat)
        else:
            self.assertEqual(self.spy.natives[0][:2], ["dep", "remove"])
            for field in ("sofa-s", "sofa-x", "blocks"):
                self.assertIn(field, self.spy.natives[0])

    def test_construction_rejects_a_server_without_the_called_removal(self):
        # Criterion edge-removal-available: an HTTP removal must be a validated
        # requirement at construction, never an unguarded call.
        beads = self._beads([*BASE_CAPABILITIES, "dependencies.remove"])
        self.assertTrue(hasattr(beads, "unlink"),
                        "Beads.unlink is missing: criterion edge-removal-available")
        beads.unlink("sofa-s", "sofa-x", "blocks")
        calls = self._http_calls(self.spy)
        if calls:
            with self.assertRaises(ValueError):
                self._beads(BASE_CAPABILITIES)
        else:
            self.assertEqual(self.spy.natives[0][:2], ["dep", "remove"])


if __name__ == "__main__":
    unittest.main()
