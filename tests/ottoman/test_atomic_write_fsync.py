"""Regression guards for the durability contract of ottoman.store._atomic_write.

Protected set for task sofa-7ccdd0945885f2579e2b80fd47ca472f. The fsync test is the
pre-implementation acceptance sensor: it stays red until _atomic_write_bytes fsyncs
the temp file before os.replace and fsyncs the parent directory after it. The
write-order test pins caller-visible behaviour that must not change while the
durability change lands: master written before state, exactly one atomic write per
file, state last so its master_sha256 covers the bytes on disk.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ottoman.store


class AtomicWriteFsyncTests(unittest.TestCase):
    """Done criteria c1 and c2: temp fsync before replace, directory fsync after."""

    def test_atomic_write_fsyncs_temp_file_and_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "state.json"
            events = []
            real_fsync, real_replace, real_open = os.fsync, os.replace, os.open

            def fsync(fd):
                events.append(("fsync", fd))
                return real_fsync(fd)

            def replace(src, dst):
                events.append(("replace", src, dst))
                return real_replace(src, dst)

            def opened(path, flags, *args, **kwargs):
                fd = real_open(path, flags, *args, **kwargs)
                events.append(("open", str(path), flags, fd))
                return fd

            with (mock.patch.object(os, "fsync", fsync),
                  mock.patch.object(os, "replace", replace),
                  mock.patch.object(os, "open", opened)):
                written = ottoman.store._atomic_write(target, "hello\n")

            self.assertEqual(written, b"hello\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "hello\n")

            numbered = list(enumerate(events))
            replaces = [(i, e) for i, e in numbered if e[0] == "replace"]
            self.assertEqual(len(replaces), 1)
            replace_at, replace_event = replaces[0]
            self.assertEqual(Path(replace_event[2]), target)

            temp_opens = [(i, e) for i, e in numbered if e[0] == "open" and e[2] & os.O_RDWR]
            self.assertEqual(len(temp_opens), 1)
            dir_opens = [(i, e) for i, e in numbered
                         if e[0] == "open" and e[1] == str(root) and e[2] == os.O_RDONLY]
            self.assertEqual(len(dir_opens), 1)

            fsyncs = [(i, e) for i, e in numbered if e[0] == "fsync"]
            self.assertEqual(len(fsyncs), 2)
            (temp_fsync_at, temp_fsync), (dir_fsync_at, dir_fsync) = fsyncs
            self.assertEqual(temp_fsync[1], temp_opens[0][1][3])
            self.assertLess(temp_fsync_at, replace_at)
            self.assertEqual(dir_fsync[1], dir_opens[0][1][3])
            self.assertGreater(dir_fsync_at, replace_at)
            self.assertGreater(dir_opens[0][0], replace_at)


class WriteOrderTests(unittest.TestCase):
    """Task invariant: _write callers unchanged; state written last, one write per file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = ottoman.store.Tracker(Path(self.tmp.name) / ".sofa", prefix="sofa")

    def test_write_writes_master_before_state_with_one_write_each(self):
        issue = self.tracker.create(title="t", body="b")
        calls = []
        real = ottoman.store._atomic_write

        def spy(path, text):
            calls.append(Path(path))
            return real(path, text)

        with mock.patch.object(ottoman.store, "_atomic_write", spy):
            self.tracker.update(issue["id"], set={"priority": 1})

        self.assertEqual(calls, [self.tracker._master_path(issue["id"]),
                                 self.tracker._state_path(issue["id"])])


if __name__ == "__main__":
    unittest.main()
