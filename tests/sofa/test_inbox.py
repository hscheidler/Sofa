"""Acceptance guards for the one-action inbox answer delegating to decide.

The answer path resolves a gate id to its waiter and delegates to decide
(`decide` in src/sofa/decisions.py) byte-unchanged: owner, actor, answer, at and the
metadata.sofa.decisions history are written exactly as a direct decide call,
and decide keeps the only authorization rule. The answer path samples the clock
once and passes that instant to decide, so its own pre-check and decide's expiry
comparison cannot disagree.
"""

import contextlib
import io
import json
import socket
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from diwan import Refused
from sofa.decisions import answer, decide, open_decision, tick
from sofa.storage import Store

OWNER = "operator"
POLICY = {"owner": OWNER, "gate_seconds": 3600}


class InboxAnswerTests(unittest.TestCase):
    """Criteria C2 and C3 of task sofa-ef18a0fb01660909b7d97c903fa1aa70."""

    def _store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Store(Path(tmp.name))

    def _waiting(self, store, *, gate_seconds=3600):
        policy = dict(POLICY, gate_seconds=gate_seconds)
        item = store.create(title="Gated task", issue_type="task",
                            metadata={"sofa": {}})
        open_decision(store, item, "run-1", "Approve the change?", policy,
                      "ready-for-implementation", "worktree")
        store.update(item["id"], metadata={"sofa": dict(item["metadata"]["sofa"])},
                     add=["sofa:waiting"])
        waiter = store.issue(item["id"])
        return waiter["id"], waiter["metadata"]["sofa"]["decision"]["id"]

    def test_inbox_answer_records_actor_and_time(self):
        store = self._store()
        waiter, gate = self._waiting(store)
        record = answer(store, gate, "approved", OWNER, "Approved: proceed")
        self.assertEqual(record["state"], "approved")
        self.assertEqual(record["actor"], OWNER)
        self.assertEqual(record["answer"], "Approved: proceed")
        datetime.fromisoformat(record["at"])
        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["decision"], record)
        self.assertEqual(after["metadata"]["sofa"]["decisions"], [record])
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "worktree")
        self.assertEqual(after["metadata"]["sofa"]["operator_answer"],
                         "Approved: proceed")
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(store.issue(gate)["status"], "closed")
        self.assertEqual(store.issue(gate)["close_reason"], "Approved: proceed")
        other, other_gate = self._waiting(store)
        decide(store, other, other_gate, "approved", OWNER, "Approved: proceed")
        direct = store.issue(other)["metadata"]["sofa"]["decision"]
        skip = ("id", "deadline", "at")
        self.assertEqual({k: v for k, v in record.items() if k not in skip},
                         {k: v for k, v in direct.items() if k not in skip})
        self.assertEqual(store.issue(other)["metadata"]["sofa"]["decisions"],
                         [direct])
        self.assertEqual(store.issue(other_gate)["status"], "closed")

    def test_inbox_keeps_owner_and_expiry_rules(self):
        store = self._store()
        waiter, gate = self._waiting(store)
        with self.assertRaises(Refused):
            answer(store, gate, "approved", "intruder", "Trying the gate")
        self._unchanged(store, waiter, gate)
        late, late_gate = self._waiting(store, gate_seconds=0)
        with self.assertRaises(Refused):
            answer(store, late_gate, "approved", OWNER, "Approved: too late")
        self._unchanged(store, late, late_gate)

    def test_inbox_refuses_a_gate_it_cannot_resolve(self):
        store = self._store()
        plain = store.create(title="Not a gate", issue_type="task",
                             metadata={"sofa": {}})
        with self.assertRaises(Refused):
            answer(store, plain["id"], "approved", OWNER, "Approved: wrong item")
        waiter, gate = self._waiting(store)
        bare = store.manual_gate(waiter, "Bare gate")
        with self.assertRaises(Refused):
            answer(store, bare["id"], "approved", OWNER, "Approved: no waiter")
        other, other_gate = self._waiting(store)
        held = store.issue(gate)["metadata"]["sofa"]
        store.update(gate, metadata={"sofa": dict(held, waiter=other)})
        with self.assertRaises(Refused):
            answer(store, gate, "approved", OWNER, "Approved: wrong waiter")
        self._unchanged(store, other, other_gate)

    def test_inbox_refuses_a_malformed_decision_record(self):
        store = self._store()
        cases = (
            ({"deadline": "2999-01-01T00:00:00+00:00"},
             "decision record has no state"),
            ({"state": "waiting", "deadline": "not-a-timestamp"},
             "decision deadline is not a timestamp"),
            ({"state": "waiting"}, "waiting decision has no deadline"),
            ({"state": "waiting", "deadline": "2999-01-01T00:00:00"},
             "decision deadline is not a timezone-aware timestamp"),
        )
        for record, reason in cases:
            waiter = store.create(title="Malformed decision", issue_type="task",
                                  metadata={"sofa": {}})
            gate = store.manual_gate(waiter["id"], "Malformed gate: " + reason)
            store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
            store.update(waiter["id"],
                         metadata={"sofa": {"decision": dict(record, id=gate["id"])}})
            with self.assertRaisesRegex(Refused, reason):
                answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
            self.assertNotIn("decisions", store.issue(waiter["id"])["metadata"]["sofa"])
            self.assertEqual(store.issue(gate["id"])["status"], "open")
        # A truthy non-mapping under metadata.sofa.decision survives the `or {}` fallbacks; it must
        # still be a named refusal, not an AttributeError out of the lookup.
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: wrong decision type")
        store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
        store.update(waiter["id"], metadata={"sofa": {"decision": "not-a-record"}})
        with self.assertRaisesRegex(Refused, "decision record is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertNotIn("decisions", store.issue(waiter["id"])["metadata"]["sofa"])
        self.assertEqual(store.issue(gate["id"])["status"], "open")
        # The same rule covers every hop of the lookup, not just the decision value: a truthy
        # non-mapping under the gate's or the waiter's metadata.sofa is a named refusal too.
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: gate sofa")
        store.update(gate["id"], metadata={"sofa": "not-a-mapping"})
        with self.assertRaisesRegex(Refused, "gate metadata.sofa is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertEqual(store.issue(gate["id"])["status"], "open")
        waiter = store.create(title="Malformed decision", issue_type="task",
                              metadata={"sofa": {}})
        gate = store.manual_gate(waiter["id"], "Malformed gate: waiter sofa")
        store.update(gate["id"], metadata={"sofa": {"waiter": waiter["id"]}})
        store.update(waiter["id"], metadata={"sofa": "not-a-mapping"})
        with self.assertRaisesRegex(Refused, "waiter metadata.sofa is not a mapping"):
            answer(store, gate["id"], "approved", OWNER, "Approved: malformed")
        self.assertEqual(store.issue(waiter["id"])["metadata"]["sofa"], "not-a-mapping")
        self.assertEqual(store.issue(gate["id"])["status"], "open")

    def test_reminder_and_escalation_are_additive(self):
        """Criterion C4: additive, once-only, legacy-preserving gate fields.

        The test does not choose reminder count or escalation timing: it pins
        that absent fields keep the computed deadline, that a due reminder is
        recorded once at metadata.sofa.reminder without expiring before the
        deadline, and that escalation reassigns the owner only once the
        configured point has passed, recording who and when.
        """
        store = self._store()
        # Legacy leg: a gate opened without remind_at/escalate_to expires and
        # parks exactly as today, including the notification record. The window
        # runs from the gate's own opening, so a later gate on the same item is
        # never opened already expired.
        waiter, gate = self._waiting(store)
        record = store.issue(waiter)["metadata"]["sofa"]["decision"]
        deadline = datetime.fromisoformat(record["deadline"])
        created = datetime.fromisoformat(store.issue(gate)["created_at"].replace("Z", "+00:00"))
        self.assertEqual(
            deadline,
            created + timedelta(seconds=POLICY["gate_seconds"]),
            "absent fields must keep the computed deadline",
        )
        self.assertIsNone(record.get("remind_at"))
        self.assertIsNone(record.get("escalate_to"))
        self.assertIsNone(record.get("escalated_at"))
        results = tick(store, now=deadline + timedelta(hours=1))
        self.assertEqual(len(results), 1)
        parked = store.issue(waiter)["metadata"]["sofa"]["decision"]
        self.assertEqual(parked["state"], "expired")
        self.assertEqual(parked["actor"], "sofa-deadline")
        self.assertEqual(parked["answer"], "Decision deadline elapsed")
        notification = store.issue(waiter)["metadata"]["sofa"]["notification"]
        self.assertEqual(notification["recipient"], OWNER)
        self.assertEqual(notification["gate"], gate)
        self.assertEqual(notification["reason"], "Decision deadline elapsed")
        after = store.issue(waiter)
        self.assertEqual(after["metadata"]["sofa"]["next_step"], "parked")
        self.assertIn("sofa:q-failed-work", after["labels"])
        self.assertIn("sofa:notify", after["labels"])
        self.assertNotIn("sofa:waiting", after["labels"])
        self.assertEqual(store.issue(gate)["status"], "closed")
        self.assertNotIn("reminder", after["metadata"]["sofa"])
        # Reminder leg: a gate carrying remind_at before the deadline records
        # the reminder once and does not expire before the deadline.
        reminded, reminded_gate = self._waiting(store)
        rrecord = store.issue(reminded)["metadata"]["sofa"]["decision"]
        rdeadline = datetime.fromisoformat(rrecord["deadline"])
        remind_at = (rdeadline - timedelta(minutes=30)).isoformat()
        self._set_decision(store, reminded, remind_at=remind_at, escalate_to="reviewer")
        early = (rdeadline - timedelta(hours=1)).astimezone(timezone.utc)
        self.assertEqual(tick(store, now=early), [])
        early_sofa = store.issue(reminded)["metadata"]["sofa"]
        self.assertNotIn("reminder", early_sofa)
        self.assertEqual(early_sofa["decision"]["state"], "waiting")
        self.assertEqual(early_sofa["decision"]["owner"], OWNER)
        self.assertIsNone(early_sofa["decision"].get("escalated_at"))
        self.assertIn("sofa:waiting", store.issue(reminded)["labels"])
        middle = (rdeadline - timedelta(minutes=15)).astimezone(timezone.utc)
        self.assertEqual(tick(store, now=middle), [])
        mid_sofa = store.issue(reminded)["metadata"]["sofa"]
        self.assertIn("reminder", mid_sofa)
        self.assertEqual(mid_sofa["decision"]["state"], "waiting")
        self.assertEqual(mid_sofa["decision"]["deadline"], rrecord["deadline"])
        self.assertIn("sofa:waiting", store.issue(reminded)["labels"])
        self.assertEqual(store.issue(reminded_gate)["status"], "open")
        # Once-only: a second due pass must not duplicate the reminder.
        tick(store, now=(rdeadline - timedelta(minutes=5)).astimezone(timezone.utc))
        again = store.issue(reminded)["metadata"]["sofa"]
        self.assertEqual(again["reminder"], mid_sofa["reminder"])
        self.assertEqual(again["decision"]["state"], "waiting")
        # Escalation leg: past the configured point the owner is reassigned to
        # the named operator and the record carries who and when.
        tick(store, now=rdeadline + timedelta(hours=1))
        escalated = store.issue(reminded)["metadata"]["sofa"]["decision"]
        self.assertEqual(escalated["owner"], "reviewer")
        escalated_at = datetime.fromisoformat(escalated["escalated_at"])
        self.assertIsNotNone(escalated_at.utcoffset())
        self.assertIn("reminder", store.issue(reminded)["metadata"]["sofa"])
        # Once-only: a later due pass must not re-escalate or silently expire it.
        tick(store, now=rdeadline + timedelta(hours=2))
        held = store.issue(reminded)["metadata"]["sofa"]["decision"]
        self.assertEqual(held["owner"], "reviewer")
        self.assertEqual(held["escalated_at"], escalated["escalated_at"])
        self.assertEqual(held["state"], "waiting")
        # Remind-only leg: the two optional fields compose independently, so a
        # gate with a reminder and no escalation target still expires as legacy.
        remind_only, remind_only_gate = self._waiting(store)
        rrd = datetime.fromisoformat(
            store.issue(remind_only)["metadata"]["sofa"]["decision"]["deadline"])
        self._set_decision(store, remind_only, remind_at=(rrd - timedelta(minutes=10)).isoformat())
        tick(store, now=rrd + timedelta(hours=1))
        remind_only_sofa = store.issue(remind_only)["metadata"]["sofa"]
        self.assertEqual(remind_only_sofa["decision"]["state"], "expired")
        self.assertEqual(remind_only_sofa["decision"]["owner"], OWNER)
        self.assertEqual(remind_only_sofa["reminder"]["gate"], remind_only_gate)
        # Escalate-only leg: no remind_at, yet the named operator is handed the
        # gate at the deadline and no reminder key is written.
        escalate_only, _ = self._waiting(store)
        erd = datetime.fromisoformat(
            store.issue(escalate_only)["metadata"]["sofa"]["decision"]["deadline"])
        self._set_decision(store, escalate_only, escalate_to="reviewer")
        tick(store, now=erd + timedelta(hours=1))
        escalate_only_sofa = store.issue(escalate_only)["metadata"]["sofa"]
        self.assertEqual(escalate_only_sofa["decision"]["owner"], "reviewer")
        self.assertIsNotNone(escalate_only_sofa["decision"]["escalated_at"])
        self.assertNotIn("reminder", escalate_only_sofa)
        # Re-open leg: a later gate on the same item keeps its own full window
        # and records its own reminder instead of inheriting the old marker.
        reopened = store.issue(reminded)
        open_decision(store, reopened, "run-2", "Approve the later change?", POLICY,
                      "ready-for-implementation", "worktree")
        # open_decision mutates the passed item dict in memory without persisting it, so the fresh sofa
        # must be written back before the stored row shows the later gate.
        store.update(reminded, metadata={"sofa": dict(reopened["metadata"]["sofa"])})
        later = store.issue(reminded)["metadata"]["sofa"]["decision"]
        self.assertNotEqual(later["id"], reminded_gate)
        later_created = datetime.fromisoformat(
            store.issue(later["id"])["created_at"].replace("Z", "+00:00"))
        later_deadline = datetime.fromisoformat(later["deadline"])
        self.assertEqual(later_deadline,
                         later_created + timedelta(seconds=POLICY["gate_seconds"]),
                         "a later gate keeps its own full window")
        self._set_decision(store, reminded,
                          remind_at=(later_deadline - timedelta(minutes=30)).isoformat())
        tick(store, now=later_deadline - timedelta(minutes=29))
        fresh = store.issue(reminded)["metadata"]["sofa"]
        self.assertEqual(fresh["reminder"]["gate"], later["id"])
        self.assertEqual(fresh["decision"]["state"], "waiting")
        # Refusal legs: an unusable stamp or target is a named refusal, at the
        # write when a caller supplies it and at the tick that reads a value
        # written another way.
        for bad, reason in (("not-a-timestamp", "decision timestamp is unreadable"),
                            ("2999-01-01T00:00:00", "decision timestamp is not timezone-aware")):
            bad_item = store.create(title="Bad stamp", issue_type="task", metadata={"sofa": {}})
            with self.assertRaisesRegex(Refused, reason):
                open_decision(store, bad_item, "run-3", "Approve " + reason + "?", POLICY,
                              "ready-for-implementation", "worktree", remind_at=bad)
            with self.assertRaisesRegex(Refused, reason):
                open_decision(store, bad_item, "run-3", "Approve " + reason + "?", POLICY,
                              "ready-for-implementation", "worktree", deadline=bad)
        bad_target = store.create(title="Bad target", issue_type="task", metadata={"sofa": {}})
        with self.assertRaisesRegex(Refused, "escalation target"):
            open_decision(store, bad_target, "run-3", "Approve the target?", POLICY,
                          "ready-for-implementation", "worktree", escalate_to=123)
        stored, _ = self._waiting(store)
        sr = store.issue(stored)["metadata"]["sofa"]["decision"]
        self._set_decision(store, stored, remind_at="not-a-timestamp")
        with self.assertRaisesRegex(Refused, "decision timestamp is unreadable"):
            tick(store, now=datetime.fromisoformat(sr["deadline"]) + timedelta(minutes=1))
        self.assertEqual(store.issue(stored)["metadata"]["sofa"]["decision"]["state"], "waiting")

    def test_channels_share_one_answer_path(self):
        """Criterion C5: CLI and web are two views of one decision path.

        Both channels render the same rows with the same decisive fields for
        one store, and answering through either channel leaves the stored
        state a direct decide call would have written, with no channel-local
        state on the record.
        """
        from sofa import inbox

        store = self._store()
        waiters = [self._waiting(store)[0] for _ in range(2)]
        cli = inbox.cli_channel(store)
        web = inbox.web_channel(store)
        rows = cli.render(inbox.waiting_rows(store))
        self.assertEqual(
            rows, web.render(inbox.waiting_rows(store)),
            "channels must render identical rows for one store",
        )
        self.assertEqual([dict(row) for row in inbox.waiting_rows(store)], rows,
                         "render must preserve the waiting rows exactly")
        record = web.answer(waiters[1], "approved", "Approved: proceed", OWNER)
        cli.answer(waiters[0], "approved", "Approved: proceed", OWNER)
        direct, direct_gate = self._waiting(store)
        decide(store, direct, direct_gate, "approved", OWNER, "Approved: proceed")
        reference = store.issue(direct)["metadata"]["sofa"]["decision"]
        skip = ("id", "deadline", "at")
        for waiter in waiters:
            stored = store.issue(waiter)["metadata"]["sofa"]["decision"]
            self.assertEqual({k: v for k, v in stored.items() if k not in skip},
                             {k: v for k, v in reference.items() if k not in skip},
                             "both channels must write decide-equivalent state")
            self.assertEqual(store.issue(waiter)["metadata"]["sofa"]["next_step"],
                             "worktree")
            self.assertNotIn("sofa:waiting", store.issue(waiter)["labels"])
        self.assertEqual(record, store.issue(waiters[1])["metadata"]["sofa"]["decision"])

    def test_inbox_http_surface_answers_through_one_path(self):
        """C5: the served page renders rows and posts through decisions.answer."""
        from sofa import inbox

        store = self._store()
        waiter, gate = self._waiting(store)
        rows = inbox.waiting_rows(store)
        hostile = store.create(title="Hostile question", issue_type="task", metadata={"sofa": {}})
        open_decision(store, hostile, "run-2", "<script>alert(1)</script>",
                      {"owner": 'op"erator', "gate_seconds": 3600},
                      "ready-for-implementation", "worktree")
        store.update(hostile["id"], metadata={"sofa": dict(hostile["metadata"]["sofa"])},
                     add=["sofa:waiting"])
        server = inbox.serve(store, port=0, token="guard-token")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        host, port = "127.0.0.1", server.server_port
        idle = socket.create_connection((host, port), timeout=5)
        self.addCleanup(idle.close)

        def call(method, path, body=None, headers=None):
            conn = HTTPConnection(host, port, timeout=5)
            try:
                conn.request(method, path, body=body, headers=headers or {})
                response = conn.getresponse()
                return response.status, response.getheader("Location"), response.read()
            finally:
                conn.close()

        status, _, body = call("GET", "/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        for row in rows:
            self.assertIn(str(row["question"]), text)
            self.assertIn(str(row["id"]), text)
        self.assertIn('name="token" value="guard-token"', text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", text)
        self.assertNotIn("<script>alert(1)</script>", text)
        self.assertIn("op&quot;erator", text)
        self.assertEqual(call("GET", "/nope")[0], 404)

        form = {"gate": gate, "action": "approved", "answer": "Approved: proceed",
                "actor": OWNER}
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        self.assertEqual(call("POST", "/answer", urlencode(form), headers)[0], 400)
        form["token"] = "guard-token"
        status, location, _ = call("POST", "/answer", urlencode(form), headers)
        self.assertEqual((status, location), (303, "/"))
        stored = store.issue(waiter)["metadata"]["sofa"]["decision"]
        self.assertEqual(stored["state"], "approved")
        self.assertEqual(stored["actor"], OWNER)
        self.assertEqual(stored["answer"], "Approved: proceed")
        self.assertEqual(store.issue(gate)["status"], "closed")

        oversized = {**headers, "Content-Length": "65537"}
        self.assertEqual(call("POST", "/answer", b"", oversized)[0], 400)
        conn = HTTPConnection(host, port, timeout=5)
        try:
            conn.putrequest("POST", "/answer")
            conn.putheader("Content-Length", "abc")
            conn.endheaders()
            response = conn.getresponse()
            self.assertEqual(response.status, 400)
            response.read()
        finally:
            conn.close()

        plain = store.create(title="Not a gate", issue_type="task", metadata={"sofa": {}})
        refused = {"token": "guard-token", "gate": plain["id"], "action": "approved",
                   "answer": "Approved: wrong item", "actor": OWNER}
        status, _, body = call("POST", "/answer", urlencode(refused), headers)
        self.assertEqual(status, 400)
        self.assertIn(b"decision gate", body)

    def test_inbox_cli_dispatch_renders_and_answers(self):
        """C5: the CLI dispatch renders both projects and answers one."""
        from sofa import decisions, inbox

        first = self._store()
        second = self._store()
        first_waiter, first_gate = self._waiting(first)
        second_waiter, _ = self._waiting(second)
        stores = {str(Path(first.workspace).resolve()): first,
                  str(Path(second.workspace).resolve()): second}

        def fake_store(endpoint, token_file, workspace):
            return stores[str(Path(workspace).resolve())]

        def run(argv):
            out = io.StringIO()
            with mock.patch.object(decisions, "Store", side_effect=fake_store):
                with mock.patch.object(sys, "argv", argv):
                    with contextlib.redirect_stdout(out):
                        decisions.main()
            return out.getvalue()

        base = ["sofa", "--workspace", str(first.workspace), "--endpoint", "",
                "--token-file", ""]
        payload = json.loads(run(base + ["inbox", "--project", str(first.workspace),
                                         "--project", str(second.workspace)]))
        self.assertEqual([p["project"] for p in payload],
                         [str(first.workspace), str(second.workspace)])
        self.assertEqual(payload[0]["rows"], inbox.waiting_rows(first))
        self.assertEqual(payload[1]["rows"], inbox.waiting_rows(second))

        run(base + ["inbox", "answer", "--gate", first_gate, "--actor", OWNER,
                    "--answer", "Approved: proceed", "approved"])
        stored = first.issue(first_waiter)["metadata"]["sofa"]["decision"]
        self.assertEqual(stored["state"], "approved")
        self.assertEqual(stored["answer"], "Approved: proceed")
        self.assertEqual(first.issue(first_gate)["status"], "closed")

        two = base + ["inbox", "--project", str(first.workspace),
                      "--project", str(second.workspace), "answer", "--gate", second_waiter,
                      "--actor", OWNER, "--answer", "Approved: proceed", "approved"]
        with self.assertRaisesRegex(Refused, "answer needs exactly one project"):
            run(two)

    def test_inbox_render_names_the_failing_project(self):
        """C5: a multi-project refusal names the project that failed."""
        from sofa import decisions

        good = self._store()
        bad = self._store()
        self._waiting(good)
        waiter, _ = self._waiting(bad)
        bad.update(waiter, metadata={"sofa": "not-a-mapping"})
        stores = {str(Path(good.workspace).resolve()): good,
                  str(Path(bad.workspace).resolve()): bad}

        def fake_store(endpoint, token_file, workspace):
            return stores[str(Path(workspace).resolve())]

        argv = ["sofa", "--workspace", str(good.workspace), "--endpoint", "",
                "--token-file", "", "inbox", "--project", str(good.workspace),
                "--project", str(bad.workspace)]
        with mock.patch.object(decisions, "Store", side_effect=fake_store):
            with mock.patch.object(sys, "argv", argv):
                with self.assertRaises(Refused) as caught:
                    decisions.main()
        self.assertIn(str(bad.workspace), str(caught.exception))

    def test_inbox_http_error_mappings(self):
        """C5: GET refusals answer 400 and a non-Refused fault answers 500."""
        from http.server import ThreadingHTTPServer
        from sofa import inbox

        store = self._store()
        waiter, _ = self._waiting(store)
        store.update(waiter, metadata={"sofa": "not-a-mapping"})
        server = inbox.serve(store, port=0, token="guard-token")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)

        def call(server, method, path, body=None, headers=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                conn.request(method, path, body=body, headers=headers or {})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()

        status, body = call(server, "GET", "/")
        self.assertEqual(status, 400)
        self.assertIn(b"waiter metadata.sofa is not a mapping", body)

        class Broken:
            def render(self, rows):
                return list(rows)

            def answer(self, *args):
                raise RuntimeError("boom")

        broken = ThreadingHTTPServer(("127.0.0.1", 0),
                                     inbox.handler(store, channel=Broken(), token="guard-token"))
        bthread = threading.Thread(target=broken.serve_forever, daemon=True)
        bthread.start()
        self.addCleanup(broken.server_close)
        self.addCleanup(bthread.join, 5)
        self.addCleanup(broken.shutdown)
        form = {"gate": "anything", "action": "approved", "answer": "Approved",
                "actor": OWNER, "token": "guard-token"}
        status, _ = call(broken, "POST", "/answer", urlencode(form),
                         {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 500)

    def _set_decision(self, store, item, **fields):
        """Merge decision fields onto the stored waiting record, re-reading sofa first.

        Every leg that schedules a reminder or an escalation needs the same read-merge-write, so one
        helper keeps the legs from drifting apart in item, record or field list.
        """
        sofa = store.issue(item)["metadata"]["sofa"]
        store.update(item, metadata={"sofa": dict(
            sofa, decision=dict(sofa["decision"], **fields))})

    def _unchanged(self, store, waiter, gate):
        held = store.issue(waiter)
        self.assertEqual(held["metadata"]["sofa"]["decision"]["state"], "waiting")
        self.assertNotIn("decisions", held["metadata"]["sofa"])
        self.assertIn("sofa:waiting", held["labels"])
        self.assertEqual(store.issue(gate)["status"], "open")
