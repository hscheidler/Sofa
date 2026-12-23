"""Regression guards: one shared git cat-file recipe for pinned-revision reads."""

import inspect
import unittest
from unittest import mock

from sofa import delivery


class SharedBlobTextHelperGuard(unittest.TestCase):
    def test_blob_text_is_the_single_cat_file_recipe(self):
        source = inspect.getsource(delivery)
        self.assertEqual(source.count('"cat-file"'), 1,
                         "multiple git cat-file recipes remain in delivery")
        self.assertTrue(callable(getattr(delivery, "blob_text", None)))
        with mock.patch.object(delivery.subprocess, "check_output",
                                return_value=b"hello\n") as check_output:
            body = delivery.blob_text("tree", "0123456789abcdef")
        self.assertIsInstance(body, str)
        self.assertEqual(body, "hello\n")
        self.assertEqual(check_output.call_args[0][0],
                         ["git", "-C", "tree", "cat-file", "blob", "0123456789abcdef"])

    def test_source_bodies_uses_the_shared_blob_text_helper(self):
        files = {"src/example.py": ["100644", "0123456789abcdef"]}
        with mock.patch.object(delivery, "files_at", return_value=files), \
                mock.patch.object(delivery, "blob_text", return_value="hello\n") as blob_text:
            bodies = delivery.source_bodies("tree", "HEAD", ["src/example.py"])
        blob_text.assert_called_once_with("tree", "0123456789abcdef")
        self.assertEqual(bodies, {"src/example.py": "hello\n"})


if __name__ == "__main__":
    unittest.main()
