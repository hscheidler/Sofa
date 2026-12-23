"""Guards for the dispatch decomposition (criterion c1, task sofa-52ee7b71805f02da6c98c3e01dc27f40).

Pins the promised post-change surface: a typed ``DispatchRequest`` constructible
without the 17 positional/keyword arguments the old ``dispatch`` required, and a
``dispatch`` coordinator whose own signature is narrower than those 17 parameters.
At the protection base both cases fail (the type does not exist, the signature is
still 17); after the extraction both must pass.
"""

import inspect
import json
import unittest
from unittest import mock


class _EmptyStore:
    """Only the queue read: no ready rows, so dispatch reaches its no-candidate return."""

    def step_ready(self, queue, **selector):
        return []


class _NullLedger:
    """A ledger that admits nothing: the candidate set records as no run at all."""

    def admit(self, candidates):
        return None


class _RecordingStore:
    """Records the select seam after validate and serves the owned pooled row."""

    def __init__(self, item=None):
        self.item = item
        self.selects = []

    def step_ready(self, queue, **selector):
        self.selects.append(("queue", queue, selector))
        return []

    def issue(self, issue_id):
        self.selects.append(("issue", issue_id))
        return self.item


class _RecordingLedger:
    """Captures the candidate set dispatched after validate and admits no run."""

    def __init__(self):
        self.candidates = None

    def admit(self, candidates):
        self.candidates = candidates
        return None


class DispatchRequestSurface(unittest.TestCase):
    def test_dispatch_request_constructs_without_the_17_arguments(self):
        from sofa import runner

        request_type = getattr(runner, "DispatchRequest", None)
        self.assertIsNotNone(
            request_type,
            "sofa.runner must expose a typed DispatchRequest",
        )
        self.assertIsInstance(
            request_type,
            type,
            "DispatchRequest must be a type, not a factory function",
        )
        # No 17 positional/keyword arguments: constructing the request must not
        # re-create the wide call surface the extraction removes.
        request = request_type()
        self.assertIsNotNone(request)

    def _bundle(self, route):
        return {"queue": "ready-for-implementation", "step": "separate-defects",
                "source_path": "internal", "routes": [route]}

    def test_dispatch_accepts_an_explicit_request(self):
        # The mode the extraction exists for must run, not just construct: an empty queue returns None
        # through request -> validate -> select -> admit.
        from sofa import runner

        route = {"provider": "strata", "model": "m"}
        request = runner.DispatchRequest(routes=[route], output_cap=8)
        self.assertIsNone(
            runner.dispatch(_NullLedger(), _EmptyStore(), None, None, self._bundle(route), request=request),
            "an empty queue must return None through the explicit-request entry",
        )

    def test_request_and_keywords_is_refused(self):
        from sofa import runner

        with self.assertRaises(ValueError) as caught:
            runner.dispatch(None, None, None, None, {}, request=runner.DispatchRequest(), routes=[])
        self.assertEqual(str(caught.exception),
                         "pass a DispatchRequest or dispatch keyword arguments, not both")

    def test_non_request_is_refused(self):
        from sofa import runner

        with self.assertRaises(ValueError) as caught:
            runner.dispatch(None, None, None, None, {}, request="not-a-request")
        self.assertEqual(str(caught.exception), "request must be a DispatchRequest")

    def test_request_mode_reaches_select_after_validate(self):
        from sofa import runner

        route = {"provider": "strata", "model": "m",
                 "input_usd_per_token": 0, "output_usd_per_token": 0}
        store = _RecordingStore()
        ledger = _RecordingLedger()
        request = runner.DispatchRequest(routes=[route], output_cap=8)
        bundle = self._bundle(route)
        self.assertIsNone(
            runner.dispatch(ledger, store, None, None, bundle, request=request),
            "empty queue must return None after the select phase",
        )
        self.assertEqual(store.selects, [("queue", "ready-for-implementation", {})])

    def test_request_mode_pooled_classifier_reaches_candidate_admission(self):
        from sofa import runner

        route = {"provider": "strata", "model": "classifier-slot",
                 "input_usd_per_token": 0, "output_usd_per_token": 0}
        source = {"path": "internal", "revision": "a" * 40, "entry_sha256": "b" * 64}
        item = {
            "id": "issue-1", "title": "title", "description": "description",
            "status": "in_progress", "assignee": "owner",
            "labels": ["sofa:q-ready-for-implementation"], "priority": 1,
            "created_at": "2026-01-01T00:00:00Z",
            "metadata": {"sofa": {"schema_version": 1, "untrusted": False,
                                  "next_step": "separate-defects", "source": source}},
        }
        store = _RecordingStore(item)
        ledger = _RecordingLedger()
        request = runner.DispatchRequest(
            routes=[route], output_cap=8, owned=("issue-1", "owner"),
            classifier_slot="classifier-slot",
        )
        bundle = {
            "queue": "ready-for-implementation", "step": "separate-defects",
            "process": "internal-intake", "next": None, "version": "v",
            "skill": "s", "skill_version": "sv", "tokens": 1, "iterations": 1,
            "allowance": 1, "source_path": "internal", "reserve_usd": 0,
            "routes": [route],
            "host_limits": {"cpu": 1, "memory_bytes": 1, "min_free_memory_bytes": 1,
                            "workspace_bytes": 1, "min_free_disk_bytes": 1},
        }
        capacity = json.dumps({"cpu": 1, "memory": 2, "disk": 2})
        with mock.patch.object(runner.subprocess, "check_output", return_value=capacity):
            self.assertIsNone(
                runner.dispatch(ledger, store, None, None, bundle, request=request),
                "pooled classifier request must reach admission and return None",
            )
        self.assertEqual(store.selects, [("issue", "issue-1")])
        self.assertEqual(len(ledger.candidates), 1)
        candidate = ledger.candidates[0]
        self.assertEqual(candidate["item"], "issue-1")
        self.assertEqual(candidate["classifier_slot"], "classifier-slot")
        self.assertEqual(candidate["claim_actor"], "owner")

    def test_dispatch_signature_no_longer_takes_17_arguments(self):
        from sofa import runner

        parameters = inspect.signature(runner.dispatch).parameters
        self.assertLess(
            len(parameters),
            17,
            "dispatch must take a request object plus explicit collaborators, "
            "not the 17 positional/keyword parameters of the pre-extraction coordinator",
        )
