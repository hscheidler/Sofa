"""Filing an internal issue: the recorded body digest must match the stored body.

The store persists an issue body with its surrounding whitespace stripped, so a digest taken from the raw
input never matched the stored description and every dispatch refused the item as "claim or source changed".
"""

import hashlib
import tempfile
import unicodedata
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from sofa.project import file_issue
from sofa.storage import Store


class FileIssueTests(unittest.TestCase):
    def test_the_recorded_digest_is_of_the_stored_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)), \
                    patch("sofa.profile.load_profile", return_value=({"source": {"path": "internal"}}, None)), \
                    patch("sofa.project.command", return_value="deadbeef"), \
                    patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", "Body text with a trailing newline\n")

            saved = store.issue(made["id"])
            self.assertEqual(saved["description"], "Body text with a trailing newline")   # the store strips it
            self.assertEqual(saved["metadata"]["sofa"]["source"]["entry_sha256"],
                             hashlib.sha256(saved["description"].encode()).hexdigest())

    def test_the_recorded_digest_is_of_the_nfc_non_ascii_body(self):
        raw = "cafe\u0301 na\u0308ive r\u00e9sum\u00e9 \u2014 wo\u0308rterbuch\n"
        nfc = unicodedata.normalize("NFC", raw).strip()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)), \
                    patch("sofa.profile.load_profile", return_value=({"source": {"path": "internal"}}, None)), \
                    patch("sofa.project.command", return_value="deadbeef"), \
                    patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", raw)

            saved = store.issue(made["id"])
            self.assertEqual(saved["description"], nfc)
            self.assertEqual(saved["metadata"]["sofa"]["source"]["entry_sha256"],
                             hashlib.sha256(nfc.encode("utf-8")).hexdigest())
