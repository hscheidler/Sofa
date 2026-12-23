"""Regression guards for the Worker.forge_token file contract (done criteria C2/C3/C4/C5).

The contract pinned here is the one callers already get at head: a configured token file must be a
private (0600) regular file the caller owns, a symlinked path is refused without ever returning the
target's bytes, SOFA_FORGE_TOKEN wins over the file, the token is stripped, a missing configured path
raises the same FileNotFoundError path.stat() raises, and no configured path at all yields None.

The subject is built as ``Worker.__new__(Worker)`` (the same construction precedent as
tests/sofa/test_promote.py:93) so the forge_token seam is exercised without the full constructor;
``Worker.forge_token`` (src/sofa/implement.py) reads only ``self.op`` and delegates to the stat-then-
read body. Every case runs with SOFA_FORGE_TOKEN removed from os.environ unless the case sets it, so
the runner's environment cannot flip a file case into an env case.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Refused

from sofa.implement import Worker

ENV_KEY = "SOFA_FORGE_TOKEN"


def forge_worker(op):
    """A Worker carrying only the op mapping forge_token reads."""
    w = Worker.__new__(Worker)
    w.op = op
    return w


class ForgeTokenOpenOnceTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(ENV_KEY, None)

    def private_dir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        os.chmod(root, 0o700)
        return root

    def test_symlink_target_bytes_are_never_returned(self):
        # C2-symlink: the token path is a symlink to a private 0600 file. The refusal must come from the
        # link itself, and the target's bytes must never be returned or echoed in the refusal text.
        root = self.private_dir()
        target = root / "real-token"
        target.write_text("target-secret-bytes\n", encoding="utf-8")
        os.chmod(target, 0o600)
        link = root / "token"
        link.symlink_to(target)
        w = forge_worker({"forge_token_file": str(link)})
        with self.assertRaises(Refused) as ctx:
            w.forge_token()
        self.assertNotIn("target-secret-bytes", str(ctx.exception))

    def test_world_readable_file_is_refused_with_the_existing_message(self):
        # C3-mode-refusal: a 0644 token file is refused with the documented message, byte-for-byte wording.
        root = self.private_dir()
        token_file = root / "token"
        token_file.write_text("world-readable-secret\n", encoding="utf-8")
        os.chmod(token_file, 0o644)
        w = forge_worker({"forge_token_file": str(token_file)})
        with self.assertRaises(Refused) as ctx:
            w.forge_token()
        self.assertIn("must be a private regular file you own (mode 600)", str(ctx.exception))

    def test_env_token_wins_and_private_file_is_stripped(self):
        # C4-happy-path: a valid 0600 file yields its stripped contents; SOFA_FORGE_TOKEN wins over the
        # file; and a worker with no forge_token_file op key yields None.
        root = self.private_dir()
        token_file = root / "token"
        token_file.write_text("  file-token  \n", encoding="utf-8")
        os.chmod(token_file, 0o600)
        w = forge_worker({"forge_token_file": str(token_file)})
        self.assertEqual(w.forge_token(), "file-token")
        with patch.dict(os.environ, {ENV_KEY: "  env-token  \n"}):
            self.assertEqual(w.forge_token(), "env-token")
        self.assertIsNone(forge_worker({}).forge_token())

    def test_missing_file_raises_the_same_exception_as_before(self):
        # C5-missing-file: a configured-but-absent path raises FileNotFoundError, the same class a bare
        # path.stat() raises today, not a degraded None or a new exception type.
        root = self.private_dir()
        w = forge_worker({"forge_token_file": str(root / "absent-token")})
        with self.assertRaises(FileNotFoundError):
            w.forge_token()


if __name__ == "__main__":
    unittest.main()
