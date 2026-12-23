"""Regression guard: blob reads at a pinned revision return decoded text."""

import unittest
from unittest import mock

from sofa import delivery


class BlobReadReturnsTextGuard(unittest.TestCase):
    def test_source_bodies_returns_text_not_bytes(self):
        def fake_check_output(argv, *args, **kwargs):
            self.assertIn("cat-file", argv)
            return b"hello\n"

        files = {"src/example.py": ["100644", "0123456789abcdef"]}
        with mock.patch.object(delivery, "files_at", return_value=files), \
                mock.patch.object(delivery.subprocess, "check_output", side_effect=fake_check_output):
            bodies = delivery.source_bodies("tree", "HEAD", ["src/example.py"])

        self.assertEqual(bodies, {"src/example.py": "hello\n"})
        self.assertIsInstance(bodies["src/example.py"], str)


if __name__ == "__main__":
    unittest.main()
