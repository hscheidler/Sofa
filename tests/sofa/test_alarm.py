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
from unittest.mock import patch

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


    def test_alarm_accepts_a_sha256_revision(self):
        revision = "b" * 64
        saved, _ = self.raise_one(revision=revision)
        row = self.store.issue(saved["id"])
        self.assertEqual(row["metadata"]["sofa"]["source"]["revision"], revision)

    def test_padded_alarm_body_digest_is_written_once_with_no_corrective_update(self):
        updates = []
        real_update = self.store.update

        def recording_update(*args, **kwargs):
            updates.append(kwargs.get("metadata", {}))
            return real_update(*args, **kwargs)

        padded = "x  " + chr(9) + chr(10)
        self.store.update = recording_update
        with patch("sofa.alarm._description", return_value=padded):
            with redirect_stderr(io.StringIO()):
                saved = raise_alarm(self.store, kind="cve-match", severity="major",
                                    key="CVE-0000-0003", summary=padded,
                                    source="protect-tests", revision=REVISION)
        row = self.store.issue(saved["id"])
        self.assertEqual(row["description"], "x")
        self.assertEqual(row["metadata"]["sofa"]["source"]["entry_sha256"],
                         hashlib.sha256(row["description"].encode()).hexdigest())
        self.assertEqual(updates, [])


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


class DedupeKeyUpdateTest(AlarmSensorCase):
    """C3 sensor: the second raise of the same kind+key updates the one open issue.
    Wrong change this fails: the dedupe match is lost, so a second issue opens, or
    occurrences and last_seen stop tracking the repeat raise.
    """

    def test_same_dedupe_key_updates_instead_of_reopening(self):
        first, _ = self.raise_one(severity="minor")
        first_meta = self.store.issue(first["id"])["metadata"]["sofa"]["alarm"]
        again, text = self.raise_one(severity="major")
        self.assertEqual(again["id"], first["id"], "second raise reuses the open issue")
        rows = self.store.list(labels=["sofa:alarm"], status="open")
        self.assertEqual(len(rows), 1, "exactly one open issue for the dedupe key")
        meta = self.store.issue(first["id"])["metadata"]["sofa"]["alarm"]
        self.assertEqual(meta["occurrences"], 2, "occurrences counts the repeat raise")
        self.assertGreater(meta["last_seen"], first_meta["last_seen"], "last_seen advanced")
        self.assertEqual(meta["first_seen"], first_meta["first_seen"], "first_seen kept")
        event = self.one_alarm_raised_event(text)
        self.assertEqual(event["id"], first["id"], "event names the updated issue")


class SilenceWindowTest(AlarmSensorCase):
    """C4 sensor: a future silence window keeps the activity signal and opens no issue.
    A repeat raise inside the window still signals and opens none. A raise after
    expiry opens one issue whose record still carries silenced_until. Wrong change
    this fails: the window is misjudged, so a silenced raise opens an issue, or the
    alarm.silenced signal is dropped from the activity stream.
    """

    def test_silenced_alarm_records_but_opens_no_issue(self):
        future = "2099-01-01T00:00:00+00:00"
        _, text = self.raise_one(silenced_until=future)
        events = [json.loads(line) for line in text.splitlines() if line.strip()]
        silenced = [event for event in events if event.get("event") == "alarm.silenced"]
        self.assertEqual(len(silenced), 1, "silence keeps the activity signal")
        self.assertEqual(silenced[0].get("kind"), "cve-match")
        self.assertEqual(silenced[0].get("key"), "CVE-0000-0001")
        self.assertEqual(len(self.store.list(labels=["sofa:alarm"])), 0,
                         "a future silence window opens no issue")
        _, repeat = self.raise_one(silenced_until=future)
        repeat_events = [json.loads(line) for line in repeat.splitlines()
                         if line.strip()]
        repeat_silenced = [e for e in repeat_events
                           if e.get("event") == "alarm.silenced"]
        self.assertEqual(len(repeat_silenced), 1, "repeat inside the window still signals")
        self.assertEqual(len(self.store.list(labels=["sofa:alarm"])), 0,
                         "a repeat raise inside the window opens no issue")
        expired, _ = self.raise_one(silenced_until="2000-01-01T00:00:00+00:00")
        self.assertEqual(len(self.store.list(labels=["sofa:alarm"])), 1,
                         "a raise after expiry opens one issue")
        meta = self.store.issue(expired["id"])["metadata"]["sofa"]["alarm"]
        self.assertEqual(meta["silenced_until"], "2000-01-01T00:00:00+00:00",
                         "the record still carries silenced_until")
