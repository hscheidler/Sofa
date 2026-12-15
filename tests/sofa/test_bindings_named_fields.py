'''Pin the Bindings NamedTuple field names and order (criterion C6).'''

import unittest

from sofa.project_planner import Bindings


class BindingsNamedFields(unittest.TestCase):
    def test_fields_are_named_and_ordered(self):
        self.assertEqual(Bindings._fields, ('op', 'profile', 'files', 'versions',
                                            'stamp', 'declared', 'project'))

    def test_tuple_compatibility_keeps_the_five_value_slice(self):
        value = Bindings('op', {'name': 'profile'}, {}, {}, 'stamp', 'declared', 'project')
        self.assertEqual(value[:5], ('op', {'name': 'profile'}, {}, {}, 'stamp'))
        self.assertEqual(value.stamp, 'stamp')
        self.assertEqual(value.project, 'project')


if __name__ == '__main__':
    unittest.main()
