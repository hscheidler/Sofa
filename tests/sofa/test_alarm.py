"""Acceptance sensors for the alarm record change.

One test per done criterion, added by the protect-tests step:
- C1 test_raise_creates_severity_record_and_issue
- C2 test_alarm_issue_is_trusted_internal_source
- C12 test_event_names_delivered_and_undelivered_channels

Each test pins the documented contract from the work description, not current
output: a wrong severity order, a forged source digest, or a delivered-channel
claim for an unimplemented channel must fail here.
"""

import hashlib
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from sofa.alarm import ALARM_SEVERITY, raise_alarm
from sofa.storage import Store

REVISION = "a" * 40
LABELS = {"sofa:q-internal-issues", "sofa:alarm"}
PROCESS_YAML = Path(__file__).resolve().parents[2] / "config/process/process.sofa.yaml"


class AlarmSensorCase(unittest.TestCase):
    """Shared fixture: a throwaway store and a captured activity stream."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name))

    def raise_one(self, **overrides):
        fields = {"kind": "cve-match", "severity": "major", "key": "CVE-0000-0001",
                  "summary": "matching CVE finding", "source": "protect-tests",
                  "revision": REVISION}
        fields.update(overrides)
        stream = io.StringIO()
        with redirect_stderr(stream):
            saved = raise_alarm(self.store, **fields)
        return saved, stream.getvalue()

    def one_alarm_raised_event(self, text):
        events = [json.loads(line) for line in text.splitlines() if line.strip()]
        raised = [event for event in events if event.get("event") == "alarm.raised"]
        self.assertEqual(len(raised), 1, "exactly one alarm.raised activity event")
        return raised[0]


class SeverityRecordTest(AlarmSensorCase):
    def test_raise_creates_severity_record_and_issue(self):
        saved, _ = self.raise_one()
        self.assertEqual(len(self.store.list(labels=["sofa:alarm"])), 1, "one alarm issue")
        row = self.store.issue(saved["id"])
        self.assertEqual(row["status"], "open")
        self.assertTrue(LABELS.issubset(set(row["labels"])))
        meta = row["metadata"]["sofa"]["alarm"]
        self.assertEqual(meta["severity"], "major")
        self.assertEqual(meta["kind"], "cve-match")
        self.assertEqual(meta["key"], "CVE-0000-0001")
        self.assertEqual(meta["dedupe_key"], "cve-match\x00CVE-0000-0001")
        self.assertEqual(meta["occurrences"], 1)
        self.assertEqual(list(ALARM_SEVERITY), ["critical", "major", "minor", "trivial"])
        for field in ("schema_version", "silenced_until", "first_seen", "last_seen",
                      "channels"):
            self.assertIn(field, meta)
        silenced, _ = self.raise_one(key="CVE-0000-0002",
                                     silenced_until="2099-01-01T00:00:00+00:00")
        held = self.store.issue(silenced["id"])["metadata"]["sofa"]["alarm"]
        self.assertEqual(held["silenced_until"], "2099-01-01T00:00:00+00:00")


class TrustedSourceTest(AlarmSensorCase):
    def test_alarm_issue_is_trusted_internal_source(self):
        saved, _ = self.raise_one()
        row = self.store.issue(saved["id"])
        source = row["metadata"]["sofa"]["source"]
        self.assertEqual(source["path"], "internal")
        self.assertTrue(re.fullmatch(r"[0-9a-f]{40}", source["revision"]),
                        "revision is a 40-hex commit id")
        description = row.get("description") or ""
        self.assertEqual(source["entry_sha256"],
                         hashlib.sha256(description.encode()).hexdigest())


class ChannelTruthTest(AlarmSensorCase):
    def test_event_names_delivered_and_undelivered_channels(self):
        saved, text = self.raise_one()
        channels = self.one_alarm_raised_event(text)["channels"]
        self.assertEqual(channels["delivered"], ["alarm-issue", "controller-log"])
        undelivered = channels["configured_undelivered"]
        self.assertIsInstance(undelivered, list)
        self.assertTrue(undelivered, "configured Workbench/chat/e-mail channels named")
        profile = PROCESS_YAML.read_text(encoding="utf-8")
        for name in undelivered:
            self.assertNotIn(name, channels["delivered"],
                             "no unimplemented channel is claimed delivered")
            self.assertIn(name, profile, "each undelivered channel is configured")
        self.assertIn("channels",
                      self.store.issue(saved["id"])["metadata"]["sofa"]["alarm"])


class RecurringAlarmTest(AlarmSensorCase):
    """Sensors for the dedupe path: a re-raise must leave one issue whose record agrees with the
    alarm.raised event the same call emits (the recurring path, not only the create path)."""

    def test_re_raise_keeps_one_issue_and_refreshes_severity(self):
        first, _ = self.raise_one(severity="minor")
        first_meta = self.store.issue(first["id"])["metadata"]["sofa"]["alarm"]
        again, text = self.raise_one(severity="critical")
        self.assertEqual(again["id"], first["id"], "one trusted issue per dedupe key")
        self.assertEqual(len(self.store.list(labels=["sofa:alarm"])), 1, "one open issue")
        event = self.one_alarm_raised_event(text)
        self.assertEqual(event["id"], first["id"])
        self.assertEqual(event["severity"], "critical")
        meta = self.store.issue(first["id"])["metadata"]["sofa"]["alarm"]
        self.assertEqual(meta["severity"], "critical", "record agrees with the event")
        self.assertEqual(meta["occurrences"], 2)
        self.assertEqual(meta["first_seen"], first_meta["first_seen"], "first_seen preserved")

    def test_missing_profile_claims_no_undelivered_channel(self):
        from sofa.alarm import configured_undelivered
        self.assertEqual(configured_undelivered(Path(self.tmp.name) / "absent.yaml"), [])


class TrustedSourceHealingTest(AlarmSensorCase):
    def test_re_raise_heals_a_torn_source_digest(self):
        first, _ = self.raise_one()
        issue_id = first["id"]
        sofa = dict(self.store.issue(issue_id)["metadata"]["sofa"])
        sofa["source"] = {**sofa["source"], "entry_sha256": "0" * 64}
        self.store.update(issue_id, metadata={"sofa": sofa})
        self.raise_one()
        row = self.store.issue(issue_id)
        source = row["metadata"]["sofa"]["source"]
        self.assertEqual(source["entry_sha256"],
                         hashlib.sha256((row.get("description") or "").encode()).hexdigest())
