"""Guards for the trusted-record digest audit in sofa.report.

Added by the protect-tests step for task
sofa-3019036ddcc36165dab7b6a2f20ef9ac, before the change exists. Each case
carries one done criterion:

- C1 test_mismatch_named_with_both_digests
- C2 test_healthy_store_reports_clean
- C3 test_missing_digest_named
- C4 (render half) test_render_shows_the_trusted_record_digests_section

Contract pinned: a record carrying metadata.sofa.source is trusted; its
entry_sha256 must equal sha256 of the stored body; build() names a drifted
digest in source_audit.mismatches (rows keyed id/recorded/computed) and a
missing digest in source_audit.missing (list of ids); render() names the
record and both digests under TRUSTED RECORD DIGESTS. source_audit is
emitted only when at least one trusted-source record exists, like the
conditional pull_requests/self_deploy keys, so the build() top-level key-set
pin in tests/sofa/test_dashboard.py stays green. Every case fails while
build() has no source_audit pass, so the runner's differential proof
(reverted base fails, head passes) holds. The implementing step may not edit
this file.
"""

import hashlib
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
        self.assertIn("sofa-digest-missing", data["source_audit"]["missing"])
        self.assertEqual(data["source_audit"]["mismatches"], [])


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
        text = report.render(data)
        self.assertIn("TRUSTED RECORD DIGESTS", text)
        self.assertIn("sofa-digest-render", text)
        self.assertIn(wrong, text)
        self.assertIn(_sha(body), text)


if __name__ == "__main__":
    unittest.main()
