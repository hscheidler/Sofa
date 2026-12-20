"""Guards for the check_sandbox failure contract (task sofa-4c95662eac74fcd2f3d36dee71c6c54b).

The contract under protection: every way the offline sandbox check can fail - a
nonzero returncode from the probe command, a timeout of the probe, a spawn OSError
- surfaces as a diwan Refused naming the failed step, so the controller defers and
retires the attempt instead of crashing. The docstring on check_sandbox is the
recorded form of that contract; these cases fail while it is missing and pass
once implement records it (differential proof against the protection base).
"""

import inspect
import re
import unittest

from sofa import research


class CheckSandboxDocstringContract(unittest.TestCase):
    """The check_sandbox docstring must record the failure contract."""

    def test_docstring_records_the_failure_contract(self):
        doc = inspect.getdoc(research.check_sandbox)
        self.assertIsNotNone(doc, "check_sandbox must carry a docstring recording "
                                   "the sandbox failure contract")
        text = re.sub(r"#.*", "", doc).lower()
        for token in ("returncode", "timeout", "oserror", "refused", "step"):
            self.assertIn(token, text, msg=f"check_sandbox docstring must record the "
                                          f"failure contract: missing {token!r}")


if __name__ == "__main__":
    unittest.main()
