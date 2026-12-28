"""Guards for the trusted-record digest audit in sofa.report.

Added by the protect-tests step for task
sofa-3019036ddcc36165dab7b6a2f20ef9ac, before the change exists. Each case
carries one done criterion:

- C1 test_mismatch_named_with_both_digests
- C2 test_healthy_store_reports_clean
- C3 test_missing_digest_named
- C4 (render half) test_render_shows_the_trusted_record_digests_section
- C5 test_report_cli_plain_and_json_show_mismatch

Contract pinned: a record carrying metadata.sofa.source is trusted; its
entry_sha256 must equal sha256 of the stored body; build() names a drifted
digest in source_audit.mismatches (rows keyed id/recorded/computed) and a
missing digest in source_audit.missing (list of ids); render() names the
record and both digests under TRUSTED RECORD DIGESTS. source_audit is
emitted only when at least one trusted-source record exists, like the
conditional pull_requests/self_deploy keys, so the build() top-level key-set
pin in tests/sofa/test_dashboard.py stays green. Each build guard first
asserts the source_audit key, so a reverted implementation fails by
assertion, not by a KeyError before the guard's own assertion. Render and
CLI guards assert the caller-visible contract at head. The implementing
step may not edit this file.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sofa import report
from sofa.storage import Store


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _trusted_sofa(description, revision, digest=None):
    """The metadata.sofa block a trusted internal record carries."""
    return {"schema_version": 1,
            "source": {"path": "internal", "revision": revision,
                       "entry_sha256": _sha(description) if digest is None else digest}}


class _StubStore:
    """list()/ready() over a fixed set of workflow-shaped rows."""

    def __init__(self, issues):
        self._issues = issues

    def list(self, **kw):
        return list(self._issues)

    def ready(self, **kw):
        return []


class TrustedDigestAuditTests(unittest.TestCase):
    """C1-C3: build()'s source_audit pass over a real Store and a stub."""

    def test_healthy_store_reports_clean(self):
        # C2: a record created normally (entry_sha256 = sha256 of the stored
        # body) must not be flagged, and the audit must not raise.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            body = "a trusted body with a correct digest"
            store.create(title="Trusted", description=body, issue_type="chore",
                         metadata={"sofa": _trusted_sofa(body, "0" * 40)})
            data = report.build(store, Path(tmp) / "ledger.db", tmp, "digest")
        self.assertIn("source_audit", data)
        self.assertEqual(data["source_audit"]["mismatches"], [])
        self.assertEqual(data["source_audit"]["missing"], [])

    def test_mismatch_named_with_both_digests(self):
        # C1: overwrite the recorded digest; the audit must name the record
        # with the recorded digest and the digest it recomputed from the
        # stored body -- not an echo of the metadata field.
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            body = "a trusted body whose recorded digest will drift"
            revision = "0" * 40
            saved = store.create(title="Trusted", description=body, issue_type="chore",
                                 metadata={"sofa": _trusted_sofa(body, revision)})
            wrong = "f" * 64
            store.update(saved["id"],
                         metadata={"sofa": _trusted_sofa(body, revision, digest=wrong)})
            stored = store.issue(saved["id"])
            self.assertNotEqual(wrong, _sha(stored["description"]))
            data = report.build(store, Path(tmp) / "ledger.db", tmp, "digest")
        self.assertIn("source_audit", data)
        rows = [row for row in data["source_audit"]["mismatches"]
                if row.get("id") == saved["id"]]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["recorded"], wrong)
        self.assertEqual(rows[0]["computed"], _sha(stored["description"]))

    def test_missing_digest_named(self):
        # C3: a trusted-source record without entry_sha256 is named in
        # source_audit.missing, not skipped and not raised over.
        issues = [{"id": "sofa-digest-missing", "status": "open", "labels": [],
                   "title": "Trusted without a digest",
                   "description": "body of a record with no entry_sha256",
                   "metadata": {"sofa": {"schema_version": 1,
                                         "source": {"path": "internal",
                                                    "revision": "0" * 40}}}}]
        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(_StubStore(issues), Path(tmp) / "ledger.db", tmp, "digest")
        self.assertIn("source_audit", data)
        self.assertIn("sofa-digest-missing", data["source_audit"]["missing"])
        self.assertEqual(data["source_audit"]["mismatches"], [])
        # C3 render half: a missing-only audit renders the section, the id and
        # the missing-entry line (mutation: drop the missing loop -> red).
        text = report.render(data)
        self.assertIn("TRUSTED RECORD DIGESTS", text)
        self.assertIn("sofa-digest-missing", text)
        self.assertIn("missing entry_sha256", text)

    def test_empty_source_dict_is_reported_missing_and_rendered(self):
        # Referee regression: `source: {}` is a present source dict that lacks
        # entry_sha256, so it reaches the missing branch instead of being skipped.
        issues = [{"id": "sofa-digest-empty-source", "status": "open", "labels": [],
                   "title": "Trusted with an empty source",
                   "description": "body of a record whose source dict is empty",
                   "metadata": {"sofa": {"schema_version": 1, "source": {}}}}]
        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(_StubStore(issues), Path(tmp) / "ledger.db", tmp, "digest")
        self.assertIn("source_audit", data)
        self.assertIn("sofa-digest-empty-source", data["source_audit"]["missing"])
        self.assertEqual(data["source_audit"]["mismatches"], [])
        text = report.render(data)
        self.assertIn("TRUSTED RECORD DIGESTS", text)
        self.assertIn("sofa-digest-empty-source", text)
        self.assertIn("missing entry_sha256", text)


