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

    def test_the_padded_body_digest_is_written_once_with_no_corrective_update(self):
        # Crash-window oracle: a crash after store.create must still leave entry_sha256
        # equal to the digest of the stored body, so the create path may not write twice.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            updates = []
            real_update = store.update

            def recording_update(*args, **kwargs):
                updates.append(kwargs.get("metadata", {}))
                return real_update(*args, **kwargs)

            store.update = recording_update

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)), \
                    patch("sofa.profile.load_profile", return_value=({"source": {"path": "internal"}}, None)), \
                    patch("sofa.project.command", return_value="deadbeef"), \
                    patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", "x  \t\n")

            self.assertEqual(set(made), {"id", "title", "source", "revision"})
            saved = store.issue(made["id"])
            self.assertEqual(saved["description"], "x")   # the store strips it
            self.assertEqual(saved["metadata"]["sofa"]["source"]["entry_sha256"],
                             hashlib.sha256(saved["description"].encode()).hexdigest())
            self.assertEqual(updates, [])   # the digest is right from the first write

    def test_a_corrective_update_is_never_taken_for_a_padded_body(self):
        # C3: the one-write contract with Store.update poisoned: if the create path still
        # corrected the digest after the create, this case raises instead of passing.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)

            def refusing_update(*args, **kwargs):
                raise AssertionError("corrective store.update taken on the create path")

            store.update = refusing_update

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)), \
                    patch("sofa.profile.load_profile", return_value=({"source": {"path": "internal"}}, None)), \
                    patch("sofa.project.command", return_value="deadbeef"), \
                    patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", "x  \t\n")

            saved = store.issue(made["id"])
            self.assertEqual(saved["description"], "x")   # the store strips it
            self.assertEqual(saved["metadata"]["sofa"]["source"]["entry_sha256"],
                             hashlib.sha256(saved["description"].encode()).hexdigest())

    def test_the_create_path_keeps_one_write_without_the_corrective_block(self):
        # C7: the one-write contract is pinned behaviorally: exactly one store.create call and
        # zero corrective store.update calls, so a crash after the write leaves a correct digest.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)
            creates, updates = [], []
            real_create, real_update = store.create, store.update

            def recording_create(*args, **kwargs):
                creates.append((args, kwargs))
                return real_create(*args, **kwargs)

            def recording_update(*args, **kwargs):
                updates.append((args, kwargs))
                return real_update(*args, **kwargs)

            store.create = recording_create
            store.update = recording_update

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "sofa"}, None)), \
                    patch("sofa.profile.load_profile", return_value=({"source": {"path": "internal"}}, None)), \
                    patch("sofa.project.command", return_value="deadbeef"), \
                    patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", "x  \t\n")

            saved = store.issue(made["id"])
            self.assertEqual(len(creates), 1)   # the single create write
            self.assertEqual(updates, [])   # no corrective update after the create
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
