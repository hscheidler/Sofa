"""A large `--metadata` value must not be passed as one argv element: the kernel caps a single argument
(MAX_ARG_STRLEN, ~128 KiB) and `bd` accepts `@file`, so `native()` spills an oversized value to a file."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import ottoman as beads


class SpillMetadataTests(unittest.TestCase):
    def test_small_metadata_stays_inline(self):
        args, spilled = beads._spill_metadata(["update", "x", "--metadata", '{"a":1}'])
        self.assertIsNone(spilled)
        self.assertEqual(args, ["update", "x", "--metadata", '{"a":1}'])

    def test_large_metadata_is_spilled_to_a_file(self):
        big = json.dumps({"findings": {"k": {"fix": "y" * 70000}}})
        args, spilled = beads._spill_metadata(["update", "x", "--metadata", big])
        self.assertIsNotNone(spilled)
        self.assertEqual(args[:3], ["update", "x", "--metadata"])
        self.assertEqual(args[3], "@" + str(spilled))
        self.assertEqual(spilled.read_text(encoding="utf-8"), big)

    def test_native_spills_and_removes_the_file(self):
        big = json.dumps({"findings": {"k": {"fix": "y" * 70000}}})
        seen = {}

        def fake_check_output(argv, text):
            seen["argv"] = argv
            path = Path(argv[argv.index("--metadata") + 1][1:])
            seen["path"] = path
            seen["content"] = path.read_text(encoding="utf-8")
            self.assertTrue(path.is_file(), "the file must exist while bd reads it")
            return "{}"

        store = beads.Beads.__new__(beads.Beads)      # bypass the HTTP handshake; native() only needs the workspace
        store.workspace = Path("/nonexistent")
        with patch.object(beads.subprocess, "check_output", fake_check_output):
            store.native("update", "x", "--metadata", big)
        self.assertTrue(seen["argv"][seen["argv"].index("--metadata") + 1].startswith("@"))
        self.assertEqual(seen["content"], big)
        self.assertFalse(seen["path"].exists(), "the spill file is removed after the call")


if __name__ == "__main__":
    unittest.main()
