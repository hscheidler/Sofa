"""dc-2: profile_name(template) resolves the template's declared profile name.

Guard added by protect-tests before the helper exists. Pins: `profile` wins,
`planner` is the fallback, and a missing or empty name raises this module's
`ValueError` naming `profile` -- never a silent 'mvp' default. The implementing
step may not edit this file (protected set).
"""

import unittest

from sofa.profile import profile_name


class ProfileNameDeclaredTest(unittest.TestCase):
    def test_profile_key_is_returned(self):
        self.assertEqual(profile_name({"profile": "mvp"}), "mvp")

    def test_planner_key_is_returned_when_no_profile_key(self):
        self.assertEqual(profile_name({"planner": "sofa"}), "sofa")

    def test_missing_name_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({})
        self.assertIn("profile", str(raised.exception))

    def test_empty_profile_key_raises_value_error_naming_profile(self):
        with self.assertRaises(ValueError) as raised:
            profile_name({"profile": ""})
        self.assertIn("profile", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
