"""Launch's startup tracker sweep: reconcile findings are reported, never fatal.

A foreign edit is named and the disputed record is parked; damage that makes the tracker raise is reported as
`Reconcile: failed:` and the launch continues. Launch is driven with the services after the sweep stubbed out,
so these cases isolate the sweep.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ottoman.store import PARK
from sofa import controller
from sofa.storage import Store


class LaunchReconcile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name).resolve()
        self.store = Store(self.repo)
        self.iid = self.store.create(title="planted", description="body", issue_type="task")["id"]
        self.messages = []

    def master(self):
        return self.repo/".sofa"/"issues"/f"{self.iid}.md"

    def launch(self):
        steps = {"check-build": {"type": "task", "command": ["/bin/true"], "timeout_seconds": 60,
                                 "next": None}}
        with mock.patch.object(controller, "workflow", return_value=steps), \
                mock.patch.object(controller, "state_dir", return_value=self.repo/".sofa"), \
                mock.patch.object(controller, "request", return_value=None), \
                mock.patch.object(controller, "startup_banner", return_value=None), \
                mock.patch.object(controller, "project_store", return_value=False), \
                mock.patch.object(controller, "recover_planning_attempt", return_value=None), \
                mock.patch.object(controller, "ledger_path", return_value=self.repo/".sofa"/"ledger.db"), \
                mock.patch.object(controller, "Ledger") as ledger, \
                mock.patch.object(controller, "reconcile_cursors", return_value=0), \
                mock.patch.object(controller, "diagnostics", return_value={"health": {}}), \
                mock.patch.object(controller, "command", return_value=""), \
                mock.patch.object(controller, "start_controller",
                                  return_value={"pid": os.getpid(), "state": "running"}):
            ledger.return_value.clear_unreconciled_pause.return_value = False
            return controller.launch(self.repo, {"PATH": os.environ.get("PATH", "")},
                                     self.repo/".sofa"/"project.json", None, None, self.messages.append)

    def test_a_foreign_master_is_reported_parked_and_launch_completes(self):
        duplicate = self.master().with_name(f"{self.iid}-foreign.md")
        duplicate.write_text(self.master().read_text(encoding="utf-8"), encoding="utf-8")
        result = self.launch()
        self.assertTrue(any(m.startswith(f"Reconcile: duplicate id {self.iid}") for m in self.messages),
                        self.messages)
        self.assertIn(PARK, Store(self.repo).issue(self.iid)["labels"])
        self.assertEqual(result["pid"], os.getpid())

    def test_an_unreadable_master_is_reported_and_never_raises(self):
        self.master().write_bytes(b"---\nid: " + self.iid.encode() + b"\n---\n\xff\xfe\n")
        controller.reconcile_at_launch(self.repo, self.messages.append)
        self.assertTrue(any("unreadable master" in m for m in self.messages), self.messages)
        self.assertFalse(any(m.startswith("Reconcile: failed:") for m in self.messages), self.messages)

    def test_a_damaged_state_file_is_reported_and_never_raises(self):
        state = self.repo/".sofa"/"issues"/f"{self.iid}.state.json"
        state.write_bytes(b"\xff\xfe not utf-8\n")
        controller.reconcile_at_launch(self.repo, self.messages.append)
        # reconcile() names the damaged state half and carries on rather than raising, so the launch seam
        # reports a finding naming the file, not "Reconcile: failed:". Guard intent kept: reported, never
        # raises, exactly one message, and the damaged bytes stay on disk as evidence.
        self.assertEqual(len(self.messages), 1, self.messages)
        self.assertTrue(self.messages[0].startswith("Reconcile: unreadable state:"), self.messages)
        self.assertIn(f"{self.iid}.state.json", self.messages[0])
        self.assertFalse(any(m.startswith("Reconcile: failed:") for m in self.messages), self.messages)

    def test_a_master_whose_front_matter_is_a_list_is_reported_not_raised(self):
        # A list front matter carries no id to read, so Tracker.reconcile names it instead of raising
        # AttributeError on front.get, and launch relays that row. Reported, never fatal: the row names the
        # master and the reason, the sweep still returns strings, and nothing reads as "Reconcile: failed:".
        self.master().write_text("---\n- not\n- a mapping\n---\n\nbody\n", encoding="utf-8")
        controller.reconcile_at_launch(self.repo, self.messages.append)
        self.assertEqual(len(self.messages), 1, self.messages)
        self.assertTrue(all(isinstance(message, str) for message in self.messages), self.messages)
        self.assertTrue(
            self.messages[0].startswith(f"Reconcile: unreadable master: {self.iid}.md: "
                                        "front matter is not a mapping"), self.messages)
        self.assertFalse(any(m.startswith("Reconcile: failed:") for m in self.messages), self.messages)
        self.assertFalse(any("AttributeError" in m for m in self.messages), self.messages)


if __name__ == "__main__":
    unittest.main()
