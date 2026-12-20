"""Guards for the config stamp's byte value (added by protect-tests).

Pins the documented contract, not current output: ``stamp_bytes`` returns the
UTF-8 bytes the config stamp hashes (src/sofa/project_planner.py), the
bindings stamp is the SHA-256 of stamp_bytes over
``encode([template, op, versions])``, and the stamp value moves when a
versions entry moves. The implementing step may not edit this file.
"""

import importlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from diwan import encode
from sofa.profile import digest
from sofa.project_config import ledger_path, state_dir
from sofa.project_planner import bindings


def _load_stamp_bytes():
    """stamp_bytes under test, or None at a revision that predates it (base 3b7a959)."""
    return getattr(importlib.import_module("sofa.project_planner"), "stamp_bytes", None)


STAMP_BYTES = _load_stamp_bytes()
MISSING = "stamp_bytes absent at base 3b7a959"


@unittest.skipUnless(STAMP_BYTES is not None, MISSING)
class StampBytesValueTest(unittest.TestCase):
    """stamp_bytes is the payload's UTF-8 encoding (empty and non-ASCII too)."""

    def test_ascii_payload_encodes_utf8(self):
        self.assertEqual(STAMP_BYTES("payload"), b"payload")
        self.assertEqual(STAMP_BYTES(""), b"")

    def test_non_ascii_payload_encodes_utf8(self):
        # \u00e9 exercises encode()'s ensure_ascii path (src/diwan/__init__.py:27).
        self.assertEqual(STAMP_BYTES("\u00e9"), "\u00e9".encode())


@unittest.skipUnless(STAMP_BYTES is not None, MISSING)
class StampRecomputeTest(unittest.TestCase):
    """The bindings stamp is digest(stamp_bytes(encode([template, op, versions])))."""

    def _fixture(self):
        repo = Path(tempfile.mkdtemp(prefix="sofa-stamp-bytes-"))
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        private = state_dir(repo)
        private.mkdir(parents=True, exist_ok=True)
        op = {"model": "test-model", "timeout": 600}
        (private / "operator.json").write_text(json.dumps(op), encoding="utf-8")
        ledger = ledger_path(repo)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch()
        cfg = {"models": {"planner": "operator-selected"}, "skills": {}}
        template = {"profile": "mvp", "processes": ["implement"]}
        return repo, cfg, template

    def test_stamp_is_sha256_of_stamp_bytes_over_the_encoded_triple(self):
        repo, cfg, template = self._fixture()
        b_op, _p, _f, versions, stamp, _d, _r = bindings(repo, cfg, template)
        payload = encode([template, b_op, versions])
        self.assertEqual(len(bindings(repo, cfg, template)), 7)
        self.assertEqual(stamp, digest(STAMP_BYTES(payload)))
        self.assertEqual(stamp, digest(payload.encode()))
        self.assertEqual(stamp, bindings(repo, cfg, template)[4])


@unittest.skipUnless(STAMP_BYTES is not None, MISSING)
class StampSensitivityTest(unittest.TestCase):
    """The stamp value moves when one versions entry moves; same inputs, one stamp."""

    def _fixture(self):
        repo = Path(tempfile.mkdtemp(prefix="sofa-stamp-bytes-"))
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        private = state_dir(repo)
        private.mkdir(parents=True, exist_ok=True)
        op = {"model": "test-model", "timeout": 600}
        (private / "operator.json").write_text(json.dumps(op), encoding="utf-8")
        ledger = ledger_path(repo)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch()
        cfg = {"models": {"planner": "operator-selected"}, "skills": {}}
        template = {"profile": "mvp", "processes": ["implement"]}
        return repo, cfg, template

    def test_changing_one_versions_digest_changes_the_stamp(self):
        repo, cfg, template = self._fixture()
        b_op, _p, _f, versions, stamp, _d, _r = bindings(repo, cfg, template)
        mutated = dict(versions)
        key = sorted(mutated)[0]
        mutated[key] = "0" * 64
        self.assertNotEqual(mutated[key], versions[key])
        stamp_2 = digest(STAMP_BYTES(encode([template, b_op, mutated])))
        self.assertNotEqual(stamp, stamp_2)
        self.assertEqual(stamp, bindings(repo, cfg, template)[4])


class StampBytesSymbolTest(unittest.TestCase):
    """C0: tests/sofa refers to the stamp_bytes symbol the item names."""

    def test_stamp_bytes_is_importable_from_project_planner(self):
        module = importlib.import_module("sofa.project_planner")
        self.assertTrue(callable(getattr(module, "stamp_bytes")))


if __name__ == "__main__":
    unittest.main()