class TrustedDigestRenderTests(unittest.TestCase):
    """C4 render half: the plain report names the record and both digests."""

    def test_render_shows_the_trusted_record_digests_section(self):
        body = "a trusted body the render guard can name"
        wrong = "a" * 64
        issues = [{"id": "sofa-digest-render", "status": "open", "labels": [],
                   "title": "Trusted render", "description": body,
                   "metadata": {"sofa": _trusted_sofa(body, "0" * 40, digest=wrong)}}]
        with tempfile.TemporaryDirectory() as tmp:
            data = report.build(_StubStore(issues), Path(tmp) / "ledger.db", tmp, "digest")
        self.assertIn("source_audit", data)
        text = report.render(data)
        self.assertIn("TRUSTED RECORD DIGESTS", text)
        self.assertIn("sofa-digest-render", text)
        self.assertIn(wrong, text)
        self.assertIn(_sha(body), text)


class TrustedDigestCliTests(unittest.TestCase):
    """C5: the report CLI names one drifted record, plain and JSON."""

    def test_report_cli_plain_and_json_show_mismatch(self):
        body = "a trusted body the CLI guard can name"
        revision = "0" * 40
        wrong = "b" * 64
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("GIT_", "BD_", "BEADS_"))}
            subprocess.run(["git", "init", "--quiet"], cwd=repo, env=env,
                           check=True, capture_output=True, text=True, timeout=60)
            store = Store(repo)
            saved = store.create(title="Trusted CLI", description=body, issue_type="chore",
                                 metadata={"sofa": _trusted_sofa(body, revision)})
            store.update(saved["id"],
                         metadata={"sofa": _trusted_sofa(body, revision, digest=wrong)})
            stored = store.issue(saved["id"])
            computed = _sha(stored["description"])
            self.assertNotEqual(wrong, computed)
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2] / "src")
            plain = subprocess.run(
                [sys.executable, "-m", "sofa.project", "report", str(repo)],
                capture_output=True, text=True, env=env, check=False, timeout=60)
            as_json = subprocess.run(
                [sys.executable, "-m", "sofa.project", "report", str(repo), "--json"],
                capture_output=True, text=True, env=env, check=False, timeout=60)
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertEqual(as_json.returncode, 0, as_json.stderr)
        self.assertIn(saved["id"], plain.stdout)
        self.assertIn(wrong, plain.stdout)
        self.assertIn(computed, plain.stdout)
        payload = json.loads(as_json.stdout)
        self.assertIn("source_audit", payload)
        rows = [row for row in payload["source_audit"]["mismatches"]
                if row.get("id") == saved["id"]]
        self.assertEqual(len(rows), 1)


if __name__ == "__main__":
    unittest.main()
