"""Guards for the route_parallel_caps non-list degrade promise.

The caller relies on the total degrade: every catalog state that cannot yield
the alias->cap map returns {} instead of escaping, so the caller's
`caps.get(alias, 1)` fallback admits one turn rather than failing the tick.
These cases pin the two payloads criterion C1 names -- a null catalog and a
scalar catalog -- which a wrong change lets escape as TypeError. Written from
the documented contract in route_parallel_caps, not from current output.
"""

import unittest
from unittest import mock

import sofa.project_config as project_config


class NonListRowsDegradeToEmptyMap(unittest.TestCase):
    """gateway_rows() payloads that are not a list degrade to {}, never TypeError."""

    def test_a_null_catalog_degrades_to_an_empty_map(self):
        with mock.patch.object(project_config, "gateway_rows", return_value=None):
            self.assertEqual(project_config.route_parallel_caps(), {})

    def test_a_scalar_catalog_degrades_to_an_empty_map(self):
        with mock.patch.object(project_config, "gateway_rows", return_value=5):
            self.assertEqual(project_config.route_parallel_caps(), {})


if __name__ == "__main__":
    unittest.main()
