"""Licensing guards for the root Apache 2.0 LICENSE and the README notice.

Task sofa-670bb61f2ad5c6b38f87a6d9964f577b promises: a root LICENSE with the
verbatim Apache 2.0 boilerplate naming the 2026 holder and no "All rights
reserved" line; an HTML-comment licensing notice above the first README
heading; no NOTICE file; and no license metadata in pyproject.toml.
"""

import unittest
from pathlib import Path


def _repo_root():
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / "README.md").is_file():
            return parent
    raise AssertionError("repository root with pyproject.toml and README.md not found")


class RootLicenseGuard(unittest.TestCase):
    def test_root_license_carries_verbatim_apache_2_0_and_the_2026_holder(self):
        license_path = _repo_root() / "LICENSE"
        self.assertTrue(license_path.is_file(), "LICENSE absent: guard fails at a reverted base")
        text = license_path.read_text(encoding="utf-8")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0, January 2004", text)
        self.assertIn("http://www.apache.org/licenses/", text)
        sections = [
            line
            for line in text.splitlines()
            if line[:3] == "   " and line[3:4].isdigit() and line[4:5] == "."
        ]
        self.assertGreaterEqual(len(sections), 9, "LICENSE does not number sections 1-9")
        self.assertIn("Copyright (C) 2026 Hannes Scheidler", text)
        self.assertNotIn("All rights reserved", text)

    def test_root_license_gains_no_notice_file_and_pyproject_keeps_no_license_metadata(self):
        root = _repo_root()
        self.assertTrue((root / "LICENSE").is_file(), "LICENSE absent: guard fails at a reverted base")
        self.assertFalse((root / "NOTICE").is_file(), "NOTICE must not be created")
        lines = (root / "pyproject.toml").read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            [line for line in lines if line.lstrip().lower().startswith("license")],
            [],
            "pyproject.toml must gain no license metadata",
        )


class ReadmeLicensingNoticeGuard(unittest.TestCase):
    def test_readme_leads_with_the_complete_licensing_comment_above_the_first_heading(self):
        lines = (_repo_root() / "README.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines, "README.md is empty")
        self.assertTrue(
            lines[0].startswith("<!-- Copyright (C) 2026 Hannes Scheidler"),
            "README.md must open with the licensing HTML comment",
        )
        comment_end = None
        for index, line in enumerate(lines):
            if line.rstrip().endswith("-->"):
                comment_end = index
                break
        self.assertIsNotNone(comment_end, "licensing comment is never closed")
        self.assertIn("Apache-2.0", "\n".join(lines[: comment_end + 1]))
        heading_index = None
        for index, line in enumerate(lines):
            if line.startswith("#"):
                heading_index = index
                break
        self.assertIsNotNone(heading_index, "README.md has no heading")
        self.assertLess(comment_end, heading_index, "licensing comment must sit above the first heading")
        self.assertEqual(lines[heading_index], "# Sofa")
